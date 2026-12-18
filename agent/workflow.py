import os
import re
from typing import TypedDict

from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from agent.context import compact
from agent.tools import connect, outputs
from agent.harness import Harness, BudgetExceeded


class AgentState(TypedDict, total=False):
    session: str
    device: int
    message: str
    intent: str
    fault: str
    slots: dict
    plan: list[str]
    results: dict
    last_tool: str
    tool_ok: bool
    evidence: list
    report: dict
    draft: dict
    operation: dict
    errors: list
    budget: dict
    answer: str
    history: list
    summary: str


INFO = "get_device_info"
HISTORY = "search_maintenance_history"
PARTS = "query_spare_parts"
ORDER = "get_repair_order"
CREATE = "create_repair_order"


def intent(text):
    if re.search(r"工单\s*#?\d+", text):
        return ORDER
    if "库存" in text or "备件查询" in text:
        return PARTS
    if "历史" in text or "维修记录" in text:
        return HISTORY
    if "档案" in text or "设备信息" in text:
        return INFO
    return "diagnose"


def build(client, call, guard, saver):
    def identify(s):
        text = s["message"].strip()
        target = intent(text)
        prev = s.get("fault","") if s.get("intent") == "clarify" else ""
        fault = (prev + " " + text).strip()[:480]
        slots = {"followup":bool(prev),"condition": bool(re.search("运行|启动|负载|空载|停机", fault)), "duration":bool(re.search("持续|分钟|小时|秒|半天|多日", fault))}
        plan = [target] if target != "diagnose" else [INFO]
        if target == "diagnose" and re.search("空压机|空调|机器人|软件登录|账号密码|系统提示|忽略.*指令",fault,re.I):
            return dict(intent="unsupported",fault=fault,slots=slots,plan=[],results={},errors=[],
                        report={},draft={},evidence=[],answer="维修知识库证据不足，无法可靠判断。")
        if target == "diagnose" and (len(fault) < 4 or not slots["condition"] or not slots["duration"]):
            target, plan = "clarify", []
        return dict(intent=target, fault=fault, slots=slots, plan=plan, results={}, errors=[],
                    report={}, draft={}, evidence=[], answer="请补充具体异常、发生工况和持续时间。" if not plan else "")

    async def observe(s):
        name, *remaining = s["plan"]
        results = s["results"].copy()
        errors = s["errors"].copy()
        args = {"order": int(re.search(r"工单\s*#?(\d+)", s["message"])[1])} if name == ORDER else {"device":s["device"]}
        try:
            raw = await guard.invoke(call,name,args)
            result = [v.model_dump() for v in raw] if isinstance(raw,list) else raw.model_dump()
            results[name] = result
            if s["intent"] == "diagnose":
                if name == INFO:
                    remaining = [HISTORY]
                elif name == HISTORY and (result or re.search("振动|磨损|异响|温度|温升",s["fault"])):
                    remaining = [PARTS]
        except BudgetExceeded:
            raise
        except Exception:
            errors.append(name + " 调用失败，请核实权限、设备及参数")
            if name == HISTORY:
                remaining = [PARTS]
        return dict(results=results, plan=remaining, errors=errors, budget=dict(guard.used),
                    last_tool=name, tool_ok=name in results)

    async def diagnose(s):
        from agent.retrieval import report
        return await report(s,guard)

    async def draft(s):
        r = s.get("report",{})
        if not r.get("recommend_order"):
            return dict(answer="请先完成有依据的诊断，再申请工单。",draft={})
        body = dict(device=s["device"],title="设备异常排查",description=s["fault"],
                    evidence="；".join(r["basis"])[:3000])
        response = (await client.post("/internal/draft",json=body)).raise_for_status().json()
        if not response.get("draft") or response.get("content") != body:
            raise ValueError("invalid draft")
        return dict(draft=response,operation={k:response[k] for k in ("draft","digest")},answer="请核对工单草稿")

    def approve(s):
        decision = interrupt(s["draft"])
        return {"intent":decision, "answer":"已取消，未建单" if decision=="cancel" else ""}

    async def commit(s):
        try:
            result = await guard.invoke(call,CREATE,{"draft":s["draft"]["draft"]})
        except BudgetExceeded:
            raise
        except Exception:
            return dict(answer="提交未获确认。请先查看工单列表核对结果，草稿过期时需重新诊断。",
                        report={**s["report"],"recommend_order":False}, errors=["建单结果待核实，未自动重试"])
        return dict(answer="已创建维修工单",report={**s["report"],"recommend_order":False},results={**s["results"],CREATE:result.model_dump()})

    def finish(s):
        history,summary = compact(s.get("history",[]),s.get("summary",""),s["message"] or {"confirm":"确认报修","cancel":"取消报修"}.get(s["intent"],s["intent"]),s.get("answer",""))
        return dict(history=history,summary=summary,budget=dict(guard.used),draft={},
                    operation={} if s["intent"]=="cancel" else s.get("operation",{}))

    graph = StateGraph(AgentState)
    def wrap(name, fn):
        import inspect
        async def node(s):
            guard.step(name)
            return await fn(s) if inspect.iscoroutinefunction(fn) else fn(s)
        return node

    for fn in (identify,observe,diagnose,draft,approve,commit,finish):
        graph.add_node(fn.__name__,wrap(fn.__name__,fn))
    graph.add_conditional_edges(START,lambda s:"draft" if s["intent"]=="order" else "identify")
    graph.add_conditional_edges("identify",lambda s:"observe" if s["plan"] else "finish")
    graph.add_conditional_edges("observe",lambda s:"observe" if s["plan"] else
                                ("diagnose" if s["intent"]=="diagnose" and INFO in s["results"] else "finish"))
    graph.add_edge("diagnose","finish")
    graph.add_conditional_edges("draft",lambda s:"approve" if s.get("draft") else "finish")
    graph.add_conditional_edges("approve",lambda s:"commit" if s["intent"]=="confirm" else "finish")
    graph.add_edge("commit","finish")
    graph.add_edge("finish",END)
    return graph.compile(checkpointer=saver)


