from unittest.mock import AsyncMock
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from agent.harness import Harness
from agent import planner
from agent.planner import HISTORY, PARTS, INFO
from agent.tools import History, Part
from agent.workflow import build


@pytest.mark.asyncio
@pytest.mark.parametrize("cause",["轴承磨损","叶轮松动"])
async def test_conditional_read(monkeypatch,cause):
    monkeypatch.delenv("DEEPSEEK_API_KEY",raising=False)
    call=AsyncMock(side_effect=[[History(id=1,title="维修",result=cause)],[Part(name="轴承",stock=2)]])
    graph=build(None,call,Harness(),InMemorySaver())
    result=await graph.ainvoke(dict(intent="ask",device=4,message="查最近三次故障，如果有轴承问题就查库存，需要3个"),
        {"configurable":{"thread_id":"test"}})
    matched="轴承" in cause
    assert [arg.args[0] for arg in call.await_args_list]==([HISTORY,PARTS] if matched else [HISTORY])
    assert ("数量不足" if matched else "跳过") in result["answer"]


@pytest.mark.asyncio
async def test_model_cannot_add_writes_or_expand_scope(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY","test")
    for proposed in (["stock","create_repair_order"],["history","stock"],["stock","stock"]):
        monkeypatch.setattr(planner,"propose",AsyncMock(return_value=proposed))
        assert await planner.plan("设备信息及库存",["profile","stock"],Harness())==([INFO,PARTS],"fallback",False)
    monkeypatch.setattr(planner,"propose",AsyncMock(return_value=["stock","profile"]))
    assert await planner.plan("设备信息及库存",["profile","stock"],Harness())==([PARTS,INFO],"model",False)
