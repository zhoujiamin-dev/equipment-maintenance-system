from agent.context import compact,evidence_context


def test_context(monkeypatch):
    monkeypatch.setenv("MEMORY_WINDOW","2")
    history,summary=[], ""
    for i in range(10):
        history,summary = compact(history,summary,str(i),"猜测")
    assert len(history)==2 and "7" in summary
    data = {"summary":summary,"results":{"search_maintenance_history":[{"result":"核实"}]*3+[{"result":None}]}}
    assert evidence_context(data)=={"verified_repairs":["核实"],"untrusted_user_hints":""}
    data["results"]={}
    assert evidence_context(data)["verified_repairs"]==[]
