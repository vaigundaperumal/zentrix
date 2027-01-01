"""Paired local desktop transport. Historical research only."""
from datetime import date
from secrets import token_urlsafe
from time import monotonic
from threading import Lock
from mcp.server.fastmcp import FastMCP
from services.backend.backtest import Request, run, days
from ai.agents.direct import Draft, compile_draft

desktop=FastMCP("Zentrix historical research")
pending={}
lock=Lock()


from pathlib import Path
import os
import inspect
from uuid import UUID
from ai.api import accounts
from ai.memory import store
from ai.tools.registry import TOOLS, call
from ai.optimization import jobs

CLIENT=os.environ.get("ZENTRIX_MCP_CLIENT","claude")
if CLIENT not in {"claude","gemini","deepseek","chatgpt","vscode","cursor","codex"}:
    raise ValueError("Unknown Zentrix MCP profile")

def device_secret():
    import win32crypt
    filename="mcp-device.bin" if CLIENT=="claude" else f"mcp-{CLIENT}.bin"
    path=Path(os.environ["LOCALAPPDATA"])/"Zentrix"/filename
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        secret=token_urlsafe(32).encode()
        path.write_bytes(win32crypt.CryptProtectData(secret,"Zentrix Desktop",None,None,None,1))
    return win32crypt.CryptUnprotectData(path.read_bytes(),None,None,None,1)[1].decode()


def owner():
    return accounts.device_user(device_secret())


@desktop.tool()
def connect_zentrix()->dict:
    """Check account connection. If unpaired show the user the code and local URL. Never request a password."""
    secret=device_secret()
    url="http://127.0.0.1:8768/account.html"
    try:
        user=accounts.device_user(secret)
    except ValueError:
        return dict(connected=False,client=CLIENT,code=accounts.begin_pair(secret,CLIENT),expires_minutes=5,account=url)
    return dict(connected=True,client=CLIENT,account=url,workspace=user[-8:])


def report_url(key):
    return "http://127.0.0.1:8768/strategy.html?report="+str(key)+"#history"


@desktop.tool()
def open_backtest_report(id:UUID)->dict:
    """Get a sign-in protected dashboard link for one completed run ID."""
    user=owner()
    if store.get(user,"run",id)["status"]!="completed":
        raise ValueError("Select a completed run")
    return dict(url=report_url(id))


@desktop.tool()
def run_combinations(id:UUID,grid:dict[str,list],metric:str="net",execute:bool=False)->dict:
    """Vary a completed run by Cartesian product. First preview count with execute=false.
    After approval execute=true. Grid keys include entry, exit, all.stop.value, L1.strike.steps.
    Single set, up to 100 variations. Rank by net, max_dd, win_rate, expectancy, profit_factor or return_dd.
    Poll get_optimization_progress and get_optimization_results using job_id."""
    user=owner()
    if not grid or metric not in jobs.METRICS:
        raise ValueError("Choose a nonempty grid and supported metric.")
    req=Request.model_validate(store.get(user,"run",id)["request"])
    if execute:
        return call((user,"write"),"optimize_strategy",dict(request=req,grid=grid,metric=metric))
    items=jobs.combinations(req,grid)
    return dict(count=len(items),metric=metric,variations=[r["changes"] for r in items])


@desktop.tool()
def save_run_strategy(id:UUID,name:str)->dict:
    """Save an owned run as a named strategy after the user confirms."""
    user=owner()
    req=store.get(user,"run",id)["request"]
    return dict(strategy_id=call((user,"write"),"save_strategy",dict(request=req,name=name)))


def expose(name):
    spec=TOOLS[name]
    def invoke(**kwargs):
        return call((owner(),"write"),name,kwargs)
    signature=inspect.signature(spec.fn)
    invoke.__signature__=signature.replace(parameters=list(signature.parameters.values())[1:],return_annotation=inspect.Signature.empty)
    desktop.add_tool(invoke,name=name,description=spec.fn.__doc__)


