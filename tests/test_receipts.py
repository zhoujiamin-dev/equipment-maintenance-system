from uuid import uuid4
from unittest.mock import AsyncMock
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from agent.main import Turn
from agent.workflow import build, run, CREATE
from agent.harness import Harness


@pytest.mark.asyncio
@pytest.mark.parametrize("state",["SUCCEEDED","EXPIRED","CANCELLED"])
async def test_recover_after_interruption_without_reexecuting(state):
    sid, draft = uuid4(), uuid4()
    cfg = {"configurable":{"thread_id":str(sid)}}
    store = InMemorySaver()
    call = AsyncMock()
    client = AsyncMock()
    class Reply:
        def raise_for_status(self):
            return self
        def json(self):
            return dict(draft=str(draft), digest="hash",content=client.post.call_args.kwargs["json"])
    client.post.return_value = Reply()
    graph = build(client,call,Harness(),store)
    await graph.ainvoke(dict(intent="order",message="",device=3,fault="振动",results={},
                            report={"recommend_order":True,"basis":["A"]}),cfg)
    turn = Turn(device=3,session_id=sid,action="restore",message="")
    lookup = AsyncMock(return_value=dict(state=state,orderId=67 if state=="SUCCEEDED" else None))
    for _ in range(2):
        last = [e async for e in run(turn,str(sid),client,call,store,lookup)][-1]
        assert not last["draft"]
        assert (last["results"].get(CREATE,{}).get("orderId")==67)==(state=="SUCCEEDED")
    assert not (await graph.aget_state(cfg)).next
    call.assert_not_awaited()
