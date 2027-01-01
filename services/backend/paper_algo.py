"""Expiry-day paper sessions. No order API or broker credentials here."""
import logging
from datetime import date, datetime, time
from decimal import Decimal
from threading import Event, Thread, RLock
from copy import deepcopy
from time import monotonic
from types import SimpleNamespace
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request, HTTPException
from ai.memory import store
from services.backend import analytics
from services.backend.market_data.session import Session

router=APIRouter(prefix="/api/paper")
IST=ZoneInfo("Asia/Kolkata")
lock=RLock()
active={}
log=logging.getLogger(__name__)


class LiveDay:
    quantity=Session.quantity
    lot_size=65
    nearest=Session.nearest
    atm=Session.atm
    straddle_open=Session.straddle_open

    def __init__(self,day):
        self.day=day
        self.bars={}
        self.spot={}
        self.open=[]
        self.waiting=0

    def opening_chain(self,t,side):
        return sorted((b.open,k) for (stamp,opt,k),b in self.bars.items() if stamp==t and opt==side)

    def completed(self,t,side,k):
        return self.bars.get((t,side,k))

    def collect(self,t,prices):
        for (side,k),v in prices.items():
            table,key=(self.spot,t) if side=="spot" else (self.bars,(t,side,k))
            bar=table.get(key)
            if bar is None:
                table[key]=SimpleNamespace(open=v,high=v,low=v,filled=False)
            else:
                bar.high=max(bar.high,v)
                bar.low=min(bar.low,v)

    def capture(self,key,live,todo):
        self.waiting+=len(todo)
        for leg,p in live.items():
            self.open.append(dict(leg=key+"."+leg,side="Buy" if p["sign"]==1 else "Sell",
                contract=f"{p['k']} {p['leg'].option}",units=p["qty"],entry=p["at"],
                entry_price=float(p["entry"]),stop=level(p,p["leg"].stop,-1),
                target=level(p,p["leg"].target,1),
                trail=float(p["entry"]+p["sign"]*p["floor"]) if p["floor"] is not None else None))


def level(p,rule,direction):
    if not rule:
        return None
    from services.backend.backtest import distance
    spot=rule.unit.startswith("underlying")
    base=p["spot"] if spot else p["entry"]
    move=direction*p["sign"]*(-1 if spot and p["leg"].option=="PE" else 1)
    return ("Spot " if spot else "")+str(round(base+move*distance(rule,base),2))


def plan(saved,day):
    from services.backend import backtest as bt
    req=bt.Request.model_validate(saved["request"])
    pairs=[(cfg,item) for cfg,item in bt.active_sets(req)
           if not item.weekdays or day.strftime("%a") in item.weekdays]
    if not pairs:
        raise ValueError("No enabled sets for that weekday.")
    return req,pairs,min(c.entry for c,_ in pairs),max(c.exit for c,_ in pairs)


def prices_of(snap):
    prices={("spot",0):Decimal(str(snap["spot"]))}
    for r in snap["rows"]:
        for opt,name in (("CE","call"),("PE","put")):
            v=(r.get(name) or {}).get("price")
            if v and v>0:
                prices[opt,int(r["strike"])]=Decimal(str(v))
    return prices