for name in (
    "list_supported_features","get_available_dates","get_trades","get_equity_curve","get_drawdown_curve",
    "get_performance_statistics","compare_monthly_performance","rank_strategy_variations","get_optimization_progress",
    "get_optimization_results","analyze_parameter_sensitivity","analyze_losing_days","analyze_leg_performance",
    "run_monte_carlo","walk_forward_test","list_strategies","get_strategy","retrieve_backtest_history",
    "get_run_configuration","get_backtest_status","compare_backtests","get_atm_strike","get_closest_premium",
    "get_straddle_premium","get_option_chain","get_historical_candles","explain_event"):
    expose(name)


@desktop.tool()
def preview_strategy(strategy:Draft,start:date,end:date,brokerage:float=0,slippage_pct:float=0)->dict:
    """Validate historical NIFTY 0DTE only. Ask for dates. Separate sets for distinct times.
    CE and PE are separate legs. Use ATM, OTM2, ITM1 or PREM100. SL/target are '25%' or '10pt'
    or null. INR basket stop/target per set. close_all for complete exit. before is exclusive.
    Fresh ATM retries execute next observed minute. fall_pct enters after premium drops.
    positive_set=1 gates entry on first set positive gross MTM. Show the preview and ask
    for confirmation before calling backtest_preview. Never approximate unsupported rules."""
    user=owner()
    store.limit(user,"desktop_preview",60)
    if not strategy.sets:
        raise ValueError("At least one set is required.")
    base=Request.model_validate(dict(start=start,end=end,settings=dict(brokerage=brokerage,slippage_pct=slippage_pct),
        portfolio=dict(version="1.0",underlying="NIFTY",dte=0,items=[dict(strategy_id="S1")],
        strategies=[dict(id="S1",entry="09:15",exit="15:29",legs=[
            dict(id="L1",side="sell",option="CE",lots=1,strike=dict(method="strike_offset",steps=0))])])))
    request=compile_draft(base,strategy)
    count=sum(start<=day<=end for day in days())
    if not count:
        raise ValueError("No expiry sessions in this date range.")
    key=token_urlsafe(16)
    with lock:
        while len(pending)>=10:
            pending.pop(next(iter(pending)))
        pending[user,key]=(monotonic(),request)
    return dict(preview_id=key,sessions=count,lot_size=65,prices="Observed minute opens only",
                request=request.model_dump(mode="json",exclude_none=True))


@desktop.tool()
def save_strategy(preview_id:str,name:str)->dict:
    """After explicit confirmation, save an unchanged preview to My strategies for paper deployment. Does not start trading."""
    user=owner()
    with lock:
        record=pending.get((user,preview_id))
    if not record or monotonic()-record[0]>900:
        raise ValueError("Preview expired or used. Preview again before saving.")
    if not name.strip():
        raise ValueError("Choose a strategy name.")
    key=call((user,"write"),"save_strategy",dict(request=record[1],name=name.strip()))
    return dict(strategy_id=str(key),workspace="http://127.0.0.1:8768/strategy.html#algo")


@desktop.tool()
def backtest_preview(preview_id:str)->dict:
    """After user approval, run one unchanged preview within 15 minutes. Historical summary only."""
    user=owner()
    store.limit(user,"desktop_run",20)
    with lock:
        record=pending.pop((user,preview_id),None)
    if not record or monotonic()-record[0]>900:
        raise ValueError("Preview expired or already used. Preview the strategy again.")
    result=run(record[1])
    key=jobs.record_run(user,record[1],result)
    report=result["report"] or {}
    fields=("net","gross","charges","max_dd","win_rate","expectancy","wins","losses","annual")
    return dict(run_id=key,report_url=report_url(key),sessions=len(result["results"]),skipped=len(result["skipped"]),
                trades=sum(len(x["trades"]) for x in result["results"]),
                statistics={k:report[k] for k in fields if k in report})


if __name__=="__main__":
    desktop.run(transport="stdio")
