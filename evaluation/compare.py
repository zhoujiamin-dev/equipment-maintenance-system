"""Optional connected experiment. Use an isolated demonstration deployment."""
import argparse
import asyncio
import json
import os
import time
from pathlib import Path
from uuid import uuid4

import httpx
from agent.retrieval import report
from agent.harness import Harness


async def trial(client,case,arm):
    text=case["turns"][0]
    device=int(os.environ["DEVICE_"+case["kind"]])
    started=time.monotonic()
    if arm in ("direct","v1"):
        path="/ai/analyze" if arm=="direct" else "/rag/analyze"
        reply=(await client.post(path,params={"equipmentId":device},content=text.encode(),
                                 headers={"Content-Type":"text/plain;charset=UTF-8"})).raise_for_status().json()
        answer=reply["analysisResult"]
        contexts=reply.get("sources",[])
        usage=None
    else:
        if arm=="hybrid":
            guard=Harness()
            state={"fault":text,"results":{"get_device_info":{"equipmentType":case["kind"],"equipmentName":""}}}
            reply=await report(state,guard)
            usage=guard.used.get("tokens")
        else:
            response=await client.post("/agent/stream",json=dict(device=device,session_id=str(uuid4()),action="ask",message=text))
            reply=[json.loads(line[6:]) for line in response.raise_for_status().text.splitlines() if line.startswith("data: ")][-1]
            usage=reply.get("budget",{}).get("tokens")
        data=reply["report"]
        if data and ("BGE" not in data["mode"] or "DeepSeek" not in data["mode"]):
            raise RuntimeError("Degraded run excluded from connected comparison")
        answer=" ".join(data.get("possible",[])+data.get("steps",[])) or reply["answer"]
        contexts=[d["text"] for d in data.get("sources",[])]
    return dict(arm=arm,id=case["id"],question=text,answer=answer,contexts=contexts,tokens=usage,
                latency_ms=round((time.monotonic()-started)*1000,2))


async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--judge",action="store_true")
    parser.add_argument("--trace",action="store_true")
    parser.add_argument("--ids", nargs="+", help="Subset of single-turn case IDs")
    parser.add_argument("--output",type=Path,default=Path("evaluation/connected.local.jsonl"))
    args=parser.parse_args()
    if os.environ.get("LAB_DISPOSABLE")!="yes":
        raise RuntimeError("Use an isolated deployment: V1 writes analysis records")
    runner=trial
    if args.trace:
        from langsmith import traceable
        # Never send the HTTP client or its authentication headers to tracing.
        runner=traceable(name="maintenance-eval",process_inputs=lambda d:{"case_id":d["case"]["id"],"arm":d["arm"]})(trial)
    if args.judge:
        from openai import AsyncOpenAI
        from ragas.llms.base import llm_factory
        from ragas.embeddings.base import embedding_factory
        from ragas.metrics.collections import Faithfulness,AnswerRelevancy
        judge=AsyncOpenAI()
        llm=llm_factory(os.environ["JUDGE_MODEL"],client=judge)
        faith=Faithfulness(llm=llm)
        relevance=AnswerRelevancy(llm=llm,embeddings=embedding_factory("openai",model="text-embedding-3-small",client=judge))
    async with httpx.AsyncClient(base_url=os.environ["LAB_URL"],timeout=80,trust_env=False,
                                 headers={"Authorization":"Bearer "+os.environ["LAB_TOKEN"]}) as client:
        with args.output.open("x",encoding="utf8") as out:
            for line in Path("evaluation/cases.jsonl").read_text(encoding="utf8").splitlines():
                case=json.loads(line)
                if case["mode"]!="single" or (args.ids and case["id"] not in args.ids):
                    continue
                for arm in ("direct","v1","hybrid","agent"):
                    try:
                        row=await runner(client,case,arm)
                        if args.judge:
                            params=dict(user_input=row["question"],response=row["answer"])
                            row["relevancy"]=(await relevance.ascore(**params)).value
                            if row["contexts"]:
                                row["faithfulness"]=(await faith.ascore(**params,retrieved_contexts=row["contexts"])).value
                    except Exception as exc:
                        row=dict(arm=arm,id=case["id"],error=type(exc).__name__)
                    print(json.dumps(row,ensure_ascii=False),file=out,flush=True)


if __name__=="__main__":
    import sys
    if sys.platform=="win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
