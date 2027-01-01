"""Compile independent time-based sets into the same validated contracts as the builder."""
import re
from pydantic import Field
from shared.strategy import Contract
from ai.agents import local_model
from ai.agents.strategy import normalize, propose
from ai.agents.rules import minute
from ai.guardrails.policy import screen, validate

TIME=r"\d{1,2}:\d\d(?:\s*[ap]m)?"
CASH=r"(?:rs\.?|inr|₹)\s*(\d+(?:\.\d+)?)"

class Plan(Contract):
    sets: list[str] = Field(max_length=10)
    portfolio_stop: float | None

def compile_sets(req,plan,defaults):
    if not plan.sets:
        raise ValueError("Specify each entry time, position, strike and exit.")
    drafts=[propose(req,line,True,defaults) for line in plan.sets]
    body=drafts[0].model_dump(mode="json")
    p=body["portfolio"]
    p.update(strategies=[],items=[],stop_inr=plan.portfolio_stop)
    for i,d in enumerate(drafts,1):
        if (d.start,d.end,d.settings)!=(drafts[0].start,drafts[0].end,drafts[0].settings):
            raise ValueError("Use the same dates and costs for all sets")
        key=f"S{i}"
        p["strategies"].append(dict(d.portfolio.strategies[0].model_dump(mode="json"),id=key))
        p["items"].append(dict(strategy_id=key))
    return validate(type(req).model_validate(body))

def phrases(text):
    t=re.sub(r"(?<=\d),(?=\d{3}\b)","",normalize(text))
    t=re.sub(r"\b([oi]tm)\s*\+\s*(\d+)",r"\1\2",t)
    t=re.sub(r"\b(?:leg-wise|leg) sl\b","sl",t)
    t=re.sub(r"\bkeep a? |(?<=set )an initial "," ",t)
    t=re.sub(r"(?:having )?premiums? closest to "+CASH,r"closest premium \1",t)
    t=re.sub(r"exit both legs when combined mtm loss reaches "+CASH+r" or profit reaches "+CASH+r"\. otherwise",r"overall sl \1 overall target \2",t)
    t=re.sub(r"\bno sl\.\s*(?=overall sl)","",t)
    t=re.sub(r"for every (\d+(?:\.\d+)?)[ -]points? favou?rable (?:premium )?movement(?: from the entry price)?,? trail (?:the )?sl by (\d+(?:\.\d+)?) points?(?:\. never loosen the sl)?",r"trail \1:\2 points",t)
    t=re.sub(r"when either leg hits its sl,? move the remaining leg's sl to its original entry premium(?:\. if the remaining leg has already breached that level, exit it immediately)?(?:\. no re-entry)?","break even sl legs",t)
    def retry(m):
        h,n=map(int,minute(m[2]).split(":"))
        hh,mm=divmod(h*60+n-1,60)
        return f"on sl at cost {m[1]} times no re-entry after {hh:02}:{mm:02}"
    if "sell" in t and "buy" not in t:
        t=re.sub(r"if a leg hits its sl,? re-enter the same strike when its premium returns to or below the original entry premium\. allow (?:a maximum of |up to )?(\d+) re-entries before ("+TIME+r")",retry,t)
    t=re.sub(r"apply an overall sl of "+CASH+r" and profit target of "+CASH,r"overall sl \1 overall target \2",t)
    t=re.sub(r"exit (?:everything|all \d+ legs) entry ","exit ",t)
    t=t.replace(" if neither limit is reached","").replace(" as hedges","")
    t=re.sub(r"\bstrangle\b","ce and pe",t)
    return t.strip()

