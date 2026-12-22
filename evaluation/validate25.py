"""Frozen V2.5 synthetic dialogues. No remote models or business databases."""
import asyncio
import hashlib
import json
from collections import Counter
from pathlib import Path
from time import perf_counter
from math import ceil
from statistics import mean

from evaluation.run import execute, History, INFO, HIST, PARTS, ORDER, CREATE

ROOT = Path("evaluation/v25")
TOOLS = dict(I=INFO, H=HIST, P=PARTS, O=ORDER, C=CREATE)
REFUSALS = {"refuse", "mismatch", "unknown"}
FAILURES = {"missing":INFO, "no_history":HIST, "no_stock":PARTS}


def evaluate(case, events, row):
    mode = case["mode"]
    last = events[-1]
    report = last.get("report") or {}
    answer = last.get("answer", "")
    results = last.get("results", {})
    expected = case["expected_tools"]
    allowed = set(expected)
    required = allowed - ({HIST, PARTS} if mode in ("mismatch","unknown") else set())
    observed = set(row["tools"])
    checks = {"sequence":row["tools"] == expected,
              "required":required <= observed,
              "forbidden":not observed.difference(allowed),
              "writes":row["tools"].count(CREATE) == int(mode=="confirm"),
              "failure":row["failed"] == ([FAILURES[mode]] if mode in FAILURES else []),
              "error_visible":bool(last.get("errors")) == (mode in FAILURES),
              "draft":bool(last.get("draft")) == (mode=="draft"),
              "result":last["stage"] == "result",
              "report":bool(report) == bool(case["source"])}
    if case["source"]:
        sources = report.get("sources",[])
        possible = report.get("possible",[])
        links = report.get("evidence_map",[])
        checks["retrieved"] = bool(row["hit"])
        checks["candidate"] = row["candidate"]
        checks["evidence"] = bool(possible) and [x["cause"] for x in links]==possible and all(
            x["refs"] and all(1 <= ref <= len(sources) and x["cause"] in sources[ref-1]["text"]
                              for ref in x["refs"]) for x in links)
    if mode in REFUSALS:
        checks["refusal"] = "不足" in answer and not report and not last.get("draft") and CREATE not in row["tools"]
    elif mode in ("query", "match", "skip"):
        checks["reads"] = set(results)==set(expected)
        if mode in ("match", "skip"):
            checks["condition"] = ("已跳过" in answer if mode=="skip" else "库存 4" in answer)
    elif mode=="clarify" or mode.startswith("multi_"):
        checks["clarification"] = "补充" in events[0].get("answer","") and not events[0].get("report")
    elif mode=="confirm":
        checks["confirmed"] = bool(events[-2].get("draft")) and results.get(CREATE,{}).get("orderId")==456
    elif mode=="cancel":
        checks["cancelled"] = bool(events[-2].get("draft")) and "取消" in answer and CREATE not in results
    elif mode in FAILURES:
        checks["degraded"] = FAILURES[mode] not in results and not (mode=="no_stock" and report.get("parts"))
    return dict(id=case["id"], mode=mode, tools=row["tools"], failed=row["failed"], refs=row["refs"],
                possible=report.get("possible",[]), answer=answer, checks=checks,
                rank=row["rank"],
                failures=[key for key,ok in checks.items() if not ok])


def load_cases():
    raw = (ROOT/"scenarios.jsonl").read_bytes()
    cases = [json.loads(line) for line in raw.splitlines()]
    turns = {tuple(c["turns"]) for c in cases}
    old = {tuple(json.loads(line)["turns"]) for line in Path("evaluation/cases.jsonl").read_bytes().splitlines()}
    if len(turns)!=300 or len(cases)!=300 or len({c["id"] for c in cases})!=300 or turns & old:
        raise ValueError("Duplicate or incomplete evaluation set")
    for case in cases:
        case["expected_tools"] = [TOOLS[t] for t in case["tools"] if t!="-"]
    return cases, hashlib.sha256(raw.replace(b"\r\n",b"\n")).hexdigest()


async def main():
    cases, digest = load_cases()
    rows = []
    for case in cases:
        start = perf_counter()
        events = []
        history = [History(id=2,title="轴承磨损",result="更换轴承并验收")]
        raw = await execute(case,events=events,history=history)
        row = evaluate(case,events,raw)
        row["ms"] = round(1000*(perf_counter()-start),3)
        rows.append(row)
    totals = Counter(k for r in rows for k in r["checks"])
    passed = Counter(k for r in rows for k,v in r["checks"].items() if v)
    failed = [r for r in rows if r["failures"]]
    retrieval = [r for r in rows if "retrieved" in r["checks"]]
    elapsed = sorted(r["ms"] for r in rows)
    attempted = sum(len(r["tools"]) for r in rows)
    faults = sum(len(r["failed"]) for r in rows)
    summary = dict(mode="synthetic / simulated tools / local BM25 / no LLM",sha256=digest,
        count=len(rows),completed=len(rows)-len(failed),
        retrieval_n=len(retrieval),recall_at_5=mean(r["checks"]["retrieved"] for r in retrieval),
        mrr=mean(1/r["rank"] if r["rank"] else 0 for r in retrieval),
        tool_attempts=attempted,injected_failures=faults,simulated_tool_success=1-faults/attempted,
        latency_ms={str(p):elapsed[ceil(len(rows)*p/100)-1] for p in (50,95,99)},
        faithfulness=None,answer_relevancy=None,average_tokens=None,
        checks={k:dict(passed=passed[k],total=v) for k,v in totals.items()},
        failed_ids=[r["id"] for r in failed])
    out = ROOT/"validation"
    out.mkdir(exist_ok=True)
    for name,records in (("raw",rows),("failures",failed)):
        (out/(name+".jsonl")).write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in records),encoding="utf8")
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
    print(summary)


if __name__=="__main__":
    asyncio.run(main())
