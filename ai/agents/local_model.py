"""Opt-in local inference. Model output can suggest text, never invoke a tool."""
import os
import time
from typing import Literal
import ollama
from pydantic import Field
from shared.strategy import Contract
from ai.config import HOST, GENERATION, OPTIONS, MODEL_NAME, ROOT
from dotenv import dotenv_values
from ipaddress import IPv4Address, IPv4Network
from ai.memory import store
from ai.guardrails.policy import screen


class Rewrite(Contract):
    suggestion: str = Field(max_length=600)


class Commentary(Contract):
    focus: Literal["drawdown","expectancy","win_rate"]


def remote():
    cfg=dotenv_values(ROOT/'.env',interpolate=False)
    ip=cfg.get('ZENTRIX_QWEN_IP')
    token=cfg.get('ZENTRIX_QWEN_TOKEN')
    if not ip or not token:
        return None
    try:
        addr=IPv4Address(ip)
    except ValueError:
        return None
    if addr in IPv4Network('100.64.0.0/10') and len(token)>=32:
        return str(addr),token

def enabled():
    return os.getenv("ZENTRIX_MODEL_ENABLED")=="1" or bool(remote())

def model_client():
    peer=remote()
    if peer:
        ip,token=peer
        return ollama.Client(host=f'http://{ip}:11435',headers={'Authorization':'Bearer '+token},
                             follow_redirects=False,timeout=95,trust_env=False),'qwen3:8b'
    return ollama.Client(host=HOST,timeout=75,trust_env=False),os.getenv("ZENTRIX_LOCAL_MODEL",MODEL_NAME)


def structured(owner,schema,system,prompt):
    if not enabled():
        raise ValueError("Model disabled")
    store.limit(owner,"inference",6)
    client,model=model_client()
    if "cloud" in model.lower():
        raise ValueError("Use a locally installed model")
    start=time.monotonic()
    info=dict(model=model,success=False)
    try:
        with GENERATION:
            r=client.chat(model=model,
                messages=[dict(role="system",content=system),dict(role="user",content=prompt)],
                format=schema.model_json_schema(), options=OPTIONS,keep_alive="1m")
        info.update(input_tokens=r.prompt_eval_count,output_tokens=r.eval_count,
                    tokens_per_second=round((r.eval_count or 0)*1e9/r.eval_duration,2) if r.eval_duration else 0)
        answer=schema.model_validate_json(r.message.content,strict=True)
        info.update(success=True)
        return answer
    finally:
        info.update(latency_ms=round(1000*(time.monotonic()-start)))
        store.save(owner,"inference",info)


def rewrite(owner,message):
    screen(message)
    suggestion=structured(owner,Rewrite,
        "Rewrite the historical NIFTY instruction using buy/sell, ATM, CE/PE or straddle, "
        "lots, enter HH:MM, exit HH:MM, SL and target. Preserve all numbers, units and conditions. "
        "Never fill missing values. Return empty suggestion when uncertain.",message).suggestion
    screen(suggestion)
    return suggestion


def commentary(owner,metrics):
    focus=structured(owner,Commentary,"Choose one recorded metric to explain to a backtest user.",
                     str(metrics)).focus
    return {"drawdown":"Drawdown measures the largest decline from a previous equity peak.",
            "expectancy":"Expectancy is average net profit or loss per traded session.",
            "win_rate":"Win rate counts profitable sessions and does not measure the size of losses."}[focus]