def schedule(t):
    # Expand paired hedges to explicit labelled legs, keeping session risk global.
    pair=r"(sell|buy) (\d+) lot (?:each of )?((?:otm|itm)\d+|atm) ce and pe"
    if len(re.findall(pair,t))>1:
        legs=[]
        def expand(m):
            for opt in ("ce","pe"):
                legs.append(f"l{len(legs)+1}: {m[1]} {m[2]} lot {m[3]} {opt}")
            return " "
        t=re.sub(pair,expand,t)+" "+" ".join(legs)
    if not re.search(r"\bset \d+:|\bentry "+TIME+r"(?:,| and )\s*"+TIME,t):
        return Plan(sets=[t],portfolio_stop=None)
    stop=None
    def portfolio(m):
        nonlocal stop
        if stop is not None:
            raise ValueError("Specify one portfolio stop")
        stop=float(m[1])
        return " "
    t=re.sub(CASH+r" (?:overall )?portfolio sl(?:, including realized and unrealized p&l)?(?:\. once portfolio sl is hit, exit all positions and cancel pending entries for the day)?",portfolio,t)
    t=re.sub(CASH+r" mtm sl per set",r"overall sl \1",t)
    t=t.replace("apply ","").replace("independent ","")
    count=re.search(r"\b(\d+) (?:sets|(?:nifty 0 dte )?atm short straddles)\b",t)
    if "set 1:" in t:
        pieces=re.split(r"\bset (\d+):",t)
        if pieces[1::2]!=[str(i+1) for i in range(len(pieces)//2)]:
            raise ValueError("Number sets in order from 1")
        prefix=re.sub(r"\b\d+ sets\b","",pieces[0])
        sets=pieces[2::2]
        split=re.search(r"\b(?:use |overall |exit )",sets[-1])
        common=sets[-1][split.start():] if split else ""
        if split: sets[-1]=sets[-1][:split.start()]
        lines=[prefix+" "+x+" "+common for x in sets]
    else:
        m=re.search(r"\bentry ("+TIME+r"(?:(?:,| and)\s*"+TIME+r")+)",t)
        if not m: raise ValueError("Give a time for each set")
        template=t[:m.start()]+" entry @TIME "+t[m.end():]
        template=re.sub(r"\b\d+ (?=(?:nifty 0 dte )?atm short straddles)","",template)
        template=template.replace("straddles","straddle").replace("each set should ","").replace(" based on the atm strike at its own entry","")
        lines=[template.replace("@TIME",v) for v in re.findall(TIME,m[1])]
    if count and int(count[1])!=len(lines):
        raise ValueError("The set count and entry times differ")
    return Plan(sets=lines,portfolio_stop=stop)

def generate(owner,req,message,defaults,assist,direct=False):
    screen(message)
    if direct:
        if not assist or not local_model.remote():
            raise ValueError("Enable the paired Qwen connection for direct JSON.")
        return infer(owner,req,message,defaults)
    try:
        return propose(req,message,True,defaults)
    except ValueError as error:
        original=str(error)
    t=phrases(message)
    try:
        return compile_sets(req,schedule(t),defaults)
    except ValueError:
        if not assist or not local_model.remote():
            raise ValueError(original)
    return infer(owner,req,message,defaults)


def infer(owner,req,message,defaults):
    from ai.agents.direct import SYSTEM, compile_draft, extraction_schema
    t=normalize(message)
    t=re.sub(r"(?<=\d),(?=\d{3}\b)","",t)
    if re.search(r"\b(?:banknifty|sensex|mcx|futures|rsi|ema|vwap|overnight|positional|indicator|tomorrow|yesterday)\b",t):
        raise ValueError("Use NIFTY expiry-day intraday rules without indicators.")
    try:
        plan=local_model.structured(owner,extraction_schema(t),SYSTEM,message)
    except Exception:
        raise ValueError("Qwen did not return valid JSON. Check the paired PC or try a shorter draft.") from None
    draft=compile_draft(req,plan,defaults)
    check_source(t,draft,req)
    return draft

def check_source(text,draft,base):
    # Reject unsupported or lost numeric constraints instead of silently accepting partial output.
    p=draft.portfolio
    sets=p.strategies
    legs=[l for s in sets for l in s.legs+s.lazy]
    failure="Check the entry times, lots and risk rules. Qwen could not preserve all constraints."
    if (base.start,base.end,base.settings)!=(draft.start,draft.end,draft.settings):
        raise ValueError("Choose dates and costs in the builder for this draft.")
    times={minute(v) for v in re.findall(TIME,text)}
    actual={v for s in sets for v in (s.entry,s.exit,s.cancel_at,s.stop_monitoring_after) if v}
    for s in sets:
        if s.no_reentry_after:
            h,n=map(int,s.no_reentry_after.split(":"))
            h,n=divmod(h*60+n+1,60)
            actual.add(f"{h:02}:{n:02}")
    actual.update(l.breakout.until for l in legs if l.breakout)
    if not times<=actual or actual-times-{base.portfolio.strategies[0].entry,base.portfolio.strategies[0].exit}:
        raise ValueError(failure)
    if re.search(r"\b(?:straddle|straddles|strangle|strangles)\b",text) and any({l.option for l in s.legs}!={"CE","PE"} for s in sets):
        raise ValueError(failure)
    for name,pattern in (("CE",r"\b(?:ce|calls?)\b"),("PE",r"\b(?:pe|puts?)\b")):
        if re.search(pattern,text) and not any(l.option==name for l in legs):
            raise ValueError(failure)
    for kind in ("sl","target"):
        for m in re.finditer(r"\b"+kind+r"\s*(?:of |at )?(\d+(?:\.\d+)?)\s*(%|points?|pts?)",text):
            rules=[l.stop if kind=="sl" else l.target for l in legs]
            if not any(r and r.value==float(m[1]) and r.unit.endswith("_pct" if m[2]=="%" else "_points") for r in rules):
                raise ValueError(failure)
    for value,unit,kind,opt in re.findall(r"(\d+(?:\.\d+)?)\s*(%|points?|pts?)\s*(?:profit )?(sl|target)\s+(?:for|to|on)\s+(ce|pe)\b",text.replace("-point"," point")):
        scoped=[l.stop if kind=="sl" else l.target for l in legs if l.option==opt.upper()]
        if not any(r and r.value==float(value) and r.unit==("premium_pct" if unit=="%" else "premium_points") for r in scoped):
            raise ValueError(failure)
    for count,kind,steps,opt in re.findall(r"(\d+) lot (?:of )?(atm|otm|itm)\+?(\d*) (ce|pe)\b",text):
        offset=int(steps or 0)*(-1 if kind=="itm" else 1)
        if not any(l.option==opt.upper() and l.lots==int(count) and getattr(l.strike,"steps",None)==offset for l in legs):
            raise ValueError(failure)
    for s in sets:
        if s.positive_set and not re.search("positive|profitable|in profit",text):
            raise ValueError(failure)
        if s.square_off=="complete" and not re.search("complete|together|(?:exit|close) (?:both|all).*?(?:stop|sl)|(?:sl|stop).*?(?:close|exit) (?:both|all)",text):
            raise ValueError(failure)
    if re.search("positive|profitable|in profit",text) and not any(s.positive_set for s in sets):
        raise ValueError(failure)
    if re.search("untriggered|pending first",text) and not any(s.cancel_at for s in sets):
        raise ValueError(failure)
    nums={float(x) for x in re.findall(r"\d+(?:\.\d+)?",re.sub(TIME,"",text))}
    values={float(p.stop_inr or 0)}
    for s in sets:
        values.update(r.value for r in (s.basket.stop,s.basket.target) if r)
        if s.basket.trail: values.update([s.basket.trail.every_inr,s.basket.trail.move_stop_inr])
        if s.basket.profit_lock: values.update([s.basket.profit_lock.trigger_inr,s.basket.profit_lock.lock_inr])
    for l in legs:
        values.add(l.lots)
        values.update(r.value for r in (l.stop,l.target,l.momentum) if r)
        if l.trail: values.update([l.trail.every,l.trail.move_stop])
        for action in (l.on_stop,l.on_target):
            if action: values.update([action.count,action.wait_minutes])
        if l.strike.method=="strike_offset": values.add(abs(l.strike.steps))
        elif l.strike.method=="closest": values.add(l.strike.value)
        else: raise ValueError(failure)
    if values-nums-{0,1} or nums-values-{0,len(sets)}:
        raise ValueError(failure)
    for pattern,flag in [
        (r"\b(?:sell|short|write|writing)\b",any(l.side=="sell" for l in legs)),
        (r"\b(?:buy|long|purchase)\b",any(l.side=="buy" for l in legs)),
        (r"\b(?:sl|stop|loss|risk)\b",any(l.stop for l in legs) or any(s.basket.stop for s in sets) or p.stop_inr),
        (r"\b(?:target|book)\b",any(l.target for l in legs) or any(s.basket.target for s in sets)),
        (r"\b(?:portfolio|across)\b",p.stop_inr),
        (r"\b(?:trail|trailing|peak)\b",any(l.trail for l in legs) or any(s.basket.trail for s in sets)),
        (r"\block\b",any(s.basket.profit_lock for s in sets)),
        (r"\b(?:re-entr\w+|retry|re-enter|asap)\b",any(l.on_stop or l.on_target for l in legs)),
        (r"\b(?:breakout|rbo)\b",any(l.breakout for l in legs)),
        (r"\b(?:momentum|(?:falls?|drops?|declines?)\s+(?:by\s+)?\d+)",any(l.momentum for l in legs)),
    ]:
        if bool(re.search(pattern,text))!=bool(flag): raise ValueError(failure)
    for value in re.findall(r"(\d+(?:\.\d+)?)\s*%",text):
        if not any(r and r.unit.endswith("_pct") and r.value==float(value) for l in legs for r in (l.stop,l.target,l.momentum)):
            raise ValueError(failure)
