# V2 接口速查

浏览器只连接 Java，演示地址为 http://localhost:8080 。除登录和健康检查外，发送 Authorization 头，值为 Bearer 加空格和登录返回的 token。常规响应含 code、message、data，须同时检查 HTTP 状态和业务码。业务成功码为 200。HTTP 401 应重新登录，403 表示权限不足。业务码 409 表示版本或幂等冲突，先重读记录。

## 登录和业务

```powershell
$base = 'http://localhost:8080'
$body = @{username='worker';password='worker123456'} | ConvertTo-Json
$login = Invoke-RestMethod "$base/auth/login" -Method Post -ContentType application/json -Body $body
$h = @{Authorization="Bearer $($login.data.token)"}
$motor = (Invoke-RestMethod "$base/equipment/list" -Headers $h).data | Where-Object equipmentNo -eq 'EM-V2-M'
Invoke-RestMethod "$base/parts/$($motor.id)" -Headers $h
```

|方法及路径|输入和结果|
|---|---|
|GET /health|匿名检查 MySQL 工单及确认表，返回 up 或 HTTP 503。无需 AI|
|POST /auth/login|JSON username、password。返回 data.user、role、token|
|GET /equipment/list、/equipment/{id}、/equipment/page|列表、详情、分页。分页参数 current、size、name、status|
|POST /equipment/add、PUT /equipment/update、DELETE /equipment/{id}|设备实体，更新时带 id。删除仅 ADMIN|
|GET /work-order/list、/work-order/{id}、/work-order/history/{equipmentId}|全部、单条、指定设备已完成维修记录|
|GET /work-order/page|current、size、equipmentId、status、title。返回 data.records 和 total|
|POST /work-order/add|JSON equipmentId、title，可选 description、assignee。请求头 Idempotency-Key 使用每次业务操作唯一的 UUID。同一用户同键同内容返回同一 data 工单 ID|
|PUT /work-order/update|JSON id、version、equipmentId、title、description、assignee。仅待处理单可改内容|
|PUT /work-order/{id}/status|查询参数 status 为处理中或已驳回，带 version。禁止跳级|
|PUT /work-order/{id}/complete|查询参数 result 必填非空，带 version。由处理中转已完成|
|DELETE /work-order/{id}|管理员删除并重算设备状态|
|GET /parts/{id}、POST /parts/save|按设备查库存。仅 ADMIN 可发送 JSON device、name、stock，按设备和名称设置非负库存绝对值|

无显式幂等键的旧客户端仅有 30 秒时间桶保护。兼容接口允许状态流转省略版本，V2 前端传回读取的版本。VIEWER 仅能读取业务数据、提问和恢复自己的会话。JWT 内不接受前端传来的身份覆盖。

## POST /agent/stream

JSON 请求，返回 text/event-stream。示例中的设备 ID 仅适用于默认种子库，实际使用设备列表返回值。

```json
{"session_id":"61e8a71b-4edc-48a7-a64e-b387120fae70","device":4,"action":"ask","message":"设备异常振动并伴随温度升高"}
```

会话由服务端用户、设备和 session_id 共同定位。每次请求 message 必传，非提问动作可传空字符串。ask 最多 480 字，追问沿用原会话。order 请求草稿，restore 取检查点。confirm、cancel 必须附上最新 result.draft 中的 draft UUID 和 digest，禁止更改字段或自动确认。草稿十分钟内有效。仅修改草稿内容的需求应重新诊断、生成和确认。

每个事件由 data 加英文冒号及空格、单行 JSON、两个换行符组成。connected 表示完成工具发现。identify、observe、diagnose、draft、approve、commit、finish 是阶段通知。observe.tools 与 observe.ok 分别标明本次工具及调用结果。以 result 中的 answer、history、errors、results、report、draft、budget 为准。仅 results.create_repair_order.orderId 能证明客户端收到建单成功回执。遇到 error、连接中断、过期或不确定结果，先 restore 并查询列表。HTTP 200 可能包含降级事件。

## 服务内部

FastAPI GET /health 检查进程，POST /stream 只接收 Java 传递的服务密钥、短时授权、主体和请求 ID。Java 的 /internal/draft 和 /mcp 只允许本次授权。用户 JWT 不能直接调用。MCP 客户端先 initialize，未命中缓存时调用 list_tools，再按发现的 Schema 校验。进程内按服务地址缓存，默认 60 秒，工具返回错误时清除。

|工具|参数|响应要点|
|---|---|---|
|get_device_info|device 正整数|设备名、型号、类型、状态|
|search_maintenance_history|device|最近五张完成单的标题和结果|
|query_spare_parts|device|备件名称和数量|
|get_repair_order|order 正整数|限当前设备的工单号、标题和状态|
|create_repair_order|draft UUID|服务端确认后返回 orderId|

V1 兼容入口 POST /ai/analyze 和 /rag/analyze 使用 equipmentId 查询参数和 text/plain 描述，成功返回 analysisResult、analysisId，RAG 另返回 sources。POST /ai/{analysisId}/create-work-order 按分析记录幂等。仅管理员可 POST /knowledge-vector/rebuild，该接口重建整个 V1 向量表，禁止对现有业务库随意执行。

## V2.5 维修反馈

- GET /work-order/{id}/feedback 读取状态，无记录返回空对象。维修员或管理员 POST 同一路径，提交 cause（1–240 字符）和 solution（1–500 字符）。仅限已完成、有处理结果的工单，每单一次。
- 管理员 PUT /work-order/{id}/feedback/review，decision 取 VERIFIED、REJECTED 或 REVOKED。待审核可通过或驳回，已通过可撤销，禁止自审。状态冲突业务码 409。历史工具仅在核验有效且设备匹配时返回 verifiedCause、verifiedSolution。
- SSE identify 带 plan 与 planner，observe 带 tools 和 ok，assess 检查后续条件。result.report 可含 experience 和 evidence_map。回执核对走 Java 的 /internal/receipt，仅限短授权。
- POST /agent/receipt 供已登录的维修员或管理员核对自己的操作。提交 session_id、device、draft、digest，返回操作号 operation 和 state，成功时含 orderId。禁止根据客户端提交的用户标识查账。
