import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4
import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from agent import main, workflow
from agent.tools import Device


@pytest.mark.asyncio
async def test_busy_timeout_and_release(monkeypatch):
    monkeypatch.setenv("AGENT_SECRET", "unit-service")
    monkeypatch.setenv("TASK_SECONDS", "5")
    monkeypatch.setattr(main, "capacity", asyncio.Semaphore(2))
    started, release = asyncio.Event(), asyncio.Event()

    async def delayed(turn, key, grant):
        started.set()
        await release.wait()
        yield {"stage":"result"}

    monkeypatch.setattr(workflow,"execute",delayed)
    body = dict(device=4, session_id=str(uuid4()), message="设备档案", action="ask")
    headers = {"X-Agent-Secret":"unit-service","X-Request-Id":str(uuid4()),"X-Grant":"unit","X-Actor":"5"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),
                                 base_url="http://test", headers=headers) as client:
        assert (await client.post("/stream",json=body,headers={"X-Agent-Secret":"invalid"})).status_code==403
        assert (await client.post("/stream",json=dict(body,actor=1))).status_code==422
        first = asyncio.create_task(client.post("/stream",json=body))
        await asyncio.wait_for(started.wait(),2)
        assert "繁忙" in (await client.post("/stream",json=body)).text
        async with main.capacity:
            assert "繁忙" in (await client.post("/stream",json=dict(body,device=5))).text
        release.set()
        assert "result" in (await first).text
        release.clear()
        monkeypatch.setenv("TASK_SECONDS","0.02")
        assert "中断" in (await client.post("/stream",json=body)).text
        assert not main.active and not main.capacity.locked()
        release.set()
        assert "result" in (await client.post("/stream",json=body)).text


@pytest.mark.asyncio
async def test_budget_retains_valid_read(monkeypatch):
    monkeypatch.setenv("MAX_TOOLS","1")
    call=AsyncMock(return_value=Device(id=4,equipmentName="主轴",equipmentType="电机",status="正常"))
    turn=main.Turn(device=4,session_id=uuid4(),message="电机运行30分钟后异常振动",action="ask")
    events=[e async for e in workflow.run(turn,"budget",None,call,InMemorySaver())]
    assert any(e["stage"]=="error" and "预算" in e["message"] for e in events)
    assert events[-1]["results"]["get_device_info"]["id"]==4
    assert not events[-1]["draft"] and not events[-1]["report"]
    call.assert_awaited_once()


@pytest.mark.asyncio
async def test_failed_tool_has_own_stage(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY",raising=False)
    monkeypatch.delenv("BGE_URL",raising=False)
    call=AsyncMock(side_effect=[Device(id=4,equipmentName="主轴",equipmentType="电机",status="正常"),
                                ValueError("unavailable"),[]])
    turn=main.Turn(device=4,session_id=uuid4(),message="电机运行30分钟后异常振动",action="ask")
    events=[e async for e in workflow.run(turn,"failed",None,call,InMemorySaver())]
    assert [(e["tools"][0],e["ok"]) for e in events if e["stage"]=="observe"]==[
        ("get_device_info",True),("search_maintenance_history",False),("query_spare_parts",True)]
    assert events[-1]["errors"] and events[-1]["report"]["sources"]
