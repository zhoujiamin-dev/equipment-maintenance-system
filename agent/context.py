"""Keep trusted records and conversational hints in separate fields."""
import os


def compact(history,summary,question,outcome):
    history = history + [{"input":question[:200],"outcome":outcome[:160]}]
    window = max(1,int(os.getenv("MEMORY_WINDOW","6")))
    older = history[:-window]
    for item in older:
        import re
        fields=re.findall(r"电机|轴承|水泵|温度|温升|振动|噪音|异响|磨损|库存|故障|运行|启动|负载|空载|[0-9]+(?:分钟|小时|秒)?",item["input"])
        hint="、".join(dict.fromkeys(fields))[:60]
        if hint:
            summary = (summary + " / " + hint)[-300:]
    return history[-window:],summary


def evidence_context(state):
    results = state["results"]
    verified = []
    for row in results.get("search_maintenance_history",[]):
        text = (row.get("result") or "").strip()[:80]
        if text and text not in verified:
            verified.append(text)
    experience = verified_experience(state)
    return {**({"reviewed_cases":experience} if experience else {}),
            "verified_repairs":verified[:3],
            "untrusted_user_hints":state.get("summary","")[-120:] if state.get("slots",{}).get("followup") else ""}


def verified_experience(state):
    """Only server-approved, current type/model matches. Never promote chat text to a repair."""
    items=[]
    for row in state["results"].get("search_maintenance_history",[]):
        if row.get("verifiedCause") and row.get("verifiedSolution"):
            items.append(dict(order=row["id"],cause=row["verifiedCause"][:120],
                              solution=row["verifiedSolution"][:200]))
    return items[:3]
