"""One dispatch boundary for FastAPI, LangChain and local MCP."""
import inspect
import time
from uuid import UUID
from typing import Literal, Annotated
from dataclasses import dataclass
from pydantic import Field, create_model, JsonValue
from shared.strategy import Contract
from services.backend.backtest import Request, days
from ai.memory import store
from ai.optimization import jobs
from ai.guardrails.policy import validate
from ai.agents.strategy import propose

TOOLS = {}
Grid = dict[str,list[JsonValue]]
Message = Annotated[str, Field(min_length=1,max_length=1200)]
Metric = Literal["net","max_dd","expectancy","win_rate","profit_factor","return_dd"]
IDs = Annotated[list[UUID],Field(min_length=2,max_length=20)]


@dataclass
class Tool:
    fn: object
    inputs: type
    outputs: type
    permission: str
    version: str = "1.0"


def tool(fn=None, *, write=False):
    def register(f):
        sig = inspect.signature(f)
        fields = {k:(v.annotation,... if v.default is inspect.Parameter.empty else v.default)
                  for k,v in sig.parameters.items() if k!="owner"}
        TOOLS[f.__name__] = Tool(f,create_model(f.__name__+"Input",__base__=Contract,**fields),
            create_model(f.__name__+"Output",__base__=Contract,result=(sig.return_annotation,...)),
            "write" if write else "read")
        return f
    return register(fn) if fn else register


def call(user,name,args):
    owner,scope=user
    started=time.monotonic()
    outcome="failed"
    try:
        t=TOOLS.get(name)
        if not t or (scope!="write" and t.permission!="read"):
            raise PermissionError("Tool unavailable")
        store.limit(owner,"tools",120)
        model=t.inputs.model_validate(args)
        result=t.fn(owner,**dict(model))
        data=t.outputs(result=result).model_dump(mode="json")["result"]
        outcome="ok"
        return data
    except PermissionError:
        outcome="denied"
        raise
    finally:
        store.audit(owner,name,outcome,round((time.monotonic()-started)*1000))


@tool
def generate_strategy(owner, request:Request, message:Message, use_builder_defaults:bool=False, assist:bool=False,direct:bool=False)->Request:
    """Draft independent timed NIFTY sets from explicit instructions, retaining dates and costs. Review before running."""
    from ai.agents.timed import generate
    return generate(owner,request,message,use_builder_defaults,assist,direct)


@tool
def update_strategy(owner, request:Request, message:Message)->Request:
    """Preview a targeted edit to main legs or session times without saving the draft."""
    return propose(request,message,False)


@tool
def validate_strategy(owner, request:Request)->Request:
    """Check portfolio references, trading rules, supported engine features and local resource limits."""
    return validate(request)


@tool
def check_coverage(owner, request:Request)->list[str]:
    """List available session dates inside the requested window. Individual contract coverage may differ."""
    validate(request)
    item = request.portfolio.items[0]
    return [str(d) for d in days() if request.start<=d<=request.end and
            (not item.weekdays or d.strftime("%a") in item.weekdays)]


@tool(write=True)
def save_strategy(owner, request:Request, name:Annotated[str,Field(min_length=1,max_length=80)],
                  parent:UUID|None=None)->UUID:
    """Save an immutable named version, optionally referencing an earlier owned version."""
    if parent:
        store.get(owner,"strategy",parent)
    return store.save(owner,"strategy",dict(name=name,parent=str(parent) if parent else None,
        request=validate(request).model_dump(mode="json")))


@tool
def retrieve_strategy(owner,id:UUID)->Request:
    """Load a saved strategy version including simulation dates and execution assumptions."""
    return store.get(owner,"strategy",id)["request"]


@tool
def get_strategy(owner,id:UUID)->dict[str,JsonValue]:
    """Read an owned version including its name, configuration and previous version ID."""
    return store.get(owner,"strategy",id)


@tool
def list_strategies(owner)->list[dict[str,JsonValue]]:
    """List the latest forty saved strategy versions for this workspace."""
    return store.recent(owner,"strategy")


@tool
def compare_strategies(owner,ids:IDs)->list[Request]:
    """Return owned configurations in supplied order for a field-by-field comparison."""
    return [retrieve_strategy(owner,i) for i in ids]


@tool
def generate_parameter_combinations(owner,request:Request,grid:Grid)->list[dict[str,JsonValue]]:
    """Preview up to 100 validated combinations. Keys include entry, all.stop.value and L1.strike.steps."""
    return jobs.combinations(request,grid)


