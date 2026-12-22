"""Create an isolated repair; verify provenance and withdrawal over the live gateway."""
from contextlib import closing
from uuid import uuid4
import json
import os
from scripts.approval_regression import login


def run():
    if not __debug__ or os.getenv("LAB_DISPOSABLE")!="yes":
        raise RuntimeError("Requires a disposable database")
    with closing(login("worker")) as worker, closing(login("admin")) as admin, closing(login("viewer")) as viewer:
        device = next(r for r in worker.get("/equipment/list").json()["data"] if r["equipmentNo"]=="EM-V2-M")
        did=device["id"]
        order=worker.post("/work-order/add",json=dict(title="复测主轴",equipmentId=did),
                          headers={"Idempotency-Key":uuid4().hex}).json()["data"]
        base=f"/work-order/{order}"
        path=base+"/feedback"
        form=dict(cause="联轴器安装偏差",solution="已由检修人员复测确认")
        review=path+"/review"
        approve={"decision":"VERIFIED"}

        def memory():
            r=worker.post("/agent/stream",json=dict(action="ask",session_id=str(uuid4()),
                    device=did,message="负载运行30分钟后电机振动，温度升高"))
            last=[json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")][-1]
            assert last.get("report"), last.get("message",last.get("errors"))
            assert not last.get("errors"), last["errors"]
            return [row["order"] for row in last["report"]["experience"]]

        assert worker.post(path,json=form).json()["code"]==409
        assert worker.put(base+"/status",params=dict(status="处理中",version=0)).json()["code"]==200
        assert worker.put(base+"/complete",params=dict(result="已复测",version=1)).json()["code"]==200
        assert viewer.post(path,json=form).status_code==403
        assert worker.post(path,json=form).json()["data"]["state"]=="PENDING"
        assert worker.put(review,json=approve).status_code==403
        assert worker.post(path,json=form).json()["code"]==409
        assert order not in memory()
        assert admin.put(review,json=approve).json()["data"]["state"]=="VERIFIED"
        assert admin.put(review,json=approve).json()["code"]==409
        assert order in memory()
        try:
            assert worker.put("/equipment/update",json=dict(device,model="QA-different")).json()["code"]==200
            assert order not in memory()
        finally:
            worker.put("/equipment/update",json=device).raise_for_status()
        assert admin.put(review,json={"decision":"REVOKED"}).json()["data"]["state"]=="REVOKED"
        assert order not in memory()
        assert admin.delete(base).json()["code"]==409
        print("Feedback pending, RBAC, verify, model change, revoke and retention OK",order)


if __name__=="__main__":
    run()
