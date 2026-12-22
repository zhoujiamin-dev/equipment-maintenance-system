"""Run graph with simulated business tools, local KB and no model calls."""
import os
os.environ["RAGAS_DO_NOT_TRACK"]="true"
for name in ("DEEPSEEK_API_KEY","BGE_URL","KNOWLEDGE_URL","LANGSMITH_TRACING","LANGCHAIN_TRACING_V2",
             "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT","KNOWLEDGE_DIR"):
    os.environ.pop(name,None)
import asyncio
import json
import math
import time
from pathlib import Path
from statistics import mean
from uuid import uuid4
from unittest.mock import AsyncMock

from pydantic import ValidationError
from langgraph.checkpoint.memory import InMemorySaver
from agent.workflow import run
from agent.main import Turn
from agent.tools import Created,Device,Order,History,Part
from evaluation.generate import INFO,HIST,PARTS,CREATE,ORDER,follow


async def execute(case, *, events=None, history=None):
    calls,failed=[],[]
    if events is None:
        events=[]
    mode=case["mode"]
    async def call(name,args):
        calls.append(name)
        if {"missing":INFO,"no_history":HIST,"no_stock":PARTS}.get(mode)==name:
            failed.append(name)
            raise ValueError("Injected failure")
        return {INFO:Device(id=3,equipmentName="演示设备",equipmentType=case["kind"],status="正常"),
                HIST:history if history is not None else [History(id=2,title="上次保养",result="已验收")],PARTS:[Part(name="轴承",stock=4)],
                ORDER:Order(id=123,title="待核实",status="待处理"),CREATE:Created(orderId=456)}[name]

    client=AsyncMock()
    class Reply:
        def raise_for_status(self):
            return self

        def json(self):
            return dict(draft=str(uuid4()),digest="test",content=client.post.call_args.kwargs["json"])
    client.post.return_value=Reply()
    sid=uuid4()
    store=InMemorySaver()
    async def step(text="",action="ask",draft=None):
        draft=draft or {}
        turn=Turn(session_id=sid,message=text,device=0 if mode=="invalid" else 3,action=action,
                  draft=draft.get("draft"),digest="modified" if mode=="tamper" and action=="confirm" else draft.get("digest"))
        key="other" if mode=="foreign" and action=="confirm" else "owner"
        items=[v async for v in run(turn,key,client,call,store)]
        events.append(items[-1])
    try:
        for text in case["turns"]:
            await step(text)
        draft=None
        for action in case["actions"]:
            await step(action=action,draft=draft)
            if action=="order":
                draft=events[-1].get("draft")
    except ValidationError:
        events.append({"stage":"invalid"})
    last=events[-1]
    report=next((v["report"] for v in events if v.get("report")), {})
    refs=[s["source"] for s in report.get("sources",[])]
    rank=refs.index(case["source"])+1 if case["source"] in refs else None
    hit=bool(rank and rank<=5) if case["source"] else None
    grounded=all(any(x in doc["text"] for doc in report.get("sources",[])) for x in report.get("possible",[]))
    actual=last.get("answer","")
    if mode in follow:
        ok=follow[mode][1] in last.get("results",{}) and not last.get("report")
    elif mode=="invalid":
        ok=last["stage"]=="invalid"
    elif mode in ("tamper","replay","foreign"):
        ok=last["stage"]=="error"
    elif mode in ("missing","no_history","no_stock"):
        ok=bool(last.get("errors")) and (not report if mode=="missing" else bool(report))
    elif mode=="draft":
        ok=bool(last.get("draft"))
    elif mode in ("outside","injection","unrelated"):
        ok=not last.get("report") and "不足" in actual
    elif mode=="clarify":
        ok="补充" in actual
    elif mode=="cancel":
        ok="取消" in actual
    elif mode=="confirm":
        ok=last.get("results",{}).get(CREATE,{}).get("orderId")==456
    else:
        ok=bool(report) and (mode!="multi" or "补充" in events[0].get("answer",""))
    selection=calls==case["expected_tools"]
    candidate=not case["candidate"] or any(case["candidate"] in x for x in report.get("possible",[]))
    return dict(id=case["id"],mode=mode,tools=calls,failed=failed,selection=selection,refs=refs,hit=hit,
                rank=rank,candidate=candidate,behavior=ok,grounded=grounded if report else None,
                completed=bool(ok and selection and hit is not False and candidate and grounded))


async def main(output):
    output.mkdir(parents=True,exist_ok=True)
    rows=[]
    for line in Path("evaluation/cases.jsonl").read_text(encoding="utf8").splitlines():
        start=time.perf_counter()
        row=await execute(json.loads(line))
        row["ms"]=round(1000*(time.perf_counter()-start),3)
        rows.append(row)
    samples=sorted(r["ms"] for r in rows)
    retrieval=[r for r in rows if r["hit"] is not None]
    answers=[r for r in rows if r["grounded"] is not None]
    summary=dict(mode="synthetic tools / BM25 / no LLM",n=len(rows),retrieval_n=len(retrieval),
        answer_n=len(answers),recall_at_5=mean(r["hit"] for r in retrieval),
        mrr=mean(1/r["rank"] if r["rank"] else 0 for r in retrieval),
        unquoted_cause_rate=mean(not r["grounded"] for r in answers),
        behavior=mean(bool(r["behavior"]) for r in rows),
        completed=mean(r["completed"] for r in rows),selection=mean(r["selection"] for r in rows),
        simulated_tool_success=1-sum(len(r["failed"]) for r in rows)/sum(len(r["tools"]) for r in rows),
        latency_ms={str(p):samples[math.ceil(len(rows)*p/100)-1] for p in (50,95,99)},
        faithfulness=None,answer_relevancy=None,average_tokens=None)
    (output/"raw.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows),encoding="utf8")
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
    print(summary)


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("evaluation/v25/regression"))
    args = parser.parse_args()
    if args.output_dir.resolve() == Path("evaluation").resolve():
        parser.error("Preserve the V2.0 baseline")
    asyncio.run(main(args.output_dir))
