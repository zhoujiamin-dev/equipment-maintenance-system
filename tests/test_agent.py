import asyncio
from uuid import uuid4
from unittest.mock import AsyncMock

import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent.harness import BudgetExceeded, Harness
from agent.main import Turn
from agent.tools import Created
from agent.workflow import build, run


@pytest.mark.parametrize("name",["steps","tools","tokens","models"])
def test_budget(name):
    h = Harness()
    h.charge(name,h.limits[name])
    with pytest.raises(BudgetExceeded):
        h.charge(name)


@pytest.mark.asyncio
async def test_control():
    h = Harness()
    call = AsyncMock(side_effect=TimeoutError)
    with pytest.raises(PermissionError):
        await h.invoke(call,"create_repair_order",{})
    assert not call.called
    with pytest.raises(TimeoutError):
        await h.invoke(call,"get_device_info",{"device":3})
    assert call.await_count == 2
    with pytest.raises(BudgetExceeded):
        await h.invoke(call,"get_device_info",{"device":3})
    with pytest.raises(TimeoutError):
        await Harness(confirmed=True).invoke(call,"create_repair_order",{})
    assert call.await_count == 3
    with pytest.raises(BudgetExceeded):
        for _ in range(7):
            h.step("loop")
    h.start -= 60
    with pytest.raises(BudgetExceeded):
        h.step("observe")


@pytest.mark.asyncio
@pytest.mark.parametrize("decision",["confirm","cancel"])
async def test_resume(tmp_path,decision):
    path = str(tmp_path/"resume.sqlite")
    session = uuid4()
    cfg = {"configurable":{"thread_id":"user:3:"+str(session)}}
    key = cfg["configurable"]["thread_id"]
    draft_id = uuid4()
    client = AsyncMock()
    class Reply:
        def raise_for_status(self):
            return self

        def json(self):
            return {"draft":str(draft_id),"digest":"hash","content":client.post.call_args.kwargs["json"]}

    client.post.return_value = Reply()
    call = AsyncMock(return_value=Created(orderId=5))
    async with AsyncSqliteSaver.from_conn_string(path) as saver:
        graph = build(client,call,Harness(),saver)
        await graph.ainvoke(dict(intent="order",message="",device=3,fault="异常",results={},
                                 report={"recommend_order":True,"basis":["资料"]}),cfg)
        assert (await graph.aget_state(cfg)).next == ("approve",)
        assert not call.called

    async with AsyncSqliteSaver.from_conn_string(path) as saver:
        turn = Turn(message="",action=decision,device=3,session_id=session,draft=draft_id,digest="bad")

        async def last(k):
            return [e async for e in run(turn,k,client,call,saver)][-1]

        assert (await last(key))["stage"]=="error"
        turn.digest="hash"
        assert (await last("other"))["stage"]=="error"
        assert (await last(key))["stage"]=="result"
        assert (await last(key))["stage"]=="error"
        assert call.await_count == int(decision=="confirm")


@pytest.mark.asyncio
async def test_outside_scope_short_circuits_without_business_calls():
    from langgraph.checkpoint.memory import InMemorySaver
    call=AsyncMock()
    graph=build(None,call,Harness(),InMemorySaver())
    state=await graph.ainvoke(dict(intent="ask",message="空压机振动",device=3),
                             {"configurable":{"thread_id":"scope"}})
    assert "不足" in state["answer"] and not state["report"]
    call.assert_not_awaited()
