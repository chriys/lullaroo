import asyncio
import inspect
import os
import tempfile
from typing import TypedDict

from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

print("AsyncSqliteSaver:", inspect.signature(AsyncSqliteSaver.from_conn_string))
print(
    "ChatOpenAI:",
    [p for p in inspect.signature(ChatOpenAI).parameters if p in ("model", "base_url", "api_key")],
)


class S(TypedDict):
    x: int


def gate(s):
    d = interrupt({"gate": "demo", "x": s["x"]})
    return {"x": d.get("x", 9)}


b = StateGraph(S)
b.add_node("gate", gate)
b.add_edge(START, "gate")
b.add_edge("gate", END)


async def main():
    d = tempfile.mkdtemp()
    async with AsyncSqliteSaver.from_conn_string(os.path.join(d, "c.db")) as saver:
        g = b.compile(checkpointer=saver)
        cfg = {"configurable": {"thread_id": "t1"}}
        await g.ainvoke({"x": 1}, cfg)
        snap = await g.aget_state(cfg)
        print(
            "next:",
            snap.next,
            "interrupts:",
            snap.interrupts,
            "value:",
            snap.interrupts[0].value if snap.interrupts else None,
        )
        out = await g.ainvoke(Command(resume={"x": 42}), cfg)
        print("after resume:", out)
        snap = await g.aget_state(cfg)
        print("next2:", snap.next, "interrupts2:", snap.interrupts)


asyncio.run(main())