@tool(write=True)
def run_backtest(owner,request:Request)->dict[str,JsonValue]:
    """Queue a single validated historical run. Poll get_backtest_status with the returned job_id."""
    return jobs.submit(owner,request,{},"net")


@tool(write=True)
def run_parallel_backtests(owner,request:Request,grid:Grid,metric:Metric="net")->dict[str,JsonValue]:
    """Queue independent grid variations using at most two workers. Select the metric for later ranking."""
    return jobs.submit(owner,request,grid,metric)


@tool(write=True)
def optimize_strategy(owner,request:Request,grid:Grid,metric:Metric="net")->dict[str,JsonValue]:
    """Run a bounded historical parameter search. Results are in-sample and need holdout verification."""
    if not grid:
        raise ValueError("Specify at least one parameter")
    return jobs.submit(owner,request,grid,metric)


@tool
def get_backtest_status(owner,id:UUID)->dict[str,JsonValue]:
    """Inspect all variation IDs, completion, errors and timings for an experiment ID."""
    return jobs.status(owner,id)


@tool(write=True)
def cancel_backtest(owner,id:UUID)->bool:
    """Request cancellation of queued work and running simulations at session boundaries."""
    store.get(owner,"job",id)
    return bool(store.cache().set(jobs.cancel_key(owner,id),"1",ex=86400))


@tool
def get_backtest_results(owner,id:UUID)->dict[str,JsonValue]:
    """Read the stored full report and trades for one completed variation ID."""
    return store.get(owner,"result",id)


@tool
def retrieve_backtest_history(owner)->list[dict[str,JsonValue]]:
    """Retrieve the latest forty job IDs, grids and base strategies for this owner."""
    return store.recent(owner,"job")


@tool
def get_performance_statistics(owner,id:UUID)->dict[str,JsonValue]:
    """Read net performance, drawdown, expectancy and ratios for a completed variation."""
    return store.get(owner,"run",id)["metrics"]


@tool
def compare_backtests(owner,ids:IDs)->list[dict[str,JsonValue]]:
    """Compare after-cost metrics for completed run IDs in input order."""
    return [get_performance_statistics(owner,i) for i in ids]


@tool
def rank_strategy_variations(owner,id:UUID,metric:Metric="net")->list[dict[str,JsonValue]]:
    """Rank completed runs by a selected metric, minimizing drawdown and excluding undefined ratios."""
    return jobs.rank(jobs.status(owner,id)["rows"],metric)


@tool
def analyze_parameter_sensitivity(owner,id:UUID,metric:Metric="net")->dict[str,JsonValue]:
    """Group completed scores by parameter and value, reporting means and sample counts."""
    return jobs.sensitivity(jobs.status(owner,id)["rows"],metric)


@tool
def calculate_drawdown(owner,id:UUID)->float:
    """Read maximum daily net peak-to-trough drawdown in rupees for one completed run."""
    return get_performance_statistics(owner,id)["max_dd"]


@tool
def calculate_profit_factor(owner,id:UUID)->float|None:
    """Divide winning net session P&L by absolute losing P&L. Null when no session lost."""
    return get_performance_statistics(owner,id)["profit_factor"]


@tool
def calculate_win_rate(owner,id:UUID)->float:
    """Read winning sessions as a percentage of all traded sessions including flat days."""
    return get_performance_statistics(owner,id)["win_rate"]


@tool
def compare_monthly_performance(owner,ids:IDs)->list[dict[str,JsonValue]]:
    """Return annual breakdowns with monthly net P&L for selected completed runs."""
    return [get_backtest_results(owner,i)["report"]["annual"] for i in ids]


@tool
def monitoring(owner)->list[dict[str,JsonValue]]:
    """Read tool invocation counts, outcomes and average latency for the current workspace."""
    return store.stats(owner)

from datetime import date,time as clock
from shared.strategy import Clock
from services.backend.backtest import DB, session
from services.backend.performance import bootstrap
from fastapi.encoders import jsonable_encoder
from decimal import Decimal

Side=Literal["CE","PE"]


def historical(day,minute):
    if day not in days():
        raise ValueError("No expiry session for this date")
    s=session(day,DB.stat().st_mtime_ns)
    t=clock.fromisoformat(minute)
    if t not in s.spot:
        raise ValueError("Select an available market minute")
    return s,t


@tool
def get_available_dates(owner)->list[date]:
    """Return all NIFTY expiry sessions currently available in the replay database."""
    return days()


@tool
def get_option_chain(owner,day:date,minute:Clock,side:Side)->list[tuple[float,int]]:
    """Read observed open premiums and strikes in ascending premium order for one side and IST minute."""
    s,t=historical(day,minute)
    return s.opening_chain(t,side)


