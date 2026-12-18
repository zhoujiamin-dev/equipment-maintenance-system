"""Warm-cache read probe. Run alone on a disposable Compose project."""
import json
import math
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from scripts.approval_regression import login


def counters():
    raw = subprocess.check_output(["docker","compose","exec","-T","redis","redis-cli","INFO","stats"],text=True)
    return {k:int(v) for k,v in (s.split(":",1) for s in raw.splitlines() if s.startswith("keyspace_"))}


def measure():
    if os.getenv("LAB_DISPOSABLE")!="yes" or not __debug__:
        raise RuntimeError("Use isolated MySQL and Redis")
    with closing(login("worker")) as client:
        device = next(d for d in client.get("/equipment/list").json()["data"] if d["equipmentNo"]=="EM-V2-M")
        def read(_):
            start = time.perf_counter()
            result = client.get("/equipment/"+str(device["id"])).raise_for_status().json()
            assert result["code"]==200 and result["data"]["id"]==device["id"]
            return round((time.perf_counter()-start)*1000,3)
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(read,range(20)))
            before = counters()
            start = time.perf_counter()
            samples = list(pool.map(read,range(100)))
            elapsed = time.perf_counter()-start
            after = counters()
    hits, misses = [after[k]-before[k] for k in ("keyspace_hits","keyspace_misses")]
    return dict(route="/equipment/{id}",device=device["equipmentNo"],workers=4,warmup=20,
        hits=hits,misses=misses,hit_rate=hits/(hits+misses) if hits+misses==len(samples) else None,
        qps=round(len(samples)/elapsed,2),samples_ms=samples,
        latency_ms={str(p):sorted(samples)[math.ceil(p*len(samples)/100)-1] for p in (50,95,99)})


if __name__=="__main__":
    print(json.dumps(measure(),indent=2))
