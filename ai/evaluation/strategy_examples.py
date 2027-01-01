"""Independently authored labels. No prompt parser is called to construct answers."""
from pathlib import Path
import json
from services.backend.backtest import Request

FOLDER=Path(__file__).parent/"datasets"
PCT="premium_pct"


def risk(n,u=PCT):
    return dict(unit=u,value=n)


def leg(side="sell",option="CE",identifier="L1",steps=0,lots=1,**kw):
    strike=kw.pop("strike",dict(method="strike_offset",steps=steps))
    return dict(id=identifier,side=side,option=option,strike=strike,lots=lots,**kw)


def request(legs=None,settings=None,**rules):
    cfg=dict(id="S1",entry="09:30",exit="15:15",legs=legs or [leg()])
    cfg.update(rules)
    return Request.model_validate(dict(start="2024-01-04",end="2024-01-04",
        settings=settings or {},portfolio=dict(version="1.0",underlying="NIFTY",dte=0,
        strategies=[cfg],items=[dict(strategy_id="S1")])))


def examples():
    for side,option in [("sell","CE"),("buy","PE")]:
        stem=f"{side} one lot ATM {option}"
        for event,key in [("SL","on_stop"),("target","on_target")]:
            for mode,word in [("asap","RE-ASAP"),("at_cost","at cost"),("repeat_entry","repeat entry rules")]:
                for rev in (False,True):
                    direction="reverse " if rev else ""
                    a=dict(mode=mode,count=2,wait_minutes=3,reverse=rev)
                    yield (f"{stem} SL 15% target 30% on {event} {direction}{word} twice wait 3 minutes",
                           request([leg(side,option,stop=risk(15),target=risk(30),**{key:a})]))
        for src,unit in [("premium","premium"),("spot","underlying")]:
            for suffix,measure in [("%","pct"),("points","points")]:
                u=unit+"_"+measure
                for direction in ["up","down"]:
                    yield (f"{stem} {src} momentum {direction} 5 {suffix}",
                           request([leg(side,option,momentum=dict(direction=direction,**risk(5,u)))]))
                yield (f"{stem} {src} SL 10 {suffix} {src} target 25 {suffix}",
                       request([leg(side,option,stop=risk(10,u),target=risk(25,u))]))
            for edge in ["high","low"]:
                yield (f"{stem} {src} RBO {edge} until 09:55",
                       request([leg(side,option,breakout=dict(until="09:55",edge=edge,
                           source="underlying" if src=="spot" else "option"))]))
        for suffix,unit in [("points","premium_points"),("%",PCT)]:
            yield (f"{stem} SL 25% trail SL by 3 {suffix} every 6 {suffix}",
                   request([leg(side,option,stop=risk(25),trail=dict(unit=unit,every=6,move_stop=3))]))
    for text,spec in [
        ("OTM2",dict(method="strike_offset",steps=2)),
        ("ITM1",dict(method="strike_offset",steps=-1)),
        ("closest premium 100",dict(method="closest",value=100)),
        ("at least 80",dict(method="at_least",value=80)),
        ("at most 120",dict(method="at_most",value=120)),
        ("premium range 30 to 120 pick lowest",dict(method="premium_range",low=30,high=120,pick="lowest")),
        ("premium range 40 to 110 pick highest",dict(method="premium_range",low=40,high=110,pick="highest")),
        ("straddle width 0.5",dict(method="straddle_width",signed_factor=.5)),
        ("ATM percent -1",dict(method="atm_pct",signed_factor=-1))]:
        yield f"Sell two lots {text} CE",request([leg(lots=2,strike=spec)])
    yield ("Entry 09:25 exit 15:05 complete square off break-even all legs no re-entry after 14:30 "
           "stop monitoring after 15:00 brokerage 20 per order slippage 0.1% 500 paths "
           "overall SL 2000 overall target 4000 lock 500 at 1500 overall trail 250 every 500 "
           "L1: sell ATM CE SL 20% L2: sell ATM PE SL 30%",
           request([leg(stop=risk(20)),leg(option="PE",identifier="L2",stop=risk(30))],
              entry="09:25",exit="15:05",square_off="complete",breakeven="all",
              no_reentry_after="14:30",stop_monitoring_after="15:00",
              settings=dict(brokerage=20,slippage_pct=.1,paths=500),
              basket=dict(stop=risk(2000,"inr"),target=risk(4000,"inr"),
                  profit_lock=dict(trigger_inr=1500,lock_inr=500),trail=dict(every_inr=500,move_stop_inr=250))))
    for event,key in [("SL","on_stop"),("target","on_target")]:
        yield (f"partial square off break even SL legs L1: sell ATM CE SL 10% target 20% on {event} activate A1 wait 2 minutes; "
               "A1: buy OTM1 PE SL 15 points on SL activate A2; A2: buy ATM CE momentum up 5%",
               request([leg(stop=risk(10),target=risk(20),**{key:dict(mode="activate",leg_ids=["A1"],wait_minutes=2)})],
                  square_off="partial",breakeven="stop_legs",
                  lazy=[leg("buy","PE","A1",1,stop=risk(15,"premium_points"),on_stop=dict(mode="activate",leg_ids=["A2"])),
                        leg("buy","CE","A2",momentum=dict(direction="up",**risk(5)))]))


def export():
    with (FOLDER/"builder-supervised.jsonl").open("w",encoding="utf8") as f:
        for prompt,target in examples():
            payload=target.model_dump(mode="json",exclude_none=True)
            row=dict(messages=[dict(role="system",content="Return only NIFTY 0 DTE Request JSON. Defaults: one lot, 09:30 to 15:15, 2024-01-04 only, zero costs for brokerage and slippage, 1000 bootstrap paths."),
                               dict(role="user",content=prompt),dict(role="assistant",content=json.dumps(payload,separators=(",",":")))])
            f.write(json.dumps(row)+"\n")


if __name__=="__main__":
    export()
