# 简历技术描述核验

依据 2026-12-18 本机隔离测试。Java 文件相对 backend/equipment-server/src/main/java/com/equipment。下表仅对本行所述范围负责，详细命令、限制和原始样本见[进度](upgrade-progress.md)、[评测](evaluation.md)。[x] 表示已通过对应验证，[!] 表示已实现但存在阻塞或证据不完整。

|状态与可核验描述|实现位置|实际验证与结果|暂不能承诺|
|---|---|---|---|
|[x] 工单状态机、事务与设备联动|service/OrderState.check、WorkOrderService.transition、sync|JUnit transitionMatrix、noEmptyCompletion，scripts/order_regression.py，隔离库强制回滚无残单|所有分布式故障下强一致|
|[x] 显式请求键幂等，版本控制并发流转|WorkOrderService.create、save、001_orders.sql|Redis 在线 10 轮与中断 1 轮，每轮 24 个同键请求同 ID，额外订单 0，另一个故障独立建单|全网重复率保证，跨时间桶无键重试|
|[x] Redis 缓存、互斥、布隆、随机 TTL|service/DeviceCache.get、changed|scripts/cache_bench.py 单设备预热后 100/100 命中，P95 16.549 ms，另测断连和恢复|全站命中率、跨 JVM 一致性|
|[x] 历史查询索引优化|001_orders.sql、WorkOrderService.getHistoryByEquipmentId|scripts/bench.py 同条件 100 次，P95 32.304→22.608 ms，SELECT 均为 400|320→85 ms、查询量下降 62%|
|[x] Spring Security、JWT、RBAC 与 MCP|config/AgentSecurity、McpTools.spec、agent/tools.connect|五个工具真实调用，approval_regression.py 验证跨主体、普通 JWT 直连被拒，role_browser_test.py 核对读写入口|多租户资产级隔离|
|[x] 流式网关与服务故障降级|controller/AgentGateway.stream、agent/main.stream|tests/test_service.py 验证并发和超时，实际停 Agent，手工建单、开始和完成正常，重启后可恢复草稿|占用上限下 SLA、所有熔断边界|
|[x] StateGraph 多轮诊断、工具调度和人工确认|agent/workflow.build、run，BusinessTools.confirm|tests/test_agent.py、浏览器及 PG 重启恢复，真实 MySQL 核验已确认和取消两种记录|任意自然语言自主规划、所有故障下恰好一次执行|
|[x] Harness 计数与调用控制|agent/harness.Harness.step、charge、invoke|test_budget、test_control、test_budget_retains_valid_read 验证边界、循环、超时、读重试和写不重试，实际模型返回 usage|财务级计费、所有异常场景下完整 Token 统计|
|[x] LangChain 分块、向量增量更新、BM25、RRF、BGE 精排|agent/retrieval.index、search、report，models/server.py|scripts/hybrid_regression.py 真实 512 维、删除更新、版本和型号过滤；tests/test_retrieval.py 混检不可用回退|大库实测 Recall@5 76→92%|
|[x] 窗口摘要、已完成维修事实与会话隔离|agent/context.py、BusinessTools.invoke、agent/main.py|tests/test_context.py、memory_regression.py 与 approval_regression.py，同会话读取新型号，切换设备或用户无法恢复原草稿|自动学习已验证维修方案、独立反馈闭环|
|[x] Vue 多轮对话、引用、备件、确认和详情|views/DiagnosisView.vue、PartsView.vue、WorkOrderView.vue|Chrome browser_test.py、manual_browser_test.py、role_browser_test.py，实测工单 #5 与库存写入|所有浏览器和移动端兼容|
|[x] Docker Compose 和增量迁移|compose.yaml、scripts/start.ps1、sql/001–003|Windows 离线 Maven 打包，六服务健康，migration_regression.py 核对 V1 六表原值|生产库升级、自动回滚、全模型镜像冷启动|
|[x] 300 行合成回归与四组模型实验|evaluation/run.py、compare.py、judge.py、summarize.py|15×20 合成矩阵，严格 255/300。15 题×4 组真实调用，RAGAS 抽三题，完整图平均 161.27 Token|300 条独立真实样本、完成率 73→91%、工具 89→98%、无依据率 16→4%、Token 下降 38%|
|[!] LangSmith 追踪接入|evaluation/compare.py --trace|已有可选入口，缺少授权密钥，未验收远端记录|线上可观测性已部署|

## 可以直接使用的表述

在设备运维系统中，以 Spring Boot 承担业务权限和事务，FastAPI 与 LangGraph 编排故障诊断。通过 MCP 查询设备、历史和库存，结合 BM25、BGE、RRF 与精排提供可追溯依据。人工确认后按草稿编号幂等建单，并用隔离数据库、浏览器回归和四组单轮诊断实验核查结果。
