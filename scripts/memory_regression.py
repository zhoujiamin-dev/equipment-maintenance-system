"""Probe real MCP cache invalidation on a newly allocated disposable device."""
from contextlib import closing
from uuid import uuid4
import json
import os
from scripts.approval_regression import login


if __name__ == "__main__":
    if not __debug__ or os.getenv("LAB_DISPOSABLE")!="yes":
        raise RuntimeError("Use an isolated demo deployment")
    with closing(login("admin")) as user:
        number = "QA-"+uuid4().hex[:12]
        row = dict(equipmentNo=number,equipmentName="回归电机",equipmentType="电机",model="QA1")
        assert user.post("/equipment/add",json=row).json()["code"]==200
        devices = user.get("/equipment/list").json()["data"]
        device, = [d["id"] for d in devices if d["equipmentNo"]==number]
        session = str(uuid4())
        def ask():
            response = user.post("/agent/stream",json=dict(action="ask",session_id=session,device=device,
                                                            message="设备档案"))
            events = [json.loads(s[6:]) for s in response.text.splitlines() if s.startswith("data: ")]
            return events[-1]["results"]["get_device_info"]
        try:
            assert ask()["model"]=="QA1"
            assert user.put("/equipment/update",json=dict(row,id=device,model="QA2")).json()["code"]==200
            assert ask()["model"]=="QA2"
            print("Same session reads refreshed equipment model",session)
        finally:
            record=user.get(f"/equipment/{device}").json()["data"]
            if record and record["equipmentNo"]==number:
                assert user.delete(f"/equipment/{device}").json()["code"]==200
