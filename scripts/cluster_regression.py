"""Two Java endpoints sharing a disposable database, Redis and checkpoint store."""
from contextlib import closing
import os
import json
from uuid import uuid4
from scripts.approval_regression import login


def check(*, fresh=False):
    if not __debug__ or os.getenv("LAB_DISPOSABLE")!="yes":
        raise RuntimeError("Disposable lab only")
    sid=str(uuid4())
    with closing(login("worker")) as a, closing(login("worker")) as b, closing(login("admin")) as admin:
        b.base_url=os.environ["LAB_PEER"]
        assert a.base_url!=b.base_url
        number = "EM-V2-M"
        if fresh:
            number = "QA-" + sid[:12]
            created = a.post("/equipment/add",json=dict(equipmentNo=number,equipmentName="回归电机",
                                                        equipmentType="电机",status="正常"))
            assert created.json()["code"]==200
        device=next(d for d in a.get("/equipment/list").json()["data"] if d["equipmentNo"]==number)
        did=device["id"]
        def post(client, action, proof=None):
            question="电机负载运行30分钟后异常振动且温度升高" if action=="ask" else ""
            r=client.post("/agent/stream",json=dict(session_id=sid,device=did,action=action,message=question,**(proof or {})))
            return [json.loads(s[6:]) for s in r.raise_for_status().text.splitlines() if s.startswith("data: ")][-1]
        def count(**filters):
            return a.get("/work-order/page",params={"equipmentId":did,**filters}).json()["data"]["total"]
        before=count()
        pending, active = count(status="待处理"), count(status="处理中")
        if fresh:
            assert before == 0
        expected = "维修中" if active else "故障" if pending else "正常"
        assert post(a,"ask")["report"]["sources"]
        draft=post(b,"order")["draft"]
        proof={k:draft[k] for k in ("draft","digest")}
        receipt=dict(**proof,session_id=sid,device=did)
        assert admin.post("/agent/receipt",json=receipt).json()["code"]==404
        assert a.post("/agent/receipt",json=receipt).json()["state"]=="PENDING_CONFIRMATION"
        # Discard the entire first result, as a client with a dropped acknowledgement would.
        post(a,"confirm",proof)
        result=post(b,"restore")
        oid=result["results"]["create_repair_order"]["orderId"]
        assert post(b,"confirm",proof)["results"]["create_repair_order"]["orderId"]==oid
        assert a.post("/agent/receipt",json=receipt).json()["orderId"]==oid
        assert count()==before+1
        device["status"]="正常"
        assert a.put("/equipment/update",json=device).json()["code"]==200
        assert b.get(f"/equipment/{did}").json()["data"]["status"]==("维修中" if active else "故障")
        assert admin.delete(f"/work-order/{oid}").json()["code"]==409
        assert a.put(f"/work-order/{oid}/status",params=dict(status="处理中",version=0)).json()["code"]==200
        assert b.get(f"/equipment/{did}").json()["data"]["status"]=="维修中"
        assert b.put(f"/work-order/{oid}/complete",params=dict(result="已复测",version=1)).json()["code"]==200
        assert a.get(f"/equipment/{did}").json()["data"]["status"]==expected
        assert count(status="待处理")==pending and count(status="处理中")==active
        print("Cross-instance recovery, replay, receipt ownership, status protection and eviction OK",oid,expected)


if __name__=="__main__":
    check()
    check(fresh=True)
