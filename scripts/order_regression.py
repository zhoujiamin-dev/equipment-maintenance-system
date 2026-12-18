"""Mutating integration check. Only use on a disposable test deployment."""
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx


def check(url, token, device, db=None):
    key = uuid4().hex
    with httpx.Client(base_url=url, headers={"Authorization": "Bearer "+token}, trust_env=False, timeout=20) as api:
        def create(k, title):
            return api.post("/work-order/add", headers={"Idempotency-Key": k},
                            json={"equipmentId":device,"title":title}).raise_for_status().json()

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda _: create(key, "振动"), range(24)))
        from collections import Counter
        codes = Counter(x["code"] for x in results)
        print("create responses", dict(codes))
        assert codes == {200:24}, [r for r in results if r["code"] != 200][:3]
        ids = {x["data"] for x in results}
        assert len(ids) == 1
        first = ids.pop()
        assert create(key,"篡改")["code"] == 409
        other = create(key+"b","独立温升")["data"]
        assert other and first != other
        if db is not None:
            with db.cursor() as cur:
                cur.execute("SELECT id,title FROM work_order WHERE equipment_id=%s AND status='待处理' ORDER BY id", (device,))
                assert cur.fetchall() == ((first,"振动"),(other,"独立温升"))

        def state():
            return api.get(f"/equipment/{device}").json()["data"]["status"]

        def change(order, status, version):
            return api.put(f"/work-order/{order}/status", params=dict(status=status,version=version)).json()["code"]

        assert state() == "故障"
        assert change(first,"已完成",0) == 2006
        assert change(first,"处理中",9) == 409
        with ThreadPoolExecutor(4) as pool:
            codes = list(pool.map(lambda _: change(first,"处理中",0), range(4)))
        assert codes.count(200) == 1 and state() == "维修中"
        assert change(other,"已驳回",0) == 200 and state() == "维修中"
        assert api.put(f"/work-order/{first}/complete",params={"result":" "}).json()["code"] == 2008
        assert api.put(f"/work-order/{first}/complete",params={"result":"测试完成"}).json()["code"] == 200
        assert state() == "正常" and create(key, "振动")["data"] == first
        print("24 requests, one id, separate fault, version, transition and aggregate checks passed", first, other)


if __name__ == "__main__":
    if os.environ.get("LAB_DISPOSABLE") != "yes" or not __debug__:
        raise SystemExit("Enable assertions and use a disposable test database")
    import pymysql
    with pymysql.connect(host="127.0.0.1", port=int(os.environ["LAB_PORT"]),
                         user=os.environ["LAB_USER"], password=os.environ["LAB_PASSWORD"],
                         database=os.environ["LAB_DATABASE"], autocommit=True) as conn:
        check(os.environ["LAB_URL"], os.environ["LAB_TOKEN"], int(os.environ["LAB_DEVICE"]), conn)
