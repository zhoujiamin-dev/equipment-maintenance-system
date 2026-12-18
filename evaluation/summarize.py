"""Aggregate recorded results without additional external calls."""
import json
import math
import sys
from pathlib import Path
from statistics import mean


def read(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf8").splitlines()]


def avg(values):
    return round(mean(values),4) if values else None


def summary(rows, scores):
    arms = ("direct","v1","hybrid","agent")
    keys = {(r["id"],r["arm"]) for r in rows}
    if len(keys)!=len(rows):
        raise ValueError("Duplicate arm and case")
    common = set.intersection(*[{r["id"] for r in rows if r["arm"]==arm and "error" not in r} for arm in arms])
    out = {}
    for arm in arms:
        group = [r for r in rows if r["arm"]==arm]
        pairs = [r for r in group if r["id"] in common]
        latencies = sorted(r["latency_ms"] for r in pairs)
        tokens = [r["tokens"] for r in pairs if r.get("tokens") is not None]
        entry = dict(attempts=len(group), errors=sum("error" in r for r in group),paired_n=len(pairs),
                     tokens_n=len(tokens),avg_tokens=avg(tokens),
                     latency_ms={str(p):latencies[math.ceil(len(pairs)*p/100)-1] if pairs else None
                                 for p in (50,95,99)})
        for metric in ["relevancy","faithfulness"]:
            vals = [s[metric] for s in scores if s["id"] in common and s["arm"]==arm and s.get(metric) is not None]
            entry[metric] = dict(n=len(vals),mean=avg(vals))
        out[arm] = entry
    return out


if __name__=="__main__":
    print(json.dumps(summary(read(sys.argv[1]), read(sys.argv[2]) if len(sys.argv)>2 else []),indent=2))
