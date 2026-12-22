# V2 目标架构

以下为设计契约。实际落地范围以[进度记录](upgrade-progress.md)及对应测试为准。

```mermaid
flowchart TB
 UI[Vue 3 + Element Plus] <-->|REST / SSE| J[Spring Boot 业务入口]
 J --> DB[(MySQL 设备 工单 备件 审批 反馈 失效队列)]
 J -.-> O[Prometheus 指标]
 A -.-> O
 A -.-> E[可选 OTLP HTTP]
 J --> R[(Redis 缓存 幂等 短授权)]
 J <-->|HTTP / SSE| A[FastAPI]
 A --> G[LangGraph StateGraph]
 G --> H[Harness 预算 权限 循环检测]
 H --> C[MCP Client]
 C <-->|Streamable HTTP| M[Spring AI MCP Server]
 M --> J
 H --> L[DeepSeek]
 H --> K[Agentic RAG]
 K --> F[BM25 + BGE → RRF → BGE-Rerank]
 F --> P[(PostgreSQL + pgvector)]
 G -->|checkpoint| P
 G -.-> T[LangSmith 追踪 / RAGAS 离线评测]
 K -.-> T
```

Java 负责权限、事务与工具，Python 仅持有 Agent 所需凭据。请求携带 request_id、trace_id、session_id。用户身份由 Java 验签后绑定，工具参数无身份字段。AI 超时、限流、熔断和降级不得阻断核心接口。V1 同步路径保留兼容及对照，V2 索引和检索只在 Python 演进。

```mermaid
flowchart LR
 I[识别意图与设备] --> S{信息完整}
 S -->|否| Q[追问并保存] --> I
 S -->|是| P[按任务规划]
 P --> T[校验并调用工具]
 T -->|结果改变计划| P
 T -->|诊断| K[检索与证据校验]
 K -->|不足且有预算| W[改写] --> K
 K -->|仍不足| N[拒答或转人工]
 K -->|充分| D[结构化报告]
 T -->|只读完成| E[反馈]
 D --> E
 D -->|申请建单| A[草稿 interrupt]
 A -->|取消| E
 A -->|确认 resume| B[Java 校验并提交] --> E
```

AgentState 持有会话、设备、描述、槽位、计划、工具结果、证据、错误和预算。每步检查执行时间、重复调用与无效循环。仅展示事实、可能原因、依据、待验证步骤、所需备件、风险、来源和建单建议。消息窗口及摘要按用户和设备隔离，历史事实从已完成工单重取。文档按版本、类型、型号过滤，原片段和来源可追溯。

```mermaid
sequenceDiagram
 participant U as Vue
 participant J as Spring
 participant A as Agent
 participant M as Java MCP
 U->>J: JWT + 故障 + session_id
 J->>A: 受信身份与请求
 A->>M: initialize / tools/list / tools/call 只读
 M-->>A: 设备、历史、备件
 A-->>J: 证据、报告、待确认草稿并中断
 J-->>U: SSE 等待确认
 U->>J: 原主体确认或取消
 J->>A: resume
 A->>J: 核对审批操作回执，已有终态直接返回
 alt 用户确认且审批仍待处理
 A->>M: create_repair_order
 M->>M: 鉴权、验摘要、原子消费、订单与设备同事务
 M-->>A: 工单 ID
 else 用户取消
 A-->>J: 结束，无工单写入
 end
 A-->>J: 最终状态
 J-->>U: 详情或取消
```

只读工具为 get_device_info、search_maintenance_history、query_spare_parts、get_repair_order。写工具只接受服务端可校验的确认凭据。读操作可有界重试，写操作结果不明确时先查证。

```mermaid
erDiagram
 SYS_USER ||--o{ SYS_USER_ROLE : belongs
 SYS_ROLE ||--o{ SYS_USER_ROLE : grants
 EQUIPMENT ||--o{ WORK_ORDER : has
 EQUIPMENT ||--o{ AI_ANALYSIS : describes
 WORK_ORDER o|--o{ AI_ANALYSIS : links
 EQUIPMENT ||--o{ SPARE_PART : supports
 SYS_USER ||--o{ ORDER_CONFIRMATION : confirms
 ORDER_CONFIRMATION o|--o| WORK_ORDER : creates
 WORK_ORDER ||--o| REPAIR_FEEDBACK : receives
 SYS_USER ||--o{ REPAIR_FEEDBACK : submits
 SYS_USER o|--o{ REPAIR_FEEDBACK : reviews
 EQUIPMENT ||--o{ CACHE_INVALIDATION : invalidates
```

