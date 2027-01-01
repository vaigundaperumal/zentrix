import calendar
"""Parse bounded historical instructions into fields of shared.strategy only."""
import re
from datetime import date

NUM = r"(\d+(?:\.\d+)?)"
UNIT = r"(%|points?\b|pts?\b)"
TIME = r"(\d{1,2}:\d{2}\s*(?:am|pm)?)"
WAIT = r"(?:\s+(?:wait|after|delay|with delay)\s+(\d+)\s*(?:minutes?|mins?|m)\b)?"
MODE = r"(re[ -]?asap|asap|at[ -]?(?:cost|entry(?: price)?)|repeat(?: entry)?(?: rules)?)"
EVENT = r"(sl|target|stop)"
EVENT_PREFIX = r"\b(?:on|after)\s+"+EVENT+r"(?: hit)?\s*[:,]?\s*"


def minute(v):
    from ai.agents.strategy import clock
    m = re.fullmatch(r"(\d{1,2}):(\d\d)\s*(am|pm)?",v.strip())
    return clock(*m.groups())


def unit(u,src=None):
    return ("underlying" if src in ("spot","underlying") else "premium")+("_pct" if u=="%" else "_points")


def assign(obj,key,value):
    if key in obj and obj[key]!=value:
        raise ValueError("Conflicting values for "+key)
    obj[key]=value


def session_rules(text,body,cfg):
    fields,settings,basket={},{},{}
    def grab(pattern,key,fn,store=fields):
        nonlocal text
        def put(m):
            assign(store,key,fn(*m.groups()))
            return " "
        text=re.sub(pattern,put,text)

    grab(r"\b(?:no re[ -]?entry after|re[ -]?entry cutoff)\s+"+TIME,"no_reentry_after",minute)
    grab(r"\bstop monitoring(?: after)?\s+"+TIME,"stop_monitoring_after",minute)
    grab(r"\b(partial|complete)\s+square[ -]?off\b","square_off",str)
    grab(r"\bsquare[ -]?off\s+(partial|complete)\b","square_off",str)
    grab(r"\b(?:trail sl to |move sl to )?break[ -]?even(?: on sl)?(?: for)?\s+(all|sl|stop)(?: legs?)?\b",
         "breakeven",lambda v:"all" if v=="all" else "stop_legs")
    cash=r"\s*(?:of |at |to )?(?:inr|rs\.?|₹)?\s*"
    for k,pattern in [("stop","sl|stop|max loss|loss"),("target","target|max profit|profit")]:
        grab(r"\b(?:overall|mtm|basket|strategy)\s+(?:"+pattern+r")"+cash+NUM+r"(?!\d|\.\d|\s*%)",
             k,lambda n:dict(unit="inr",value=float(n)),basket)
    grab(r"\block(?: profit)?"+cash+NUM+r"\s+(?:at|when profit reaches|after)"+cash+NUM,
         "profit_lock",lambda lock,trigger:dict(trigger_inr=float(trigger),lock_inr=float(lock)),basket)
    grab(r"\b(?:overall|mtm|basket|strategy)\s+trail(?: sl)?(?: by)?"+cash+NUM+r"\s+(?:for )?every"+cash+NUM,
         "trail",lambda move,every:dict(every_inr=float(every),move_stop_inr=float(move)),basket)
    grab(r"\bbrokerage"+cash+NUM+r"(?:\s*(?:per|/)\s*order)?","brokerage",float,settings)
    grab(r"\bslippage\s+"+NUM+r"\s*%","slippage_pct",float,settings)
    grab(r"\b(?:monte carlo\s+)?(500|1000|5000|10000)\s+(?:monte carlo )?paths\b","paths",int,settings)
    months={name.lower():i for names in (calendar.month_name,calendar.month_abbr)
            for i,name in enumerate(names) if name}
    month=r"("+"|".join(months)+r")\s+(\d{4})"
    def expand(m):
        a,y,b,z=m.groups()
        first=date(int(y),months[a],1)
        last=date(int(z),months[b],calendar.monthrange(int(z),months[b])[1])
        return f"from {first} to {last}"
    text=re.sub(r"\b(?:from|between)\s+"+month+r"\s+(?:to|through|and)\s+"+month+r"\b",expand,text)
    def dates(m):
        from services.backend.backtest import days
        start,end=map(date.fromisoformat,m.groups())
        available=[d for d in days() if start<=d<=end]
        if not available:
            raise ValueError("No available expiry dates in this window")
        body.update(start=available[0].isoformat(),end=available[-1].isoformat())
        return " "
    text=re.sub(r"\b(?:from|between)\s+(\d{4}-\d\d-\d\d)\s+(?:to|and)\s+(\d{4}-\d\d-\d\d)",dates,text)
    if basket:
        cfg.setdefault("basket",{}).update(basket)
    cfg.update(fields)
    body["settings"].update(settings)
    return text