class Deployment:
    def __init__(self,owner,saved,day,key=None,multiplier=1):
        self.owner=owner
        self.id=key or str(uuid4())
        self.req,self.pairs,start,end=plan(saved,day)
        if not 1 <= multiplier <= 100 or any(l.lots*i.multiplier*multiplier>1000 for c,i in self.pairs for l in c.legs+c.lazy):
            raise ValueError("Use a multiplier from 1 to 100 and at most 1000 lots per leg.")
        self.pairs=[(c,i.model_copy(update={"multiplier":i.multiplier*multiplier})) for c,i in self.pairs]
        self.day=LiveDay(day)
        self.previous=None
        self.slip=self.req.settings.slippage_pct
        self.state=dict(name=saved["name"],version=saved["record_id"],expiry=day.isoformat(),
            multiplier=multiplier,start=start,end=end,status="Scheduled",positions=[],trades=[],realized=0,mtm=0,
            received=None,error="",waiting=0,curve=[],events=[])

    def prepare(self,now):
        d=self.state
        if now>=datetime.combine(self.day.day,time.fromisoformat(d["end"]),IST):
            raise HTTPException(409,"Exit time has passed. Select a later expiry.")
        self.armed=now
        d["armed"]=now.isoformat()
        d["events"].append(f"{now:%H:%M:%S} Scheduled {d['start']} to {d['end']} IST at {d['multiplier']}x")

    def record(self,clock):
        d=self.state
        if d["mtm"] is None:
            return
        point=[clock,round(d["mtm"],2)]
        if d["curve"] and d["curve"][-1][0]==clock:
            d["curve"][-1]=point
        else:
            d["curve"].append(point)

    def save(self):
        store.save(self.owner,"paper_algo",self.state,self.id)

    def interrupt(self,reason):
        self.state.update(status="Interrupted",error=reason,mtm=None)

    def tick(self,snap,now):
        from services.backend import backtest as bt
        d=self.state
        stamp=datetime.fromisoformat(snap["received"]).astimezone(IST)
        if snap["expiry"]!=d["expiry"] or stamp.date()!=self.day.day or not 0<=(now-stamp).total_seconds()<5:
            raise ValueError("Waiting for a fresh expiry quote")
        if self.previous and d["received"] and (stamp-datetime.fromisoformat(d["received"])).total_seconds()>10:
            if any(l.breakout for c,_ in self.pairs for l in c.legs+c.lazy if l.breakout and stamp.strftime("%H:%M")<=l.breakout.until):
                self.interrupt("Missing range quotes. No estimated breakout.")
                return True
        if d["received"]==snap["received"]:
            return False
        t=time(stamp.hour,stamp.minute)
        clock=t.strftime("%H:%M")
        if clock<d["start"]:
            return False
        new=t not in self.day.spot
        joining=self.previous is None and hasattr(self,"armed")
        if joining:
            if stamp<self.armed:
                return False
            if clock>=d["end"] or now.strftime("%H:%M")>=d["end"]:
                self.interrupt("No fresh quote before exit.")
                return True
            self.pairs=[(c,i) for c,i in self.pairs if c.exit>clock]
            if clock>d["start"] and any(l.breakout and c.entry<clock for c,i in self.pairs for l in c.legs+c.lazy):
                self.interrupt("Breakout range history missing at late start.")
                return True
            d["events"].append(f"{stamp:%H:%M:%S} First eligible snapshot. Evaluating saved rules.")
        if new and not joining and (stamp.second>=6 or (self.previous is None and clock!=d["start"]) or
                    (self.previous and bt.minute(t)!=bt.minute(self.previous)+1)):
            self.interrupt("Minute open missed. No estimated fills.")
            return True
        prices=prices_of(snap)
        self.day.collect(t,prices)
        if new:
            self.previous=t
            self.day.open=[]
            self.day.waiting=0
            try:
                result=bt.portfolio_day(self.day,self.pairs,bt.number(self.slip)/100,self.req.portfolio.stop_inr)
            except bt.Gap as exc:
                self.interrupt(str(exc)+". No estimated fills.")
                return True
            trades=[dict(r,day=str(r["day"])) for r in result["trades"]]
            for p in self.day.open:
                old=next((q for q in d["positions"] if q["leg"]==p["leg"]),{})
                if p["trail"]!=old.get("trail") and p["trail"] is not None:
                    d["events"].append(f"{stamp:%H:%M:%S} {p['leg']} Stop updated to {p['trail']:.2f}")
                if p["entry"]==clock:
                    d["events"].append(f"{stamp:%H:%M:%S} {p['leg']} {p['side']} {p['contract']} x{p['units']} @ {p['entry_price']}")
            for p in trades[len(d["trades"]):]:
                d["events"].append(f"{stamp:%H:%M:%S} {p['leg']} {p['reason']} @ {p['exit_price']}")
            d.update(positions=self.day.open,trades=trades,waiting=self.day.waiting,realized=result["pnl"],
                     status="Running" if self.day.open or self.day.waiting else "Completed")
        d.update(received=snap["received"],error="",spot=snap["spot"])
        self.mark(prices)
        self.record(clock)
        return new

    def mark(self,prices):
        d=self.state
        pnl=d["realized"]
        for p in d["positions"]:
            k,opt=p["contract"].split()
            price=prices.get((opt,int(k)))
            if price is None:
                p.update(last=None,pnl=None)
                d["error"]="Missing contract quote. MTM unavailable."
                continue
            sign=1 if p["side"]=="Buy" else -1
            value=(float(price)-p["entry_price"])*sign*p["units"]
            p.update(last=float(price),pnl=value)
            pnl+=value
        d["mtm"]=None if d["error"] else pnl

    def stop(self,now):
        d=self.state
        if d["positions"]:
            if d["error"] or not d["received"] or not 0<=(now-datetime.fromisoformat(d["received"])).total_seconds()<5:
                raise HTTPException(409,"Wait for fresh marks before squaring off.")
            for p in d["positions"]:
                sign=1 if p["side"]=="Buy" else -1
                price=p["last"]*(1-sign*float(self.slip)/100)
                value=(price-p["entry_price"])*sign*p["units"]
                d["trades"].append(dict(p,exit=now.strftime("%H:%M:%S"),exit_price=price,pnl=value,reason="Manual exit"))
                d["realized"]+=value
        d["events"].append(f"{now:%H:%M:%S} Manual stop")
        d.update(status="Stopped",waiting=0,positions=[],mtm=d["realized"],error="")


