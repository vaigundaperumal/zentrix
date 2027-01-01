"""Conservative local grammar. Unparsed conditions block the entire proposal."""
import re
from ai.guardrails.policy import screen, validate
from ai.agents.rules import session_rules, leg_rules

TIME = r"(\d{1,2})(?::(\d\d))?\s*(am|pm)?\b"


def clock(hour,minute,ampm):
    h = int(hour)
    if ampm:
        if not 1 <= h <= 12:
            raise ValueError("Use a valid 12-hour time")
        h = h%12 + 12*(ampm=="pm")
    return f"{h:02}:{minute or '00'}"


def normalize(message):
    # A pasted Markdown line break can contain a literal trailing backslash.
    text=re.sub(r"\\(?=\s|$)", " ", message.lower()).strip()
    text=re.sub(r"\b(?:stop[- ]?loss|s\.l\.)\b","sl",text)
    text=re.sub(r"\b(?:target profit|take profit|tgt|tp)\b","target",text)
    text=re.sub(r"\b(?:reentry|re entry|re-entry)\b","re-entry",text)
    text=re.sub(r"\b(?:reentries|re entries)\b","re-entries",text)
    text=re.sub(r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\b",
        lambda m:str("one two three four five six seven eight nine ten".split().index(m[0])+1),text)
    text=re.sub(r"\b(?:rbo|range breakout) (spot|underlying|premium|option) ",lambda m:m[1]+" rbo ",text)
    text=re.sub(r"\b(momentum) (spot|underlying|premium|option) (up|down)",r"\2 momentum \3",text)
    text=re.sub(r"\b(?:squareoff|square-off)\b","square off",text)
    text=re.sub(r"\b(?:partial|complete) square off\b|\bsquare off (?:partial|complete)\b",
                lambda m:m[0].replace("square off","square-mode"),text)
    text=re.sub(r"\b(rbo|range breakout) (high|low) (?:at|till) ",r"\1 \2 until ",text)
    text=re.sub(r"\b(rbo|range breakout) until ",r"\1 ",text)
    text=re.sub(r"\b(?:option|premium) (rbo|range breakout)",r"\1",text)
    text=re.sub(r"\btrail sl to break-even","break-even",text)
    text=re.sub(r"\b(?:exit|close|square off)\s+(?:all\s+)?(?:remaining\s+)?(?:open\s+)?(?:positions?|legs?|trades?)\s+at\b","exit at",text)
    text=re.sub(r"\b(?:to|for|on)\s+(?:each|both)\s+legs?\s+independently\b","partial square off",text)
    text=re.sub(r"\b(?:only\s+on\s+|on\s+)?expiry days?(?:\s+only)?\b","0 dte",text)
    text=re.sub(r"\bapply\s+(?:a\s+)?(?=\d+(?:\.\d+)?\s*%|sl\b|target\b)"," ",text)
    for pattern,replacement in (
        (r"\b(?:i want to|i want|can you|give me|make me|build me|i would like to|i need|let'?s)\b"," "),
        (r"\b(?:backtest|build|make|generate|intraday|options?|position|trade|trading|ist)\b"," "),
        (r"\bnifty\s*50\b","nifty"), (r"\b0\s*dte\b","0 dte"),
        (r"\b(?:at the money|at-the-money)\b","atm"),
        (r"\b(?:stradle|straddel|starddle)\b","straddle"),
        (r"\b(?:sell(?:ing)?|sold|shorting)\b","sell"), (r"\b(?:buying|bought)\b","buy"),
        (r"\b(?:stop[\s-]*loss|s\.?l\.?)\b","sl"),
        (r"\b(?:take profit|tgt|tp)\b","target"),
        (r"\b(?:percent(?:age)?|pct)\b","%"),
        (r"\b(?:sq\.?\s*off|squareoff|square-off|close|till|upto)\b","exit"),
        (r"\b(?:start|entry time|entering)\b","entry"),
        (r"\b(?:reentry|reentries|re entries)\b","re-entries"),
        (r"\b(\d+)\s*lots?\b",r"\1 lot"),
        (r"\b(sl|target|entry|exit)\s*[:=]\s*",r"\1 "),
        (r"\b(\d{1,2})\.(\d\d)\s*(am|pm)\b",r"\1:\2 \3"),
        (r"\b(\d{1,2}:\d\d)\s*[-\u2013]\s*(?=\d)",r"\1 to "),
        (r"\b(?:at|@)\s*(?=\d{1,2}:\d\d)", "at "),
        (r"(?<=\d)\s*%\s*of\s*(?:the\s*)?(?:entry\s*)?premium", "%"),
        (r"\b(?:individual|each|per)\s+legs?\b"," "),
        (r"\b(?:ce|call)\s*[/+&]\s*(?:pe|put)\b","ce and pe"),
        (r"\b(?:a|single)\s+lot\b","one lot"),
    ):
        text=re.sub(pattern,replacement,text)
    text=re.sub(r"\s+"," ",text)
    text=re.sub(r"\b(?:entry|enter|exit|from|until|square off) at\b",lambda m:m[0][:-3],text)
    text=re.sub(r"\b(?:at|@) (?=\d{1,2}(?::\d\d|\s*(?:am|pm)\b))","entry ",text)
    text=re.sub(r"(?<!\w)(?<!entry )(?<!enter )(?<!exit )(?<!from )(?<!until )(?<!to )(?<!time )(?<!square off )(\d{1,2}:\d\d)(?=\s*(?:am|pm)?\s+to\b)",r"entry \1",text)
    text=re.sub(r"\b(buy|sell|long|short) (\d+) (?=(?:nifty )?(?:atm |otm\d+ |itm\d+ )?(?:calls?|puts?|ce|pe|straddle)\b)",r"\1 \2 lot ",text)
    text=re.sub(r"\b(?:on|for) both (?:the )?legs\b"," ",text)
    text=re.sub(r"\b(?:entry|enter|exit) (\d{1,2})\.(\d\d)\b",lambda m:m[0].replace(".",":"),text)
    return text.replace("square-mode","square off")


