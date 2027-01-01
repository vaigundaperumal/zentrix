"""Bounded local grid search. Configurations and reports have separate records."""
import re
import time
import threading
from itertools import product
from math import prod
from statistics import mean
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import duckdb
from fastapi.encoders import jsonable_encoder

from ai.memory import store
from ai.guardrails.policy import validate
from services.backend.market_data.session import DB

POOL = ThreadPoolExecutor(max_workers=2,thread_name_prefix="zentrix")
LIMIT = 100
METRICS = ("net","max_dd","expectancy","win_rate","profit_factor","return_dd")
PATH = re.compile(r"(entry|exit|no_reentry_after|stop_monitoring_after|square_off|breakeven|"
                  r"basket\.(stop|target|profit_lock|trail)(\.\w+)?|"
                  r"settings\.(brokerage|slippage_pct|paths)|"
                  r"(all|[LA]\d+)\.(side|option|lots|strike|stop|target|trail|momentum|breakout|on_stop|on_target)(\.\w+)?)")


def combinations(req, grid):
    validate(req)
    if grid and len(req.portfolio.strategies)!=1:
        raise ValueError("Select a single strategy set for combinations")
    if len(grid)>8 or prod(map(len,grid.values())) > LIMIT or not all(grid.values()):
        raise ValueError("Use 1–100 combinations across at most eight parameters")
    if any(not PATH.fullmatch(k) for k in grid):
        raise ValueError("Unsupported parameter path")
    seen = set()
    items = []
    for values in product(*grid.values()):
        body = req.model_dump(mode="json",exclude_none=True)
        cfg = body["portfolio"]["strategies"][0]
        changes = dict(zip(grid,values))
        touched = []
        for path,value in changes.items():
            keys = path.split(".")
            nodes = [body] if keys[0]=="settings" else [cfg]
            if keys[0]=="all" or re.fullmatch(r"[LA]\d+",keys[0]):
                name = keys.pop(0)
                nodes = cfg["legs"] if name=="all" else [
                    l for l in cfg["legs"]+cfg["lazy"] if l["id"]==name]
            if not nodes:
                raise ValueError("Unknown leg")
            for node in nodes:
                dest = (node.get("id"),*keys)
                if any(t[:len(dest)]==dest or dest[:len(t)]==t for t in touched):
                    raise ValueError("Overlapping parameter paths")
                touched.append(dest)
                for k in keys[:-1]:
                    node = node.get(k)
                    if not isinstance(node,dict):
                        raise ValueError("Enable the selected rule before varying its value")
                node[keys[-1]] = value
        candidate = validate(type(req).model_validate(body))
        canonical = candidate.model_dump_json()
        if canonical not in seen:
            seen.add(canonical)
            items.append(dict(changes=changes,request=candidate.model_dump(mode="json")))
    return items


def summary(result):
    r = result["report"]
    if not r:
        return {}
    vals = [row["net"] for row in result["results"]]
    loss = -sum(x for x in vals if x<0)
    return dict(net=r["net"],max_dd=r["max_dd"],win_rate=r["win_rate"],
                wins=r["wins"],losses=r["losses"],worst=r["worst"],best=r["best"],
                recovery_days=r["recovery_days"],underwater_days=r["underwater_days"],
                orders=r["orders"],charges=r["charges"],
                expectancy=r["expectancy"],sessions=len(vals),
                profit_factor=round(sum(x for x in vals if x>0)/loss,4) if loss else None,
                return_dd=round(r["net"]/r["max_dd"],4) if r["max_dd"] else None)


def rank(rows,metric):
    if metric not in METRICS:
        raise ValueError("Unknown ranking metric")
    return sorted([r for r in rows if r.get("metrics",{}).get(metric) is not None],
                  key=lambda r:r["metrics"][metric],reverse=metric!="max_dd")


def sensitivity(rows,metric):
    groups = {}
    for row in rank(rows,metric):
        for path,v in row["changes"].items():
            if isinstance(v,dict):
                if v.get("method")=="strike_offset":
                    n=v["steps"]
                    v=("ITM" if n<0 else "OTM")+str(abs(n)) if n else "ATM"
                elif "method" in v:
                    v=f'{v["method"]} {v.get("value","")}'
                else:
                    v=v.get("value",v.get("mode","rule"))
            groups.setdefault(path,{}).setdefault(str(v),[]).append(row["metrics"][metric])
    return {k:{v:dict(mean=round(mean(nums),4),count=len(nums)) for v,nums in g.items()}
            for k,g in groups.items()}