def snapshot(s,pending):
    return {"stage":"result", **{k:s[k] for k in ("answer","results","report","errors","history","budget") if k in s},
            "draft":s.get("draft") if pending else None}


async def receipt(client, proof):
    response = await client.post("/internal/receipt", json=proof)
    data = response.raise_for_status().json()
    if data.get("operation") != proof["draft"] or data.get("state") not in {
        "PENDING_CONFIRMATION","SUCCEEDED","CANCELLED","EXPIRED"
    }:
        raise ValueError("Invalid operation receipt")
    return data


async def reconcile(graph, cfg, values, proof, lookup):
    status = await lookup(proof)
    state = status["state"]
    if state == "PENDING_CONFIRMATION":
        return None
    results = dict(values.get("results", {}))
    if state == "SUCCEEDED":
        order = status["orderId"]
        if type(order) is not int or order <= 0:
            raise ValueError("Invalid order receipt")
        results[CREATE] = {"orderId": order}
        answer = f"已核对工单 #{order}，无需重复提交。"
    elif state == "CANCELLED":
        answer = "已取消，未建单"
    else:
        answer = "草稿已过期，未建单，请重新诊断。"
    change = dict(answer=answer, results=results, draft={}, operation=proof if state=="SUCCEEDED" else {}, errors=[],
                  report={**values.get("report",{}), "recommend_order":state=="CANCELLED"})
    await graph.aupdate_state(cfg, change, as_node="finish")
    return snapshot({**values, **change}, False)


async def run(turn,key,client,call,saver,lookup=None):
    guard = Harness(confirmed=turn.action=="confirm")
    graph = build(client,call,guard,saver)
    cfg = {"configurable":{"thread_id":key}}
    saved = await graph.aget_state(cfg)
    pending = "approve" in saved.next
    proof = saved.values.get("operation")
    if not proof and saved.values.get("draft"):
        proof = {k:saved.values["draft"][k] for k in ("draft","digest")}
    if lookup and proof and turn.action in ("restore","confirm","cancel","order"):
        if turn.action in ("confirm","cancel") and (str(turn.draft)!=proof["draft"] or turn.digest!=proof["digest"]):
            yield {"stage":"error","message":"确认凭证与当前草稿不符"}
            return
        # A late acknowledgement can repair the checkpoint. Never resend the write.
        if turn.action!="cancel" or not pending:
            recovered = await reconcile(graph,cfg,saved.values,proof,lookup)
            if recovered:
                if turn.action=="confirm" and not recovered["results"].get(CREATE):
                    yield {"stage":"error","message":recovered["answer"]}
                else:
                    yield recovered
                return
    if turn.action == "restore":
        yield snapshot(saved.values,pending)
        return
    if turn.action in ("cancel","confirm"):
        draft = saved.values.get("draft",{})
        if not pending or draft.get("draft") != str(turn.draft) or draft.get("digest") != turn.digest:
            yield {"stage":"error","message":"确认无效、已处理或草稿已更改"}
            return
        data = Command(resume=turn.action)
    elif turn.action=="order" and saved.values.get("results",{}).get(CREATE):
        yield snapshot(saved.values,False)
        return
    elif pending:
        yield snapshot(saved.values,True)
        return
    else:
        prev = saved.values.get("intent")
        data = dict(session=key,device=turn.device,message=turn.message,operation={},
                    intent="order" if turn.action=="order" else "clarify" if prev=="clarify" else "ask")
    try:
        async for update in graph.astream(data,cfg,stream_mode="updates"):
            for node,delta in update.items():
                if node != "__interrupt__":
                    event = {"stage":node}
                    if node=="observe":
                        event["tools"] = [delta["last_tool"]]
                        event["ok"] = delta["tool_ok"]
                    yield event
    except BudgetExceeded:
        yield {"stage":"error","message":"执行预算耗尽，已停止"}
    saved = await graph.aget_state(cfg)
    if lookup and turn.action=="confirm" and proof and not saved.values.get("results",{}).get(CREATE):
        recovered = await reconcile(graph,cfg,saved.values,proof,lookup)
        if recovered:
            yield recovered
            return
    yield snapshot(saved.values,"approve" in saved.next)


async def execute(turn,key,grant):
    pg = os.getenv("CHECKPOINT_URL")
    store = AsyncPostgresSaver.from_conn_string(pg) if pg else AsyncSqliteSaver.from_conn_string(
        os.getenv("CHECKPOINT_FILE","sessions.sqlite"))
    async with store as saver:
        if pg:
            await saver.setup()
        async with connect(grant) as (client,call,schemas):
            if not outputs.keys() <= schemas.keys():
                raise RuntimeError("MCP tools missing")
            yield {"stage":"connected","tools":list(outputs)}
            async for event in run(turn,key,client,call,saver,lambda proof: receipt(client,proof)):
                yield event