@tool
def get_atm_strike(owner,day:date,minute:Clock)->int|None:
    """Resolve the NIFTY spot ATM strike at one historical minute. Null if unobserved."""
    s,t=historical(day,minute)
    return s.atm(t)


@tool
def get_closest_premium(owner,day:date,minute:Clock,side:Side,
                        premium:Annotated[float,Field(gt=0,le=100000)])->tuple[float,int]|None:
    """Return the nearest observed premium and corresponding strike from the historical opening chain."""
    s,t=historical(day,minute)
    return s.nearest(t,side,Decimal(str(premium)))


@tool
def get_straddle_premium(owner,day:date,minute:Clock)->float|None:
    """Read the sum of ATM CE and PE opening premiums if both are observed."""
    s,t=historical(day,minute)
    return s.straddle_open(t,s.atm(t))


@tool
def get_historical_candles(owner,day:date,side:Side,strike:int,before:Clock)->list[dict[str,JsonValue]]:
    """Retrieve observed completed candles strictly before a decision minute for a single contract."""
    s,t=historical(day,before)
    return [dict(minute=str(m),**jsonable_encoder(b._asdict())) for m in sorted(s.spot)
            if m<t and (b:=s.completed(m,side,strike))]


@tool
def list_supported_features(owner)->dict[str,JsonValue]:
    """Show historical execution limits and the supported parameter grid size."""
    return dict(underlying="NIFTY",dte=0,quantity=65,main_legs=10,
                basket_unit="inr",max_variations=jobs.LIMIT,live=False)


@tool(write=True)
def clone_strategy(owner,id:UUID,name:str)->UUID:
    """Create a separately named snapshot of an owned strategy version."""
    if not 1<=len(name)<=80:
        raise ValueError("Name required")
    return save_strategy(owner,Request.model_validate(retrieve_strategy(owner,id)),name,id)


@tool
def get_strategy_versions(owner,id:UUID)->list[UUID]:
    """Follow parent references for up to 50 prior versions including this one."""
    chain=[]
    while id and len(chain)<50:
        chain.append(id)
        id=get_strategy(owner,id)["parent"]
    return chain


@tool(write=True)
def restore_strategy_version(owner,id:UUID)->UUID:
    """Restore a historical version by appending a new immutable copy."""
    return clone_strategy(owner,id,get_strategy(owner,id)["name"])


@tool
def get_user_preferences(owner)->dict[str,JsonValue]:
    """Load the last explicitly saved order-cost assumptions and preferred ranking metric."""
    rows=store.recent(owner,"preferences",1)
    return rows[0] if rows else {}


@tool(write=True)
def save_user_preferences(owner,brokerage:Annotated[float,Field(ge=0,le=10000)],
                          slippage:Annotated[float,Field(ge=0,lt=100)],metric:Metric)->UUID:
    """Record confirmed brokerage per order, adverse slippage percent and ranking metric."""
    return store.save(owner,"preferences",dict(brokerage=brokerage,slippage=slippage,metric=metric))


def trades(owner,id):
    return [t for r in get_backtest_results(owner,id)["results"] for t in r["trades"]]


@tool
def get_trades(owner,id:UUID,offset:Annotated[int,Field(ge=0)]=0,
               limit:Annotated[int,Field(ge=1,le=500)]=100)->list[dict[str,JsonValue]]:
    """Read a chronological page of simulated closed trades for one variation."""
    return trades(owner,id)[offset:offset+limit]


@tool
def explain_event(owner,id:UUID,index:Annotated[int,Field(ge=0)])->dict[str,JsonValue]:
    """Return one zero-based recorded trade and its engine exit reason. No reconstructed intrabar path."""
    rows=get_trades(owner,id,index,1)
    if not rows:
        raise ValueError("Trade not found")
    return rows[0]


@tool(write=True)
def retry_backtest(owner,id:UUID)->dict[str,JsonValue]:
    """Queue an independent replay of one failed or cancelled variation."""
    row=store.get(owner,"run",id)
    if row["status"] not in ("failed","cancelled"):
        raise ValueError("Can only retry a failed or cancelled run")
    return run_backtest(owner,Request.model_validate(row["request"]))


@tool
def get_optimization_progress(owner,id:UUID)->dict[str,int]:
    """Count variation states for an optimization experiment."""
    from collections import Counter
    return dict(Counter(r["status"] for r in jobs.status(owner,id)["rows"]))