工单待处理可开始或驳回，处理中可完成且须有结果。终态不可再流转。新报修同步设备故障，多单聚合优先维修中，其次故障，全部结束再恢复正常。数据库唯一键兜底，Redis 快速去重。

## 落地细节与边界

- 默认部署是 web、server、mysql、redis、agent、pg 六个服务。hybrid 配置另起 models，也可对接宿主机 BGE。业务网络不直接连 Agent，Java 作为两张网络的共同节点。Redis 缓存可重建，短授权不可用时停止 Agent 操作，手工业务仍可用，MySQL 订单和 PG 检查点分别持久化。
- AgentGateway 校验 JWT 主体和角色，按请求生成 90 秒授权并在流结束后收回。request_id 与 trace_id 使用同一次请求 UUID，多轮通过 session_id 关联。FastAPI 按阶段输出 JSON 日志，仅含关联 ID、阶段、工具名称、预算和异常类型。短授权存于 Redis，绑定用户、设备、会话、审批和到期时间。Java 生成 W3C traceparent，Agent 可选导出服务端、检索和工具跨度。MCP 采用无状态 Streamable HTTP，Python 通过短时授权调用。草稿准备经内部 HTTP，确认写入经 MCP。取消只更新确认记录和会话状态，不写工单或设备。
- Java 使用 Resilience4j 限流与熔断，连接和读超时分别由 HTTP 客户端设置为 2.5 和 65 秒。Python 默认单进程最多 8 个活跃请求，PG 连接池通过连接级建议锁跨进程互斥同一会话，SQLite 仅限单进程，总超时 55 秒。Harness 默认最多 24 步、8 次工具、2 次模型、6000 个模型 Token、相同调用最多 2 次。确认和提问各自计量。
- StateGraph 真实节点为 identify、observe、assess、diagnose、draft、approve、commit、finish。identify 生成计划，observe 读取，assess 检查依赖与工具结果后调整后续任务，有限改写在 retrieval.report 内完成。DeepSeek 可排列预选只读步骤或返回原文候选序号，不能构造工具参数。证据判断基于设备类别、信号词和候选资料，误匹配仍需人工复核。
- 设备事实按调用重新读取，最近五张完成单作为可核查记录，最多向模型提供三条去重结果。窗口默认六轮，摘要只保留裁剪过的用户描述。旧会话恢复显示当时的快照。检查点以用户、设备、会话为键，不做租户隔离。repair_feedback 保存已完成工单的反馈。另一管理员核验且设备类型、型号仍匹配才可作为经验。撤销影响新诊断，既有快照保留。
- PG 的 maintenance_v2 保存文档元数据和 512 维向量。PG 内先限定设备类型、型号与版本，持久化 BM25 词频与语料统计，向量余弦 HNSW 与词法检索并发，各取最多 50 项，RRF 取 20，重排后保留最多 3 项。混检故障回退按文件变更缓存的本地 BM25。近似索引遇高选择性过滤可能少召回。文档版本可由 search 参数限制，交互入口使用现行索引。原 V1 knowledge_chunk 独立。模型异常可回退摘录，若检查点数据库不可用则网关提示手工报修。
- 图中虚线表示评测能力。RAGAS 读取已归档的合成回答。LangSmith 目前只在 evaluation.compare 可选接入，未验证远端追踪。运行参数和证据见[运维](operations.md)及[实验](evaluation.md)。

- 工单写入使用 MySQL 唯一键与事务。草稿 UUID 标识审批操作，恢复时先查 Java 回执，确认结果丢失不自动重发写操作。设备资料 DTO 不接受状态修改。缓存使用按设备租约，提交后失效，MySQL 队列重投，允许短时旧值。