def leg_rules(text,changes):
    def grab(pattern,key,fn):
        nonlocal text
        def put(m):
            assign(changes,key,fn(*m.groups()))
            return " "
        text=re.sub(pattern,put,text)
    grab(r"\bpremium range\s+"+NUM+r"\s*(?:to|-)\s*"+NUM+r"\s+(?:pick )?(lowest|highest)",
         "strike",lambda a,b,p:dict(method="premium_range",low=float(a),high=float(b),pick=p))
    grab(r"\b(?:premium )?(at least|at most|closest)(?: premium)?\s*(?:₹|rs\.?)?\s*"+NUM,
         "strike",lambda k,n:dict(method=k.replace(" ","_"),value=float(n)))
    grab(r"\b(straddle width|atm percent|atm %|atm pct)\s*([+-]?\d+(?:\.\d+)?)",
         "strike",lambda k,n:dict(method="straddle_width" if k.startswith("straddle") else "atm_pct",signed_factor=float(n)))
    grab(r"\b(?:strike )?offset\s*([+-]?\d+)\b","strike",lambda n:dict(method="strike_offset",steps=int(n)))
    grab(r"\b(?:trail(?:ing)?(?: sl)?|tsl)(?: by)?\s+"+NUM+r"\s*"+UNIT+r"\s+(?:for )?every\s+"+NUM+r"\s*"+UNIT,
         "trail",trail)
    grab(r"\b(?:trail(?:ing)?(?: sl)?|tsl)\s+every\s+"+NUM+r"\s*"+UNIT+r"\s+(?:move|raise|by)(?: sl)?(?: by)?\s+"+NUM+r"\s*"+UNIT,
         "trail",lambda n,u,m,v:trail(m,v,n,u))
    grab(r"\b(?:trail(?:ing)?(?: sl)?|tsl)\s+"+NUM+r"\s*[:/]\s*"+NUM+r"\s*"+UNIT,
         "trail",lambda n,m,u:trail(m,u,n,u))
    def momentum(src,d,n,u):
        return dict(unit=unit(u,src),direction="up" if d in ("up","rise","+") else "down",value=float(n))
    grab(r"\b(?:(spot|underlying|premium|option) )?(?:simple )?momentum\s+(up|down|rise|fall|\+|-)\s*(?:by )?"+NUM+r"\s*"+UNIT,
         "momentum",momentum)
    grab(r"\b(?:simple )?momentum\s+(?:(spot|underlying|premium|option) )?"+NUM+r"\s*"+UNIT+r"\s+(up|down)",
         "momentum",lambda s,n,u,d:momentum(s,d,n,u))
    def breakout(src,edge,t):
        return dict(source="underlying" if src in ("spot","underlying") else "option",edge=edge,until=minute(t))
    grab(r"\b(?:(spot|underlying|option|premium) )?(?:rbo|range breakout)\s+(high|low)\s+(?:until |till |at |by )?"+TIME,
         "breakout",breakout)
    grab(r"\b(?:rbo|range breakout)\s+(?:until |till )?"+TIME+r"\s+(?:(spot|underlying|option|premium) )?(high|low)",
         "breakout",lambda t,s,e:breakout(s,e,t))
    def action(event,mode,rev,n,wait):
        if mode=="activate":
            a=dict(mode=mode,leg_ids=[n.upper()],wait_minutes=int(wait or 0))
        else:
            name="asap" if "asap" in mode else "repeat_entry" if mode.startswith("repeat") else "at_cost"
            a=dict(mode=name,count=int(n),reverse=bool(rev),wait_minutes=int(wait or 0))
        assign(changes,"on_target" if event=="target" else "on_stop",a)
        return " "
    text=re.sub(EVENT_PREFIX+r"(?:activate|trigger|start)\s+(?:lazy(?: leg)? )?(a\d+)"+WAIT,
                lambda m:action(m[1],"activate",False,m[2],m[3]),text)
    count=r"\s*(?:x|for |up to )?(\d+)(?:\s*(?:times?|x|re-entries))?"
    text=re.sub(EVENT_PREFIX+r"(?:(?:re[ -]?entry|re-enter) )?(reverse )?"+MODE+r"( reverse)?"+count+WAIT,
                lambda m:action(m[1],m[3],m[2] or m[4],m[5],m[6]),text)
    text=re.sub(r"\b"+MODE+r"( reverse)?"+count+r"\s+(?:on|after) "+EVENT+WAIT,
                lambda m:action(m[4],m[1],m[2],m[3],m[5]),text)
    text=re.sub(EVENT_PREFIX+r"(\d+) (reverse )?re-entries"+WAIT,
                lambda m:action(m[1],"asap",m[3],m[2],m[4]),text)
    def underlying(m):
        assign(changes,"target" if m[1]=="target" else "stop",dict(unit=unit(m[3],"spot"),value=float(m[2])))
        return " "
    text=re.sub(r"\b(?:spot|underlying) (sl|target)\s+"+NUM+r"\s*"+UNIT,underlying,text)
    text=re.sub(r"\b(sl|target)\s+(?:spot|underlying)\s+"+NUM+r"\s*"+UNIT,underlying,text)
    return text


def trail(move,u,every,v):
    if unit(u)!=unit(v):
        raise ValueError("Trail steps and moves need the same unit")
    return dict(unit=unit(u),every=float(every),move_stop=float(move))
