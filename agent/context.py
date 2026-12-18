"""Keep trusted records and conversational hints in separate fields."""
import os


def compact(history,summary,question,outcome):
    history = history + [{"input":question[:200],"outcome":outcome[:160]}]
    window = max(1,int(os.getenv("MEMORY_WINDOW","6")))
    older = history[:-window]
    for item in older:
        summary = (summary + " / " + item["input"][:60])[-300:]
    return history[-window:],summary


def evidence_context(state):
    results = state["results"]
    verified = []
    for row in results.get("search_maintenance_history",[]):
        text = (row.get("result") or "").strip()[:80]
        if text and text not in verified:
            verified.append(text)
    return {"verified_repairs":verified[:3],
            "untrusted_user_hints":state.get("summary","")[-120:] if state.get("slots",{}).get("followup") else ""}
