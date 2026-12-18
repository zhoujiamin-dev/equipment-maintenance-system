import asyncio
import hmac
import json
import logging
import os
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from agent.runtime import lifespan, BusySession

app = FastAPI(title="设备诊断 Agent", lifespan=lifespan)
capacity = asyncio.Semaphore(int(os.getenv("MAX_ACTIVE", "8")))
active = set()
log = logging.getLogger("uvicorn.error")


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID
    device: int = Field(gt=0)
    action: Literal["ask", "order", "confirm", "cancel", "restore"]
    message: str = Field(max_length=480)
    draft: UUID | None = None
    digest: str | None = None


@app.get("/health")
def health():
    return {"status": "up"}


@app.post("/stream")
async def stream(turn: Turn, x_agent_secret: str = Header(), x_grant: str = Header(),
                 x_actor: int = Header(), x_request_id: UUID = Header()):
    secret = os.getenv("AGENT_SECRET")
    if not secret or not hmac.compare_digest(secret, x_agent_secret):
        raise HTTPException(403)
    key = f"{x_actor}:{turn.device}:{turn.session_id}"

    def audit(stage, **fields):
        log.info(json.dumps(dict(request_id=str(x_request_id),trace_id=str(x_request_id),
                                 session_id=str(turn.session_id),stage=stage,**fields)))

    async def events():
        if key in active or capacity.locked():
            audit("busy")
            yield frame({"stage": "error", "message": "任务繁忙，请稍后恢复"})
            return
        active.add(key)
        try:
            from agent.workflow import execute
            async with capacity, asyncio.timeout(float(os.getenv("TASK_SECONDS", "55"))):
                async for event in execute(turn, key, x_grant):
                    audit(event["stage"], tools=event.get("tools",[]), budget=event.get("budget",{}))
                    yield frame(event)
        except BusySession:
            audit("busy")
            yield frame({"stage":"error","message":"会话正在其他实例处理，请稍后恢复"})
        except Exception as exc:
            audit("error",failure=type(exc).__name__)
            yield frame({"stage": "error", "message": "任务中断，请恢复会话核对进度或手工报修"})
        finally:
            active.discard(key)

    return StreamingResponse(events(), media_type="text/event-stream")


def frame(data):
    return "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"
