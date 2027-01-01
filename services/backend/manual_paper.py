"""Account-scoped manual paper books. Only Kotak quote reads, never broker orders."""
from datetime import datetime,date
from decimal import Decimal
from threading import Thread
from time import monotonic
from typing import Literal
from uuid import uuid5,NAMESPACE_URL
from zoneinfo import ZoneInfo
import logging
from fastapi import APIRouter,HTTPException,Request
from pydantic import BaseModel,Field,ConfigDict
from psycopg.types.json import Jsonb
from ai.memory import store
from services.backend import analytics

router=APIRouter(prefix="/api/paper")
log=logging.getLogger(__name__)
IST=ZoneInfo("Asia/Kolkata")
KIND="manual_paper"


def now():
    return datetime.now(IST)


class Instrument(BaseModel):
    market:str
    symbol:str
    expiry:date

    def key(self):
        if self.symbol not in analytics.markets.get(self.market,()):
            raise HTTPException(422,"Unsupported instrument.")
        return uuid5(NAMESPACE_URL,f"zentrix/{self.market}/{self.symbol}/{self.expiry}")

    def blank(self):
        return dict(**self.model_dump(mode="json"),names=[],orders=[],active=False,revision=0)


class Leg(BaseModel):
    model_config=ConfigDict(allow_inf_nan=False)
    id:str=Field(min_length=1,max_length=80)
    strike:float=Field(gt=0)
    type:Literal["call","put"]
    side:Literal["Buy","Sell"]
    lots:int=Field(ge=1,le=1000)
    strategy:str=Field(default="Legacy positions",min_length=1,max_length=60)
    limit:float=Field(default=0,ge=0)
    sl:float=Field(default=0,ge=0)
    target:float=Field(default=0,ge=0)
    trail:float=Field(default=0,ge=0)


class Imported(Leg):
    units:float=Field(gt=0)
    placed:str|None=None
    opened:str|None=None
    closed:str|None=None
    exit:float|None=None
    entry:float|None=None
    best:float|None=None
    reason:str|None=None


class Command(Instrument):
    action:Literal["create","submit","exit","cancel","import"]
    name:str=Field(default="",max_length=60)
    id:str=""
    names:list[str]=Field(default_factory=list)
    legacy:list[Imported]=Field(default_factory=list)
    legs:list[Leg]=Field(default_factory=list,max_length=100)


def session(market,t):
    clock=t.strftime("%H:%M")
    return t.weekday()<5 and ("09:00"<=clock<"23:30" if market=="MCX" else "09:15"<=clock<"15:30")


def snapshot(book):
    snap=analytics.quotes(book["market"],book["symbol"],book["expiry"])
    stamp=datetime.fromisoformat(snap["received"]).astimezone(IST)
    t=now()
    if (snap["expiry"]!=book["expiry"] or not 0<=(t-stamp).total_seconds()<5
        or not session(book["market"],stamp) or not session(book["market"],t)):
        raise HTTPException(409,"Waiting for a recent in-session Kotak snapshot.")
    return snap


def prices(snap):
    return {(r["strike"],side):(r.get(side) or {}).get("price") for r in snap["rows"] for side in ("call","put")}


def advance(p,x,stamp):
    if not x or x<=0 or p.get("closed") or stamp<=p.get("lastChecked",""):
        return
    d=1 if p["side"]=="Buy" else -1
    if p.get("entry") is None:
        if p.get("limit") and d*(x-p["limit"])>0:
            return
        p.update(entry=x,best=x,opened=stamp,lastChecked=stamp)
        return
    move=d*(Decimal(str(x))-Decimal(str(p["entry"])))
    best=p.get("best") or p["entry"]
    adverse=d*(Decimal(str(best))-Decimal(str(x)))
    reason=None
    if p.get("sl") and move<=-Decimal(str(p["sl"])):
        reason="Stop"
    elif p.get("target") and move>=Decimal(str(p["target"])):
        reason="Target"
    elif p.get("trail") and adverse>=Decimal(str(p["trail"])):
        reason="Trailing stop"
    if reason:
        p.update(closed=stamp,exit=x,reason=reason,lastChecked=stamp)
    elif p.get("trail") and adverse<0:
        p.update(best=x,lastChecked=stamp)


