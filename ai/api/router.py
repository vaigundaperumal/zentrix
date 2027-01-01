"""Account-scoped local workspace API."""
import time
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Request, HTTPException
from pydantic import Field, ValidationError
from shared.strategy import Contract
from ai.memory import store

router=APIRouter(prefix="/api/ai")


class Chat(Contract):
    thread:UUID
    action:Literal["generate_strategy","update_strategy","run_backtest","optimize_strategy","analysis","resume"]
    arguments:dict


def identity(req):
    return req.state.user[0],"write"


@router.post("/{tool}")
def api(tool:str,req:Request,body:dict):
    from ai.tools.registry import call
    started=time.monotonic()
    try:
        user=identity(req)
        if int(req.headers.get("content-length","0"))>65536:
            raise HTTPException(413,"Payload too large")
        if tool=="chat":
            from ai.orchestrator.graph import workflow
            store.limit(user[0],"chat",20)
            chat=Chat.model_validate(body)
            status="failed"
            try:
                answer=workflow(user,chat.thread,chat.action,chat.arguments)
                status="clarification" if answer["question"] else "ok"
                return answer
            except PermissionError:
                status="denied"
                raise
            finally:
                store.audit(user[0],"workflow",status,round((time.monotonic()-started)*1000))
        return call(user,tool,body)
    except PermissionError:
        raise HTTPException(403,"Check workspace access or use historical strategy instructions only.")
    except ValidationError as e:
        raise HTTPException(422,e.errors()[0]["msg"])
    except ValueError as e:
        raise HTTPException(422,str(e)[:300])
    except KeyError:
        raise HTTPException(409,"No completed results available")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503,"Workspace unavailable. Check the local database and Redis services.")
