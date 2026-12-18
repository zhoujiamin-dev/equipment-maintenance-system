"""Read-only benchmark. Use a dedicated MySQL instance for global select counts."""
import concurrent.futures as cf
import json
import math
import os
import time

import httpx
import pymysql


def run(db, url, token, device=3):
    cur = db.cursor()
    cur.execute("EXPLAIN SELECT * FROM work_order WHERE equipment_id=%s AND status='已完成' ORDER BY update_time DESC", (device,))
    plan = dict(zip([x[0] for x in cur.description], cur.fetchone()))
    cur.execute("SELECT COUNT(*) FROM work_order")
    size = cur.fetchone()[0]

    def count():
        cur.execute("SHOW GLOBAL STATUS LIKE 'Com_select'")
        return int(cur.fetchone()[1])

    with httpx.Client(base_url=url, headers={"Authorization": "Bearer " + token}, trust_env=False) as client:
        def request(_):
            start = time.perf_counter()
            r = client.get(f"/work-order/history/{device}").raise_for_status().json()
            assert r["code"] == 200 and r["data"]
            return round((time.perf_counter() - start)*1000, 3)

        with cf.ThreadPoolExecutor(4) as pool:
            list(pool.map(request, range(20)))
            baseline = count()
            start = time.perf_counter()
            samples = list(pool.map(request, range(100)))
            seconds = time.perf_counter() - start
            selects = count() - baseline
    return dict(rows=size, explain=plan, workers=4, warmup=20, selects=selects,
                qps=round(len(samples)/seconds, 2), cache_hit_rate=None,
                latency_ms={str(q): sorted(samples)[math.ceil(len(samples)*q/100)-1] for q in (50,95,99)},
                samples_ms=samples)


if __name__ == "__main__":
    conn = pymysql.connect(host="127.0.0.1", port=int(os.environ["LAB_PORT"]),
                           user=os.environ["LAB_USER"], password=os.environ["LAB_PASSWORD"],
                           database=os.environ["LAB_DATABASE"], autocommit=True)
    print(json.dumps(run(conn, os.environ["LAB_URL"], os.environ["LAB_TOKEN"]), indent=2))
