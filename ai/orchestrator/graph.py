"""Per-user LangGraph checkpoints. No model receives tool execution privileges."""
from typing import TypedDict
from uuid import uuid4
from fastapi import HTTPException
from psycopg import connect
from psycopg.rows import dict_row
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.postgres import PostgresSaver
from langchain_core.tools import StructuredTool

from ai.health import local_url
from ai.guardrails.policy import screen
from ai.memory import store
from ai.tools.registry import TOOLS, call


class State(TypedDict,total=False):
    action:str
    arguments:dict
    answer:dict
    question:str


def graph(user,saver):
    def invoke(name,args):
        spec=TOOLS[name]
        tool=StructuredTool.from_function(func=lambda **kw:call(user,name,kw),
            name=name,description=spec.fn.__doc__,args_schema=spec.inputs)
        return tool.invoke(args)

    def understand(state):
        try:
            result=invoke(state["action"],state["arguments"])
            return dict(answer=result,question="")
        except (ValueError,HTTPException) as e:
            return dict(question=str(getattr(e,"detail",e))[:300],answer={})

    def clarify(state):
        reply=interrupt(state["question"])
        args=state["arguments"].copy()
        if "risk unit" in state["question"] and reply.strip().lower() in ("%","percent","points","pts"):
            import re
            args["message"]=re.sub(r"(?i)\b(sl|target|stop[- ]?loss)\s+(?:of\s+)?(\d+(?:\.\d+)?)(?![\d.])(?!(?:\s*)(?:%|points?|pts?))",lambda m:m[0]+" "+reply,args["message"])
            args["message"]=re.sub(r"(?i)\b(\d+(?:\.\d+)?)\s+(sl|target|stop[- ]?loss)\b",lambda m:m[1]+" "+reply+" "+m[2],args["message"])
        else:
            args["message"]=args["message"]+" "+reply
        screen(args["message"])
        return dict(arguments=args)

    def validation(state):
        return dict(answer=invoke("validate_strategy",dict(request=state["answer"])))

    def submit(state):
        return dict(answer=invoke(state["action"],state["arguments"]))

    def analysis(state):
        metrics=invoke("get_performance_statistics",state["arguments"])
        if not metrics:
            raise ValueError("No traded sessions")
        text=(f"Net INR {metrics['net']:,.2f} over {metrics['sessions']} sessions. "
              f"Win rate {metrics['win_rate']}%. Maximum drawdown INR {metrics['max_dd']:,.2f}. "
              f"Average session INR {metrics['expectancy']:,.2f}.")
        from ai.agents.local_model import enabled, commentary
        if enabled():
            try:
                text+=" "+commentary(user[0],metrics)
            except Exception:
                text+=" Local model unavailable."
        return dict(answer=dict(text=text,metrics=metrics))

    g=StateGraph(State)
    for name,fn in [("understand",understand),("clarify",clarify),("validate",validation),
                    ("backtest",submit),("optimize",submit),("analysis",analysis)]:
        g.add_node(name,fn)
    g.add_conditional_edges(START,lambda s:{"generate_strategy":"understand",
        "update_strategy":"understand","run_backtest":"backtest",
        "optimize_strategy":"optimize","analysis":"analysis"}[s["action"]])
    g.add_conditional_edges("understand",lambda s:"clarify" if s["question"] else "validate")
    g.add_edge("clarify","understand")
    for name in ("validate","backtest","optimize","analysis"):
        g.add_edge(name,END)
    return g.compile(checkpointer=saver)


def workflow(user,thread,action,args):
    owner=user[0]
    key=f"{owner}:{thread}"
    config={"configurable":{"thread_id":key}}
    if action=="resume" and set(args)!={"message"}:
        raise ValueError("Reply with a message")
    if "message" in args:
        if not isinstance(args["message"],str):
            raise ValueError("Text required")
        screen(args["message"])
    with store.cache().lock("zentrix:chat:"+key,timeout=180,blocking_timeout=2):
        with connect(local_url("DATABASE_URL"),autocommit=True,prepare_threshold=0,
                     row_factory=dict_row) as db:
            saver=PostgresSaver(db)
            saver.setup()
            app=graph(user,saver)
            if action!="resume":
                t=TOOLS["get_performance_statistics" if action=="analysis" else action]
                if t.permission=="write" and user[1]!="write":
                    raise PermissionError()
                args=t.inputs.model_validate(args).model_dump(mode="json")
            start=dict(action=action,arguments=args,answer={},question="")
            if action=="resume":
                if not app.get_state(config).next:
                    raise ValueError("No pending question")
                start=Command(resume=args["message"])
            elif app.get_state(config).next:
                raise ValueError("Answer the pending question or start a new conversation")
            store.save(owner,"message",dict(thread=str(thread),role="user",action=action,args=args))
            out=app.invoke(start,config)
            response=dict(question=out["question"],answer=out["answer"])
            if response["question"]:
                from ai.agents.examples import suggest
                response["example"]=suggest(out["arguments"]["message"])
            store.save(owner,"message",dict(thread=str(thread),role="assistant",**response))
            return response
