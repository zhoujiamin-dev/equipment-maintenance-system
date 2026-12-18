# V2 目标架构

以下为设计契约。实际落地范围以[进度记录](upgrade-progress.md)及对应测试为准。

```mermaid
flowchart TB
 UI[Vue 3 + Element Plus] <-->|REST / SSE| J[Spring Boot 业务入口]
 J --> DB[(MySQL 设备 工单 备件)]
 J --> R[(Redis 缓存 幂等)]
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
 alt 已确认
 A->>M: create_repair_order
 M->>M: 鉴权、验摘要、原子消费、订单与设备同事务
 M-->>A: 工单 ID
 else 取消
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
```

工单待处理可开始或驳回，处理中可完成且须有结果。终态不可再流转。新报修同步设备故障，多单聚合优先维修中，其次故障，全部结束再恢复正常。数据库唯一键兜底，Redis 快速去重。