def cancel_key(owner,job):
    return f"zentrix:cancel:{owner}:{job}"


def worker(owner,job,row):
    from services.backend.backtest import execute, Request
    start = time.monotonic()
    check_at = 0
    def cancelled():
        nonlocal check_at
        if time.monotonic()-start>600:
            raise TimeoutError()
        if time.monotonic()>=check_at:
            check_at = time.monotonic()+.4
            return store.cache().exists(cancel_key(owner,job))
        return False
    try:
        if cancelled():
            raise InterruptedError()
        row.update(status="running")
        store.save(owner,"run",row,row["id"])
        req = validate(Request.model_validate(row["request"]))
        for attempt in range(3):
            row["attempts"] = attempt+1
            try:
                if DB.stat().st_mtime_ns!=row["revision"]:
                    raise ValueError("Market data changed")
                result = execute(req,cancelled)
                break
            except duckdb.IOException:
                if attempt==2:
                    raise
                time.sleep(.25*(attempt+1))
        if store.cache().exists(cancel_key(owner,job)):
            raise InterruptedError()
        store.save(owner,"result",jsonable_encoder(result),row["id"])
        row.update(status="completed",metrics=summary(result),
                   coverage=[str(d["day"]) for d in result["results"]])
    except InterruptedError:
        row.update(status="cancelled")
    except Exception as exc:
        row.update(status="failed",error=type(exc).__name__)
    finally:
        row["elapsed_ms"] = round(1000*(time.monotonic()-start))
        store.save(owner,"run",row,row["id"])


def submit(owner,req,grid,metric):
    if metric not in METRICS:
        raise ValueError("Unknown metric")
    items = combinations(req,grid)
    job = str(uuid4())
    lock = f"zentrix:experiment:{owner}"
    if not store.cache().set(lock,job,nx=True,ex=900):
        raise ValueError("Finish the current experiment first")
    rows = [dict(**item,id=str(uuid4()),status="queued",revision=DB.stat().st_mtime_ns)
            for item in items]
    try:
        for row in rows:
            store.save(owner,"run",row,row["id"])
        store.save(owner,"job",dict(metric=metric,ids=[r["id"] for r in rows],
                   base=req.model_dump(mode="json"),grid=grid),job)
    except Exception:
        store.cache().delete(lock)
        raise
    def dispatch():
        try:
            for i in range(0,len(rows),2):
                store.cache().expire(lock,1500)
                pending = [POOL.submit(worker,owner,job,r) for r in rows[i:i+2]]
                for task in pending:
                    task.result()
        finally:
            if store.cache().get(lock)==job:
                store.cache().delete(lock)
    threading.Thread(target=dispatch,daemon=True).start()
    return dict(job_id=job,count=len(rows))


def status(owner,job):
    meta = store.get(owner,"job",job)
    with store.db() as c:
        rows = [r[0] for r in c.execute("""SELECT body - 'request' FROM z_records
            WHERE owner_id=%s AND kind='run' AND id=ANY(%s::uuid[]) ORDER BY created""",
            (owner,meta["ids"]))]
    if any(r["status"] in ("running","queued") for r in rows) and store.cache().get(
            f"zentrix:experiment:{owner}")!=str(job):
        for r in rows:
            if r["status"] in ("running","queued"):
                full=store.get(owner,"run",r["id"])
                if full["status"] in ("running","queued"):
                    r.update(status="failed",error="Worker interrupted")
                    store.save(owner,"run",dict(full,**r),r["id"])
    return dict(job_id=str(job),metric=meta["metric"],end=meta["base"]["end"],rows=rows,
                done=all(r["status"] not in ("running","queued") for r in rows))

def record_run(owner,req,result):
    """Commit linked synchronous run, report and history in one transaction."""
    from psycopg.types.json import Jsonb
    key=str(uuid4())
    base=req.model_dump(mode="json")
    records={
        "result":jsonable_encoder(result),
        "run":dict(id=key,status="completed",request=base,changes={},metrics=summary(result),
                   coverage=[str(r["day"]) for r in result["results"]]),
        "job":dict(metric="net",ids=[key],base=base,grid={})
    }
    with store.db() as c:
        for kind,body in records.items():
            c.execute("INSERT INTO z_records(owner_id,kind,id,body) VALUES (%s,%s,%s,%s)",
                      (owner,kind,key,Jsonb(body)))
    return key