def current():
    return datetime.now(IST)


def poll():
    now=current()
    with lock:
        items=list(active.values())
    shared={}
    for job in items:
        d=job.state
        if now.date()<job.day.day:
            continue
        start=datetime.combine(job.day.day,time.fromisoformat(d["start"]),IST)
        if (start-now).total_seconds()>10:
            continue
        snap=None
        try:
            if now.date()==job.day.day and now.strftime("%H:%M")<=d["end"]:
                if d["expiry"] not in shared:
                    shared[d["expiry"]]=None
                    shared[d["expiry"]]=analytics.quotes(expiry=d["expiry"])
                snap=shared[d["expiry"]]
        except HTTPException:
            pass
        with lock:
            if job.id not in active:
                continue
            try:
                if d["status"] in ("Scheduled","Running"):
                    if now.date()!=job.day.day or now.strftime("%H:%M")>d["end"]:
                        job.interrupt("Session ended without an exit quote.")
                    elif snap:
                        if not job.tick(snap,current()):
                            continue
                    else:
                        d.update(error="Kotak unavailable. Retrying.",mtm=None)
                        continue
            except ValueError:
                d.update(error="Waiting for a fresh quote.",mtm=None)
                continue
            except Exception:
                log.exception("Paper session error")
                job.interrupt("Simulation interrupted. Check the last recorded positions.")
            job.save()
            if d["status"] not in ("Running","Scheduled"):
                active.pop(job.id,None)


def start_worker():
    stop=Event()
    with store.db() as db:
        rows=db.execute("""SELECT owner_id::text,id::text,body FROM z_records WHERE kind='paper_algo'
                            AND body->>'status' IN ('Scheduled','Running')""").fetchall()
    for owner,key,state in rows:
        if state["status"]=="Scheduled":
            saved=store.get(owner,state.get("kind","strategy"),state["version"])
            saved["record_id"]=state["version"]
            job=make_job(owner,saved,date.fromisoformat(state.get("session",state["expiry"])),key,state.get("multiplier",1),state["expiry"])
            if state.get("armed"):
                job.prepare(datetime.fromisoformat(state["armed"]))
            active[key]=job
        else:
            state.update(status="Interrupted",mtm=None,error="Server restarted. Recorded positions are frozen.")
            store.save(owner,"paper_algo",state,key)
    def loop():
        while not stop.is_set():
            started=monotonic()
            try:
                poll()
            except Exception:
                log.exception("Paper worker persistence error")
            stop.wait(max(.05,1-(monotonic()-started)))
    Thread(target=loop,name="paper-nifty",daemon=True).start()
    return stop


@router.get("/desk")
def desk(request:Request):
    owner=request.state.user[0]
    records=store.recent(owner,"paper_algo",60)
    with lock:
        jobs=[dict(deepcopy(j.state),record_id=j.id) for j in active.values() if j.owner==owner]
        ids={j["record_id"] for j in jobs}
        return dict(runs=jobs+[r for r in records if r["record_id"] not in ids],now=current().isoformat())


@router.get("/library")
def library(request:Request):
    return store.recent(request.state.user[0],"strategy",None)


