"""Demo-only cross-role integration. No business order should be created."""
import os
import json
from uuid import uuid4
from contextlib import closing
import httpx


def login(role):
    client = httpx.Client(base_url=os.getenv("LAB_URL","http://127.0.0.1:8080"),
                          trust_env=False, timeout=75)
    result = client.post("/auth/login",json={"username":"demo-"+role,
                                             "password":"Lab-"+role+"-V2!"}).raise_for_status().json()
    assert result["data"]["role"] == role.upper()
    client.headers["Authorization"] = "Bearer "+result["data"]["token"]
    return client


def verify():
    if not __debug__ or os.getenv("LAB_DISPOSABLE") != "yes":
        raise RuntimeError("Use a disposable demo installation with assertions enabled")
    with closing(login("worker")) as worker, closing(login("viewer")) as viewer, closing(login("admin")) as admin:
        devices = worker.get("/equipment/list").json()["data"]
        motor, pump = [next(d["id"] for d in devices if d["equipmentNo"]==code)
                       for code in ("EM-V2-M", "EM-V2-P")]
        sid = str(uuid4())
        def turn(client, action, draft=None, message="", device=motor, denied=False):
            values = {k:draft[k] for k in ("digest","draft")} if draft else {}
            r = client.post("/agent/stream",json=dict(action=action,device=device,
                            session_id=sid,message=message,**values))
            if denied:
                assert r.status_code==403
                return
            return [json.loads(s[6:]) for s in r.raise_for_status().text.splitlines() if s.startswith("data: ")][-1]

        def count():
            return worker.get("/work-order/page", params={"equipmentId":motor}).json()["data"]["total"]

        before = count()
        assert viewer.post("/work-order/add",json={"equipmentId":motor,"title":"denied"}).status_code==403
        assert worker.post("/mcp",json={}).status_code==403
        assert viewer.get(f"/parts/{motor}").status_code==200
        turn(viewer,"order",denied=True)
        assert "不足" in turn(worker,"ask",message="空压机异常振动")["answer"]
        report = turn(worker,"ask",message="电机运行持续30分钟振动并伴随温度升高")["report"]
        assert report["sources"] and report["parts"], report["mode"]
        draft = turn(worker,"order")["draft"]
        for other in (turn(admin,"restore"),turn(worker,"restore",device=pump)):
            assert other["stage"]=="result" and not other.get("history") and not other.get("draft")
        assert turn(admin,"confirm",draft)["stage"]=="error"
        turn(viewer,"confirm",draft,denied=True)
        assert turn(worker,"confirm",dict(draft,digest="changed"))["stage"]=="error"
        assert turn(worker,"restore")["draft"]==draft
        assert "已取消" in turn(worker,"cancel",draft)["answer"]
        assert turn(worker,"confirm",draft)["stage"]=="error"
        assert count()==before
        print(report["mode"],"role, scope, tamper, restore, cancel, replay OK. Orders", before, count())


if __name__ == "__main__":
    verify()