def propose(req, message, create, use_builder_defaults=False):
    screen(message)
    text = normalize(message.replace(";", " , "))
    text = re.sub(r"\b(on|after) (sl|target) (?:re-?entry )?at (?:the )?(?:entered|entry) price",r"\1 \2 at cost",text)
    text = re.sub(r"\b(on|after) (sl|target) (?:re-?entry )?(?:immediately|as soon as possible)",r"\1 \2 asap",text)
    text = re.sub(r"\b(?:re-?asap|re-?entry asap) (?:for )?(\d+) times (?:on|after) (sl|target)",r"on \2 asap \1 times",text)
    text = re.sub(r"\b(?:re-?entry )?(?:at cost|at entry price) twice",r"at cost 2 times",text)
    text = re.sub(r"\b(re-?asap|asap|at cost|repeat entry rules) reverse twice",r"\1 reverse 2 times",text)
    text = re.sub(r"\b(?:reverse re-entry|reverse re-enter)\s+(asap|re-asap|at cost|repeat entry rules)",r"reverse \1",text)
    text = re.sub(r"\bre-entry(?: at)? (cost|entry price)\b",r"at \1",text)
    text = re.sub(r",\s*(?=wait \d)"," ",text)
    text = re.sub(r"\b(?:re-entry|re-enter) at cost\b","at cost",text)
    text = re.sub(r"\b(re-?asap|asap|at cost|repeat entry rules) (?:twice|two times)\b",r"\1 2 times",text)
    text = re.sub(r"\b(?:lazy leg|lazy) (a\d+)\s+(?=buy|sell)",r"\1: ",text)
    text = re.sub(r"\b(?:on|after) (sl|target) (?:activate|start) (?:a )?lazy leg\s*[:,]?\s*(?=(?:buy|sell)\b)",r"on \1 activate a1, a1: ",text)
    text = re.sub(r"\b(?:leg )?([la]\d+)\s+(?=(?:buy|sell)\b)",r"\1: ",text)
    text = re.sub(r"\b(?:lazy leg|lazy) (\d+)\s*:",r"a\1:",text)
    text = re.sub(r"\b(?:lazy leg|lazy) (\d+)\b",r"a\1",text)
    text = re.sub(r"\b(?:lazy leg|lazy) (a\d+)\s*:",r"\1:",text)
    text = re.sub(r"\bleg (\d+)\s*:",r"l\1:",text)
    if not re.search(r"\b[la]\d+:",text) and create:
        starts=list(re.finditer(r"\b(?:sell|buy)\b",text))
        if len(starts)>1 and all(re.search(r"\b(?:ce|pe|call|put)\b",text[m.end():starts[i+1].start() if i+1<len(starts) else None]) for i,m in enumerate(starts)):
            for i,m in reversed(list(enumerate(starts))):
                text=text[:m.start()]+f"l{i+1}: "+text[m.start():]
    blocks = re.split(r"\b([la][1-9]\d*)\s*:",text)
    if len(blocks)>1 and blocks[1].startswith("a") and re.search(r"\b(?:sell|buy|straddle)\b",blocks[0]):
        lead=re.search(r"\b(?:sell|buy)\b",blocks[0])
        if lead:
            blocks=[blocks[0][:lead.start()],"l1",blocks[0][lead.start():],*blocks[1:]]
    text = blocks[0]
    if len(blocks)>1:
        # Session-wide instructions at the end also apply to every leg.
        for idx in range(2,len(blocks),2):
            tail=r"\b(?:exit|square off|no re-entry after|stop monitoring after|overall|mtm|brokerage|slippage)\b"
            m=re.search(tail,blocks[idx])
            if m:
                text+=" "+blocks[idx][m.start():]
                blocks[idx]=blocks[idx][:m.start()]
    if len(blocks)>1 and not create:
        raise ValueError("Use New strategy for a full labelled leg draft")
    body = req.model_dump(mode="json",exclude_none=True)
    text=re.sub(r"\b(?:run|test|simulate|over|across)\b"," ",text)
    text=re.sub(r"\s+"," ",text)
    window=r"\b(?:all (?:the )?(?:available )?(?:expiries|expirys|expiry days|dates|sessions|days|data|history)|(?:full|entire|complete) (?:available )?(?:history|data|period|date range))\b"
    if re.search(window,text):
        from services.backend.backtest import days
        dates=days()
        if not dates:
            raise ValueError("No expiry sessions available")
        body.update(start=dates[0].isoformat(),end=dates[-1].isoformat())
        text=re.sub(window," ",text)
    if create:
        cfg = dict(id="S1",legs=[])
        body["portfolio"].pop("stop_inr",None)
        body["portfolio"].update(strategies=[cfg],items=[dict(strategy_id="S1")])
    else:
        validate(req)
        cfg = body["portfolio"]["strategies"][0]
    changes = {}

    def set_once(key,value):
        if key in changes and changes[key] != value:
            raise ValueError(f"Give a single value for {key}")
        changes[key] = value
        return " "

    def take(pattern,key,convert):
        nonlocal text
        text = re.sub(pattern,lambda m:set_once(key,convert(*m.groups())),text)

    text=session_rules(text,body,cfg)
    text=re.sub(r"\b(rbo|range breakout) (high|low) until ",r"\1 \2 ",text)
    take(r"\b(?:entry|enter|from)(?: time)?(?: at| to)?\s+"+TIME,"entry",clock)
    take(r"\b(?:exit|until|square off|to(?=\s+\d{1,2}(?::|\s*(?:am|pm)\b)))(?: time)?(?: at| to)?\s+"+TIME,"exit",clock)
    for k in ("entry","exit"):
        if k in changes:
            cfg[k] = changes.pop(k)
    if create and use_builder_defaults:
        cfg.setdefault("entry",req.portfolio.strategies[0].entry)
        cfg.setdefault("exit",req.portfolio.strategies[0].exit)
    if not cfg.get("entry") or not cfg.get("exit"):
        raise ValueError("Please specify entry and exit times")
    if len(blocks)>1:
        residue=re.sub(r"\b(?:create|nifty|a|an|and|with|on|all|weekly|0 dte|strategy|for|the|it)\b|[.,\s]","",text)
        if residue:
            raise ValueError("Put leg rules after L1: or L2: and session rules before them")
        sections=list(zip(blocks[1::2],blocks[2::2]))
    else:
        sections=[("",text)]
    for label,section in sections:
        text=section.strip().strip(",").strip()
        label=label.upper()
        changes={}
        text=leg_rules(text,changes)
        take(r"\b(\d+|one|two|three|four|five)\s*lots?\b","lots",lambda n:int({"one":"1","two":"2","three":"3","four":"4","five":"5"}.get(n,n)))
        take(r"\b(buy|long|short|sell)\b","side",lambda s:"sell" if s in ("short","sell") else "buy")
        individual={}
        def scoped(m):
            option,rule,value,unit=m.groups()
            field="stop" if rule=="sl" else "target"
            side=individual.setdefault(option.upper(),{})
            if field in side:
                raise ValueError("Give one risk value per leg")
            side[field]=dict(unit="premium_pct" if unit=="%" else "premium_points",value=float(value))
            return " "
        if (not create or "straddle" in text) and re.search(r"\bce\s+(?:sl|target)\b",text) and re.search(r"\bpe\s+(?:sl|target)\b",text):
            text=re.sub(r"\b(ce|pe)\s+(sl|target)\s+(?:to\s+)?(\d+(?:\.\d+)?)\s*(%|points?|pts?)",scoped,text)
        if not create:
            take(r"\b(ce|pe|calls?|puts?)\b","option",
                 lambda s:"CE" if s.startswith("c") else "PE")
        text=re.sub(r"\batm\s+(?=\d)","atm, ",text)
        take(r"\b(atm|otm|itm)\s*(\d*)\b","strike",lambda k,n:dict(
            method="strike_offset",steps=0 if k=="atm" and not n else
            int(n or "0")*(1 if k=="otm" else -1)) if (k=="atm")== (not n) else
            None)
        take(r"\bclosest premium\s*(\d+(?:\.\d+)?)","strike",lambda n:dict(method="closest",value=float(n)))
        take(r"\b(\d+)\s+(reverse\s+)?re-entr(?:y|ies)\s+(?:on|after)\s+(sl|stop|target)\b",
             "action",lambda n,rev,k:("on_target" if k=="target" else "on_stop",
                                     dict(mode="asap",count=int(n),reverse=bool(rev))))
        text = re.sub(r"\b(individual|each|legs?|premium|per|profit)\b"," ",text)
        text = re.sub(r"\b(sl|target)\s+(?:at\s+)?(\d+(?:\.\d+)?)\s+(?:and\s+)?(points?|pts?|%)",r"\1 \2\3",text)
        number = r"(\d+(?:\.\d+)?)\s*(%|points?\b|pts?\b)"
        keyword = r"\b(sl|target|stop loss|stop)\b"
        def parse_risk(m):
            prefix,v,u,rv,ru,suffix=m.groups()
            key="target" if (prefix or suffix)=="target" else "stop"
            return set_once(key,dict(unit="premium_pct" if (u or ru)=="%" else "premium_points",
                                     value=float(v or rv)))
        text=re.sub(keyword+r"\s*(?:of|to|at|=)?\s*"+number+"|"+number+r"\s*"+keyword,parse_risk,text)
        if re.search(r"\b(?:sl|target)\s*(?:of|to|at)?\s*\d|\d\s*(?:sl|target)\b",text):
            raise ValueError("Specify the risk unit, for example 20% or 20 points.")
        if changes.get("strike",True) is None:
            raise ValueError("Use ATM, OTM1 or ITM1")
        if create:
            pair = bool(re.search(r"\bstraddle\b",text))
            text = re.sub(r"\bstraddle\b"," ",text)
            options = re.findall(r"\b(?:ce|pe|calls?|puts?)\b",text)
            options = ["CE" if x.startswith("c") else "PE" for x in options]
            text = re.sub(r"\b(?:ce|pe|calls?|puts?)\b"," ",text)
            if pair and ((options and set(options)!={"CE","PE"}) or
                         changes.get("strike",{}).get("steps",0)!=0 or
                         changes.get("strike",{}).get("method","strike_offset")!="strike_offset"):
                raise ValueError("Specify ATM CE and PE for the short or long straddle")
            if pair:
                options = ["CE","PE"]
                changes["strike"] = dict(method="strike_offset",steps=0)
            if len(options)==2 and not pair and re.search(
                    r"\b(?:ce|pe|call|put)\b.*(?:%|points|stop loss|target|sl).*\b(?:ce|pe|call|put)\b",
                    message,re.I):
                raise ValueError("Use one main leg edit per instruction for separate risk rules")
            if not options or len(set(options))!=len(options):
                raise ValueError("Specify CE, PE or a straddle")
            if label and len(options)!=1:
                raise ValueError("Specify exactly one CE or PE per labelled leg")
            legs=[dict(id=label or f"L{i}",option=o) for i,o in enumerate(options,1)]
            cfg.setdefault("lazy" if label.startswith("A") else "legs",[]).extend(legs)
        rest = re.sub(r"\b(create|a|an|nifty|0 dte|weekly|select|and|use|with|at|for|both|"
                      r"change|set|to|the|only|add|please|of|on|by|my|update|from|is|strategy|it|me)\b"," ",text)
        rest = re.sub(r"[.,](?!\d)", " ",rest).strip(" \n,+&")
        if re.sub(r"[\s,+&]","",rest):
            raise ValueError("Clarify the unrecognized condition or use the manual builder: "+rest[:100])
        if create:
            if use_builder_defaults:
                changes.setdefault("lots",1)
            missing = [k for k in ("side","lots","strike") if k not in changes]
            if missing:
                raise ValueError("Please specify "+", ".join(missing))
        option = changes.pop("option",None)
        if not create:
            legs = [l for l in cfg["legs"] if not option or l["option"]==option]
        if not legs or (option and len(legs)!=1):
            raise ValueError("Select an unambiguous main leg")
        if "action" in changes:
            k,v = changes.pop("action")
            changes[k] = v
        if option and not changes:
            raise ValueError("Specify the leg change")
        for side,rules in individual.items():
            if len([l for l in legs if l["option"]==side])!=1 or set(rules)&set(changes):
                raise ValueError("Specify unambiguous risk values for one CE and one PE")
        for leg in legs:
            leg.update(changes)
            leg.update(individual.get(leg["option"],{}))
    proposal = validate(type(req).model_validate(body))
    if not create and proposal == req:
        raise ValueError("Specify a change to the current strategy")
    return proposal
