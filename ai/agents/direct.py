"""Typed timed-strategy input shared by local inference and desktop clients."""
import re
from typing import Literal, Annotated
from pydantic import Field
from shared.strategy import Clock, Contract, Positive
from ai.guardrails.policy import validate

RiskText=Annotated[str,Field(pattern=r"^[0-9]+(\.[0-9]+)?(%|pt)$")]
StrikeText=Annotated[str,Field(pattern=r"^(ATM|[OI]TM[1-9][0-9]*|PREM[0-9]+(\.[0-9]+)?)$")]

class Position(Contract):
    side: Literal["buy","sell"]
    option: Literal["CE","PE"]
    lots: int | None
    strike: StrikeText
    sl: RiskText | None
    target: RiskText | None

class TimedSet(Contract):
    entry: Clock | None
    exit: Clock | None
    legs: list[Position] = Field(min_length=1,max_length=10)
    close_all: bool = False
    stop_inr: Positive | None = None
    target_inr: Positive | None = None
    lock_at: Positive | None = None
    lock_profit: Positive | None = None
    trail_every: Positive | None = None
    trail_by: Positive | None = None
    retry_on: Literal["sl","target"] | None = None
    retries: int | None = None
    before: Clock | None = None
    fall_pct: Positive | None = None
    cancel_at: Clock | None = None
    positive_set: int | None = None

class Draft(Contract):
    sets: list[TimedSet] = Field(max_length=10)
    portfolio_stop: Positive | None = None

SYSTEM="""Extract NIFTY intraday rules only. Output JSON sets grouped by entry AND exit HH:MM (24h). Each independent time gets a separate set. CE call PE put. Write means sell. Straddle has both legs. Preserve lots, leg-specific sl and target as strings ending % or pt. Strike ATM, OTM1, ITM2 or PREM100. Omit optional keys unless explicit. close_all true for complete square-off. retry_on sl or target for fresh ATM next minute; retries count; before exclusive. fall_pct premium drop entry; cancel_at cancels pending first entries. positive_set 1 means only enter if first set MTM positive. INR stop_inr and target_inr apply per set. Use portfolio_stop across sets. No invented defaults. Unsupported or ambiguous: empty sets."""

def risk(v):
    if v is not None:
        return dict(unit="premium_pct" if v.endswith("%") else "premium_points",value=float(v.rstrip("%pt")))

def strike(v):
    if v.startswith("PREM"):
        return dict(method="closest",value=float(v[4:]))
    return dict(method="strike_offset",steps=0 if v=="ATM" else int(v[3:])*(1 if v[0]=="O" else -1))

def compile_draft(base,draft,defaults=False):
    if not draft.sets:
        raise ValueError("Specify the positions and the times for each independent set.")
    template=base.portfolio.strategies[0]
    strategies=[]
    items=[]
    for index,group in enumerate(draft.sets,1):
        key=f"S{index}"
        basket={}
        for name,value in (("stop",group.stop_inr),("target",group.target_inr)):
            if value is not None:
                basket[name]=dict(unit="inr",value=value)
        if group.lock_at or group.lock_profit:
            basket["profit_lock"]=dict(trigger_inr=group.lock_at,lock_inr=group.lock_profit)
        if group.trail_every or group.trail_by:
            basket["trail"]=dict(every_inr=group.trail_every,move_stop_inr=group.trail_by)
        cutoff=None
        if group.before:
            h,m=map(int,group.before.split(":"))
            h,m=divmod(h*60+m-1,60)
            cutoff=f"{h:02}:{m:02}"
        if bool(group.retry_on)!=(group.retries is not None) or (cutoff and not group.retry_on):
            raise ValueError("Specify a re-entry event and count together.")
        if group.positive_set is not None and not 1<=group.positive_set<index:
            raise ValueError("Conditional entry must reference an earlier set.")
        legs=[]
        for n,l in enumerate(group.legs,1):
            leg=dict(id=f"L{n}",side=l.side,option=l.option,lots=l.lots if l.lots is not None else (1 if defaults else None),
                     strike=strike(l.strike),stop=risk(l.sl),target=risk(l.target))
            if group.retry_on:
                leg["on_stop" if group.retry_on=="sl" else "on_target"]=dict(mode="asap",count=group.retries)
            if group.fall_pct:
                leg["momentum"]=dict(unit="premium_pct",direction="down",value=group.fall_pct)
            legs.append(leg)
        strategies.append(dict(id=key,entry=group.entry or (template.entry if defaults else None),
            exit=group.exit or (template.exit if defaults else None),legs=legs,basket=basket,
            square_off="complete" if group.close_all else "partial",no_reentry_after=cutoff,
            cancel_at=group.cancel_at,positive_set=f"S{group.positive_set}" if group.positive_set else None))
        items.append(dict(strategy_id=key))
    body=base.model_dump(mode="json")
    body["portfolio"].update(strategies=strategies,items=items,stop_inr=draft.portfolio_stop)
    return validate(type(base).model_validate(body))

def extraction_schema(text):
    """Keep Ollama's constrained decoder from filling unrelated optional fields."""
    features={
        "close_all":r"(?:both|all|complete|together)",
        "stop_inr target_inr":r"mtm|overall|combined|basket",
        "lock_at lock_profit":r"lock",
        "trail_every trail_by":r"trail|peak|lock",
        "retry_on retries before":r"re-?entr|re-enter|retry|asap",
        "fall_pct":r"fall|drop|decreas|declin|momentum",
        "cancel_at":r"cancel|untriggered|cutoff",
        "positive_set":r"positive|profitable|in profit",
    }
    fields={"entry","exit","legs"}
    for keys,clue in features.items():
        if re.search(clue,text): fields.update(keys.split())
    class Extraction(Draft):
        @classmethod
        def model_json_schema(cls,**kwargs):
            schema=super().model_json_schema(**kwargs)
            props=schema["$defs"]["TimedSet"]["properties"]
            for key in list(props):
                if key not in fields: del props[key]
            if not re.search("portfolio|across|daily",text):
                del schema["properties"]["portfolio_stop"]
            leg=schema["$defs"]["Position"]["properties"]
            if not re.search(r"\b(target|profit|book)\b",text):
                leg["target"]={"type":"null"}
            if not re.search(r"\b(sl|stop|risk|loss)\b",text):
                leg["sl"]={"type":"null"}
            return schema
    return Extraction