def transact(owner,inst,change):
    key=inst.key()
    with store.db() as db:
        db.execute("INSERT INTO z_records(owner_id,kind,id,body) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                   (owner,KIND,key,Jsonb(inst.blank())))
        book=db.execute("SELECT body FROM z_records WHERE owner_id=%s AND kind=%s AND id=%s FOR UPDATE",
                        (owner,KIND,key)).fetchone()[0]
        if change(book):
            book["revision"]+=1
            book["active"]=any(not p.get("closed") for p in book["orders"])
            db.execute("UPDATE z_records SET body=%s WHERE owner_id=%s AND kind=%s AND id=%s",
                       (Jsonb(book),owner,KIND,key))
        return book


@router.get("/manual")
def read(request:Request,market:str,symbol:str,expiry:date):
    inst=Instrument(market=market,symbol=symbol,expiry=expiry)
    try:
        return store.get(request.state.user[0],KIND,inst.key())
    except ValueError:
        return inst.blank()


@router.post("/manual")
def command(request:Request,c:Command):
    inst=Instrument.model_validate(c.model_dump())
    inst.key()
    snap=snapshot(inst.blank()) if c.action in ("submit","exit") else None
    def change(b):
        names,orders=b["names"],b["orders"]
        ids={p["id"] for p in orders}
        if c.action=="import":
            for name in c.names:
                if name.strip() and name not in names:
                    names.append(name)
            for leg in c.legacy:
                if leg.id in ids:
                    continue
                if not (leg.opened or leg.placed) or (leg.entry is None and not leg.limit):
                    raise HTTPException(422,"Incomplete legacy order.")
                ids.add(leg.id)
                orders.append(dict(leg.model_dump(exclude_none=True),imported=True))
                if leg.strategy not in names:
                    names.append(leg.strategy)
        elif c.action=="create":
            name=c.name.strip()
            if not name or any(name.casefold()==g.casefold() for g in names):
                raise HTTPException(409,"Choose a unique strategy name.")
            names.insert(0,name)
        elif c.action=="submit":
            if not c.legs or len({l.id for l in c.legs})!=len(c.legs):
                raise HTTPException(422,"Invalid basket.")
            if all(l.id in ids for l in c.legs):
                return False
            quotes=prices(snap)
            new=[]
            for leg in c.legs:
                price=quotes.get((leg.strike,leg.type))
                if leg.id in ids or leg.strategy not in names or not price or price<=0 or not snap.get("lotSize") or not snap.get("multiplier"):
                    raise HTTPException(409,"Check strategy, order IDs and current contract prices.")
                p=dict(leg.model_dump(),placed=snap["received"],units=leg.lots*snap["lotSize"]*snap["multiplier"])
                advance(p,price,snap["received"])
                new.append(p)
            orders[:0]=new
        else:
            p=next((p for p in orders if p["id"]==c.id and not p.get("closed")),None)
            if not p or (p.get("entry") is None)!=(c.action=="cancel"):
                raise HTTPException(409,"Order state changed. Refresh and retry.")
            if c.action=="cancel":
                p.update(closed=now().isoformat(),reason="Cancelled")
            else:
                price=prices(snap).get((p["strike"],p["type"]))
                if not price or price<=0:
                    raise HTTPException(409,"Missing exit price.")
                p.update(closed=snap["received"],exit=price,reason="Manual exit")
        return True
    return transact(request.state.user[0],inst,change)


def poll():
    t=now()
    with store.db() as db:
        rows=db.execute("""SELECT owner_id::text,body->>'market',body->>'symbol',body->>'expiry'
            FROM z_records WHERE kind=%s AND body->>'active'='true' AND body->>'expiry'>=%s""",
            (KIND,t.date().isoformat())).fetchall()
    shared={}
    for owner,m,s,e in rows:
        if not session(m,t):
            continue
        inst=Instrument(market=m,symbol=s,expiry=e)
        key=(m,s,e)
        if key not in shared:
            try:
                shared[key]=snapshot(inst.blank())
            except HTTPException:
                shared[key]=None
        snap=shared[key]
        if not snap:
            continue
        quotes=prices(snap)
        def check(b):
            changed=False
            for p in b["orders"]:
                if p.get("closed") or snap["received"]<p.get("placed",p.get("opened","")):
                    continue
                before=p.copy()
                advance(p,quotes.get((p["strike"],p["type"])),snap["received"])
                changed|=before!=p
            return changed
        transact(owner,inst,check)


def start(stop):
    def loop():
        while not stop.is_set():
            begin=monotonic()
            try:
                poll()
            except Exception:
                log.exception("Manual paper worker retrying")
            stop.wait(max(.05,1-monotonic()+begin))
    Thread(target=loop,name="manual-paper",daemon=True).start()