@router.post("/deploy/{version}")
def deploy(request:Request,version:UUID,expiry:date,multiplier:int=1,basket:bool=False,today:bool=False):
    owner=request.state.user[0]
    session=current().date() if today else expiry
    if session>expiry or session.weekday()>=5:
        raise HTTPException(422,"Select an unexpired contract and a weekday session.")
    try:
        saved=store.get(owner,"basket" if basket else "strategy",version)
        saved["record_id"]=str(version)
        job=make_job(owner,saved,session,multiplier=multiplier,contract=expiry.isoformat())
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    snap=analytics.quotes()
    if expiry.isoformat() not in snap["expiries"]:
        raise HTTPException(422,"Select a listed NIFTY expiry.")
    with lock:
        job.prepare(current())
        if any(j.owner==owner and j.day.day==session and j.state["expiry"]==expiry.isoformat() and j.state["version"]==str(version) for j in active.values()):
            raise HTTPException(409,"Already scheduled for this session and expiry.")
        if sum(j.owner==owner for j in active.values())>=3:
            raise HTTPException(409,"All three free slots are in use.")
        job.save()
        active[job.id]=job
    return {"id":job.id}


@router.post("/stop/{key}")
def stop_run(request:Request,key:UUID):
    with lock:
        job=active.get(str(key))
        if not job or job.owner!=request.state.user[0]:
            raise HTTPException(404,"No active paper session.")
        job.stop(current())
        job.save()
        del active[job.id]
    return {"ok":True}

from pydantic import BaseModel, Field


class BasketRequest(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    members: list[UUID] = Field(min_length=1,max_length=50)


@router.post("/baskets")
def save_basket(request:Request,body:BasketRequest):
    owner=request.state.user[0]
    if not body.name.strip() or len(set(body.members))!=len(body.members):
        raise HTTPException(422,"Choose a name and distinct saved versions.")
    try:
        for key in body.members:
            store.get(owner,"strategy",key)
    except ValueError:
        raise HTTPException(404,"Strategy unavailable.") from None
    return {"id":store.save(owner,"basket",dict(name=body.name.strip(),members=list(map(str,body.members))))}


@router.get("/baskets")
def baskets(request:Request):
    return store.recent(request.state.user[0],"basket",None)


def make_job(owner,saved,day,key=None,multiplier=1,contract=None):
    cls=BasketJob if "members" in saved else Deployment
    job=cls(owner,saved,day,key,multiplier)
    for run in [job,*getattr(job,"children",[])]:
        run.state.update(session=day.isoformat(),expiry=contract or day.isoformat())
    return job


class BasketJob(Deployment):
    def __init__(self,owner,saved,day,key,multiplier):
        self.owner=owner
        self.id=key or str(uuid4())
        self.day=LiveDay(day)
        self.children=[]
        for ident in saved["members"]:
            data=store.get(owner,"strategy",ident)
            data["record_id"]=ident
            try:
                self.children.append(Deployment(owner,data,day,multiplier=multiplier))
            except ValueError as exc:
                if str(exc)!="No enabled sets for that weekday.":
                    raise
        if not self.children:
            raise ValueError("No enabled strategies for that weekday.")
        self.state=dict(kind="basket",version=saved["record_id"],name=saved["name"],expiry=day.isoformat(),
            multiplier=multiplier,start=min(c.state["start"] for c in self.children),
            end=max(c.state["end"] for c in self.children),status="Scheduled",curve=[],events=[],
            children=[c.state for c in self.children],received=None,error="")
        self.combine()

    def prepare(self,now):
        super().prepare(now)
        for c in self.children:
            if now>=datetime.combine(self.day.day,time.fromisoformat(c.state["end"]),IST):
                c.state.update(status="Skipped",events=["Exit time already passed"])
            else:
                c.prepare(now)

    def combine(self):
        d=self.state
        rows=d["children"]
        for col in ("positions","trades"):
            d[col]=[dict(p,leg=r["name"]+" / "+p["leg"]) for r in rows for p in r[col]]
        for col in ("waiting","realized","mtm"):
            d[col]=None if any(r[col] is None for r in rows) else sum(r[col] for r in rows)
        d["error"]=" · ".join(r["name"]+" "+r["error"] for r in rows if r["error"])
        states={r["status"] for r in rows}
        d["status"]=next((s for s in ("Running","Scheduled","Interrupted","Stopped") if s in states),"Completed")

    def tick(self,snap,now):
        changed=False
        for c in self.children:
            if c.state["status"] in ("Scheduled","Running"):
                changed=c.tick(snap,now) or changed
        self.combine()
        self.state["received"]=snap["received"]
        self.record(datetime.fromisoformat(snap["received"]).astimezone(IST).strftime("%H:%M"))
        return changed

    def stop(self,now):
        children=deepcopy(self.children)
        for c in children:
            if c.state["status"] in ("Scheduled","Running"):
                c.stop(now)
        self.children=children
        self.state["children"]=[c.state for c in children]
        self.combine()
        self.state["status"]="Stopped"