@tool
def get_optimization_results(owner,id:UUID)->list[dict[str,JsonValue]]:
    """Rank completed variations by the metric stored when the grid was submitted."""
    s=jobs.status(owner,id)
    return jobs.rank(s["rows"],s["metric"])


@tool
def get_equity_curve(owner,id:UUID)->list[dict[str,JsonValue]]:
    """Read cumulative net rupees by traded expiry date from the stored engine report."""
    return [dict(day=r["day"],net=r["cumulative"]) for r in get_backtest_results(owner,id)["report"]["curve"]]


@tool
def get_drawdown_curve(owner,id:UUID)->list[dict[str,JsonValue]]:
    """Read the daily underwater series in rupees for a completed run."""
    return [dict(day=r["day"],drawdown=r["drawdown"]) for r in get_backtest_results(owner,id)["report"]["curve"]]


@tool
def run_monte_carlo(owner,id:UUID,paths:Annotated[int,Field(ge=100,le=10000)]=500)->JsonValue:
    """Bootstrap traded daily net outcomes with the existing engine at the requested path count."""
    return jsonable_encoder(bootstrap([r["net"] for r in get_backtest_results(owner,id)["results"]],paths))


@tool
def analyze_losing_days(owner,id:UUID)->list[dict[str,JsonValue]]:
    """List dates and net losses for negative sessions, worst first."""
    return sorted([dict(day=r["day"],net=r["net"]) for r in get_backtest_results(owner,id)["results"]
                   if r["net"]<0],key=lambda x:x["net"])


@tool
def analyze_leg_performance(owner,id:UUID)->dict[str,float]:
    """Sum engine trade P&L by leg before allocating portfolio transaction charges."""
    from collections import Counter
    totals=Counter()
    for t in trades(owner,id):
        totals[t["leg"]]+=t["pnl"]
    return {k:round(v,2) for k,v in totals.items()}


@tool(write=True)
def walk_forward_test(owner,id:UUID,start:date,end:date)->dict[str,JsonValue]:
    """Freeze the best completed in-sample variation and run it once on a strictly later window."""
    job=store.get(owner,"job",id)
    s=jobs.status(owner,id)
    ranked=jobs.rank(s["rows"],job["metric"])
    if not s["done"] or not ranked or start<=date.fromisoformat(job["base"]["end"]):
        raise ValueError("Complete training and choose a strictly later test window")
    for r in ranked:
        if "coverage" not in r:
            r["coverage"]=[d["day"] for d in get_backtest_results(owner,r["id"])["results"]]
    if not all(r.get("coverage") for r in ranked) or len(ranked)!=len(s["rows"]) or len({tuple(r.get("coverage",[])) for r in ranked})!=1:
        raise ValueError("Use a comparable sample with defined scores for every run")
    row=store.get(owner,"run",ranked[0]["id"])
    req=Request.model_validate(dict(row["request"],start=start,end=end))
    if not check_coverage(owner,req):
        raise ValueError("No sessions in holdout window")
    return dict(training_run=row["id"],**run_backtest(owner,req))

@tool
def get_run_configuration(owner,id:UUID)->Request:
    """Read the frozen configuration, dates and costs attached to any owned variation."""
    return store.get(owner,"run",id)["request"]


@tool
def conversation_history(owner,thread:UUID)->list[dict[str,JsonValue]]:
    """Read the last 40 messages for one workspace conversation in chronological order."""
    with store.db() as c:
        rows=c.execute("""SELECT body FROM z_records WHERE owner_id=%s AND kind='message'
            AND body->>'thread'=%s ORDER BY created DESC LIMIT 40""",(owner,str(thread))).fetchall()
        return [r[0] for r in reversed(rows)]


@tool
def evaluation_dashboard(owner)->dict[str,JsonValue]:
    """Summarize recent workspace workflows, prediction latency, model token counts and job outcomes."""
    from collections import Counter
    from ai.agents.local_model import enabled, remote
    runs=store.recent(owner,"run",100)
    models=store.recent(owner,"inference",25)
    return dict(model_enabled=enabled(),remote_qwen=bool(remote()),models=models,statuses=dict(Counter(r["status"] for r in runs)),
        run_count=len(runs),average_ms=round(sum(r.get("elapsed_ms",0) for r in runs)/max(len(runs),1)),
        calls=store.stats(owner))


@tool(write=True)
def suggest_wording(owner,message:Message)->str:
    """Suggest a prompt rewrite using an explicitly enabled local model. Review and resubmit separately."""
    from ai.agents.local_model import rewrite
    return rewrite(owner,message)

