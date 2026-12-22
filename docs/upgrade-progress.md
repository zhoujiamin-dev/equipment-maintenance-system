# V2 开发进度

先读 [AGENTS.md](../AGENTS.md)，用 git status、git log、源码和复跑结果校正下表。V2.5 从 v2.0.0（c924afe）开发，发布基线和接续入口见文末。以下为 2026-12-18 的 codex/agent-v2 记录，基点 5a44c7e，开始时干净。原仓库无 AGENTS.md 和 docs。发布状态见文末，并以 GitHub 远程引用为准。

- [x] P0 已审查、构建并实测维修历史基线，缓存和 AI 对照另列 P9。
- [x] P1 工单与缓存
- [x] P2 服务边界
- [x] P3 MCP 与备件
- [x] P4 诊断图
- [x] P5 预算和确认
- [x] P6 混合检索
- [x] P7 记忆
- [x] P8 前端
- [!] P9 评测
- [!] P10 默认部署已通过，可选模型镜像待复验

## 2026-12-18 · P0

- [x] 对照 git ls-files 的 77 个文件，详见 architecture-v1.md 和 feature-gap-analysis.md。AGENTS.md、计划、架构、清单建立接续规则。
- [x] backend/equipment-server 下 Java 17、IDEA 内置 Maven 执行 mvn -o test，38 个源文件编译成功，原仓库 0 个测试。frontend/equipment-maintenance-web 下 Node 24.20.0，npm ci 和 npm run build 通过，有大包警告。
- [!] Docker CLI 可执行，docker ps 无法连接 Docker Desktop Linux 管道。禁止使用现有业务库试跑。下一步在独立实例测 V1，保留原始记录并执行 P1。

交接格式为日期、分支和基点、任务 ID 及状态、文件、环境与命令、断言结果、未跑项、阻塞解除条件和下一步。用 git log --oneline -- docs/upgrade-progress.md 找对应提交。

- [x] P0.2 独立 MySQL 8.0.46 本机环回实例，空库导入 V1 样例，追加 10000 条已完成工单（设备 3–102 轮转）。scripts/bench.py 对设备 3 的 /work-order/history/3 执行 4 并发、20 预热、100 次真实鉴权请求。docs/bench-v1.json 保留样本和 EXPLAIN。全表扫描，P95 32.304 ms，400 次 SELECT，153.04 请求/秒。该路由不走缓存，不能推算全站。


## 2026-12-18 · P1（基于 P0 快照）

- [x] sql/001_orders.sql、WorkOrderService、OrderState、AiAnalysisService、EquipmentService、DeviceCache、JWT 主体、Controller 和实体。mvn package 通过 2 个 JUnit 测试。隔离实例使用 scripts/order_regression.py，在 Redis 离线下 8 并发 24 次同键返回同一 ID，另一个故障独立建单。4 次并发开始仅一次成功，改内容和错误版本被拒。数据库核对新增仅两行，已完成版本 2、已驳回版本 1，设备恢复正常。
- [x] docs/bench-v2.json 同数据同请求，ix_history 预估 100 行，P95 22.608 ms，234.71 请求/秒，SELECT 仍为 400。单轮历史接口测试不代表整体 SLA。
- [!] 待在真实 Redis 下核实命中率、并发重建、断线复连及事务强制回滚。布隆与互斥限单 JVM，跨实例需要同步和可靠失效。旧客户端无键仅按 30 秒时间桶去重，显式键才有稳定重放语义。下一步接入受保护的 Agent 网关。


## 2026-12-18 · P2

- [!] AgentSecurity、AgentGateway、application.yml、agent/main.py。Java 17 + Boot 3.5.5 + Spring AI 1.1.8 WebMVC STATELESS（MCP Java 0.18.3）编译，mvn -o test 2/2。Python 3.12 虚拟环境 pip check 通过，FastAPI TestClient /health 返回 up，错误服务密钥返回 403。LangGraph 1.3.4、LangChain 1.7.0、mcp 1.30.0。后续 P3–5 接通工具与 execute 后再验证全流。


## 2026-12-18 · P3

- [!] sql/002_tools.sql 已在测试库执行。BusinessTools、McpTools、ToolController、agent/tools.py。mvn package 通过，运行日志 Registered tools: 5。WORKER 请求 /parts/3 得实库库存，普通 JWT 直接访问 /mcp 返回 403。关闭 Agent 后 /agent/stream 返回降级事件。待接入 P4 条件图复测全部工具。


## 2026-12-18 · P4

- [x] agent/workflow.py 与 agent/harness.py 接入真实 LangGraph。通过 Java SSE → FastAPI → Python SDK initialize/list_tools → Java MCP，设备 3 实库档案、5 条历史、轴承库存 5、工单 10004 已完成均返回成功。输入异常振动伴随温度升高触发追问。MCP 初始化通知有 missing handler 警告，调用正常。
- [!] 诊断分支待 P6 实现 report。P5 需跑预算、确认和服务重启。


## 2026-12-18 · P5

- [x] tests/test_agent.py，.venv/Scripts/python -m pytest -q tests 7 通过。含步数、工具、模型、Token、重复、循环、超时、读重试与写不重试。关闭再打开 SQLite checkpoint 后确认/取消、错误摘要、跨线程和重放用例通过。该组工具用 AsyncMock，只证明控制流。
- [!] P6 检索接通后复测 Java 真写、过期、取消及进程重启。


## 2026-12-18 · P6 与 P1–5 复验

- [x] agent/retrieval.py 通过本地 BM25、过滤、改写、注入及 RRF 单测，pytest 9 通过。进程 4080 生成待确认草稿后关闭。进程 7980 用同一 SQLite 文件恢复，错误摘要拒绝，正确确认通过真实 MCP 生成 10006，设备 3 实库变为故障，重复确认被拒。另一次取消后 order_confirmation.order_id 仍为 NULL，重放被拒。五个 MCP 工具都已实际调用。
- [x] 本地 BM25 一次 DeepSeek 响应解析失败，降级摘录。关闭模型思考模式后另一条合成故障成功返回候选，usage 164 tokens。两次单例不能作为评测。
- [x] Docker Desktop 启动后独立 Redis 7 可用。新设备并发 20 次均正常，实测缓存 TTL 548 秒。测试库临时触发器强制设备更新报错，无工单残留，移除触发器后原键重试成功，缓存 TTL -2，回源设备故障。
- [!] models/server.py、pgvector 增量和真实混检待权重与环境验证。需复查缓存中断恢复及确认过期。


## 2026-12-18 · P7

- [!] agent/context.py 按窗口和摘要裁剪，历史维修只取有结果的完成单，去重并限制注入长度，用户输入与已确认记录分开。tests/test_context.py 等 10 通过。仍需验证跨用户与设备更新的完整链路。当前用户隔离基于服务端主体、设备、会话三元组，非多租户资产授权系统。


## 2026-12-18 · P8

- [x] Vue DiagnosisView、PartsView、WorkOrderView、登录和路由接入，npm run build 通过（主包过大警告）。修复 Windows psycopg 事件循环和网关 SSE Content-Type，限制 MCP 仅查本设备工单，修正布隆哈希。mvn package 2 通过。
- [x] scripts/browser_test.py 在 Chrome 无头模式通过，真实 WORKER 登录、选择 EQ001、振动温升、追问、运行 30 分钟、MCP、BM25 原文、草稿、确认、详情 #10009。使用真实 PostgreSQL 检查点、MySQL，关闭模型。重复确认由 P6 服务测试覆盖。
- [!] 库存写入和跨账号页面仍待回归。Redis 启动瞬间有连接失败并回源。下一步执行离线评测。


## 2026-12-18 · P9

- [x] evaluation/generate.py、run.py、cases.jsonl、两轮原始与汇总和 [评测记录](evaluation.md)。python -m evaluation.run 两次，测试替身和 BM25 的 300 条组合回归从 221 到 270 通过。改动仅在候选排序、追问和重复申请防护。pytest 10 通过。
- [!] 独立场景只有 15 种，30 条库外或不相关用例未通过，不能按 300 条独立真实业务评测验收。compare.py --help 通过，连接实验及 RAGAS、LangSmith 实测待补。


## 2026-12-18 · 用户要求暂停，先清理 C 盘

- [-] P10 暂停于 1deaeaf 后的部署文件。已编写根 compose.yaml、.env.example、Dockerfile、sql/demo.sql、sql/pg.sql 和 scripts/*.ps1，docker compose --profile hybrid config --quiet 通过。演示用户登录成功，备件写入 ADMIN 200、WORKER 403。未构建整套镜像。待写中文 README、启动排错、API 与面试指南，核对 .dockerignore 和脚本。
- [x] P5 补测真实跨账号确认及过期草稿均未生成工单，未知空压机振动拒答。过期时 UI 当前仅报告中断。
- [!] P1.1 后续启用 Redis 的同键并发复测出现部分 409（有请求返回 ID 10011）。未核对该轮总行数。撤回通过标记。优先检查 WorkOrderService.create 在 Redis 标记已存在时读取 previous() 的时机、事务隔离与设备锁，复测同键并发、冲突载荷及断 Redis，不得只看早期成功记录。
- [-] 下次先读五份文档，检查 git log/status、磁盘余量。仅使用隔离实例，所有本轮测试进程已停止，临时库不作为下次依赖。禁止在原有业务库导入 equipment_db.sql。按脚本重建测试环境，先复跑 scripts/order_regression.py 再继续 P10。


## 2026-12-18 · 恢复开发，基点 19996c3

- [x] 已重读五份协作文档，确认 codex/agent-v2 干净。隔离 MySQL 8.0.46 新数据目录、V1 → 001 → 002 → demo、Redis 7。原版本 scripts/order_regression.py 同键 24 次可复现业务码 409，数据库仅一张单。锁前与锁后重复查询可能命中 MyBatis 会话内空结果。
- [x] WorkOrderService 只在提交后写 30 秒 ID 提示，命中时按 ID 核查数据库请求键及摘要。未命中只在设备锁后按请求键查询。DeviceCache 记录删除失败并在重连时先清旧值。mvn -o package 通过。增强 scripts/order_regression.py 核对待处理行。设备 4 无未结单时连续执行 check(url,token,4,db) 十轮，8 并发 × 每轮 24 请求均业务码 200。docker pause 隔离 Redis 后另跑一轮，再 unpause。每轮独立故障另建一单、同键改内容 409、错误版本拒绝、并发开始仅一次成功。SQL 核实共 22 行和 22 个不同键。Redis 恢复注入旧缓存后状态正确回源。单实例范围，跨实例布隆同步仍有限制。

## 2026-12-18 · 32002f0 后的联调

- [x] P3/P5/P6 后端增量 003_approval、AgentSecurity、McpTools、BusinessTools、AgentGateway、agent/{tools,workflow,retrieval}.py。Maven package 成功，pytest -q tests 12 通过。VIEWER 不可写。取消和确认分别留时间戳，确认失败不自动重试。测试覆盖混检断线保留筛选条件、库外问题提前拒答。
- [x] P6 scripts/fetch_models.py 校验两组模型文件，models/server.py 加载本地权重，独立 pgvector pg16 跑 python -m scripts.hybrid_regression，512 维、实际精排、重复跳过、增删改、型号与版本检查通过。Compose 用同一 BGE 服务，python -m agent.retrieval 已建 V2 索引。
- [x] P10 空白隔离卷启动 MySQL、Redis、pg、server、agent、web。修复 demo.sql 中文编码。Docker Desktop 在暂停后失去响应，重启后 docker compose up -d --build --wait 成功，原测试数据和索引仍在，容器访问模型 /health 返回 up。未连接用户原业务库。
- [!] 目前是本机模型服务接入，尚未验证 hybrid 配置内模型镜像全自动下载。接着核对 UI 权限及取消审计。

## 2026-12-18 · dd835fc 后的 P5/P7/P8 联调

- [x] 前端 AppLayout、router、DiagnosisView、WorkOrderView、EquipmentView、api/workOrder.ts。只读菜单、操作隐藏，工单状态写入携带版本，流断开可恢复，修正未确认成功提示。npm run build 含类型检查通过，仍有大包警告。重建 web 后 LAB_DISPOSABLE=yes，Chrome scripts/browser_test.py 登录 demo-worker，主轴电机 EM-V2-M 多轮诊断并确认工单 #5，详情待处理。SQL 核对 order_id=5、confirmed_at 非空、设备故障。
- [x] scripts/approval_regression.py 连接 BGE 混检 + DeepSeek。跨用户、跨设备恢复无历史，篡改摘要、越权确认、重放被拒。取消后同设备总数仍为 2，SQL cancelled_at 非空且 order_id、confirmed_at 均空。scripts/role_browser_test.py 验证 demo-admin 库存写入、demo-viewer 可见且无写按钮、路由保护。
- [x] 生成草稿后 docker compose stop agent，SSE 返回降级。scripts.order_regression.check 对设备 5 实跑 24 次同键请求，均为 200、工单 #6，独立故障 #7，流转与设备复位通过。docker compose up -d --wait agent，使用原主体与 session_id 恢复相同 PG 草稿并成功取消。

## 2026-12-18 · P9 真实模型与离线回归

- [x] 在 7422128 业务代码上复核 evaluation.run 同一 300 行。行为 300/300，严格综合 255/300，45 条拒答未走固定工具序列。第二轮数据另存 second-*。本次保留失败样本，没有改动 cases.jsonl。
- [x] 隔离库 V1 通过管理员 /knowledge-vector/rebuild 建 15 个片段。evaluation.compare 分两批覆盖所有 15 个单轮问题，四组 60 次真实返回。evaluation.judge 对固定 3 道题共 12 个回答调用 RAGAS + DeepSeek + BGE，evaluation.summarize 生成统计。原始 JSONL 仅含演示数据，报告见 evaluation.md。scripts.cache_bench 热设备读取 100/100，P95 16.549 ms。
- [!] 没有 LangSmith 密钥，未向该平台发送数据。未验证独立真实业务样本、专家标注、V1 Token 降幅、全站 SLA 或通用无依据率。

## 2026-12-18 · 0dbc5b4 后的 P10 验收

- [x] scripts/migration_regression.py 在全新无网络临时 MySQL 中载入 V1 数据及追加工单，再逐一应用 001–003。核对 2 用户、2 原角色、2 关联、1 设备、4 单、5 分析原值均保留，新增 VIEWER，旧单版本 0。
- [x] 新增 HealthController、Compose 健康检查和 start.ps1 -Offline。独立项目 maintenance-v2-demo 空白卷启动，脚本生成本地 .env。首次 Java 探针误连 PG 返回 503，修正为业务 DataSource 后再次运行 scripts/start.ps1 -Maven 本机Maven路径 -Offline，Maven 2/2，六个服务均 healthy，GET /health 为 up。未注入模型密钥，scripts/approval_regression.py 报本地 BM25，订单数 1→1。scripts/browser_test.py 再次通过，演示工单 #5。
- [x] README、api、operations、interview-guide、resume-verification 已写，架构、计划和验收清单同步。两个测试项目的 ID 相互独立，旧项目 emv2-r2 已停止并保留卷。默认演示从 http://localhost:5173 登录。
- [!] 可选模型镜像、LangSmith 云端、规模评测仍需独立验收。下一步先补服务并发、预算截断和资料变更反例。

## 2026-12-18 · ae2ca93 后的交接

- [x] P2、P5、P7。agent/main.py 以 JSON 记录请求、会话、阶段、工具及预算。workflow.py 区分工具失败与上一次成功结果，DiagnosisView 同步显示。tests/test_service.py 覆盖身份、伪造字段、同会话互斥、并发容量、超时释放、预算耗尽保留已查档案、失败工具名称与后续库存降级。Python 3.12 下 python -m pytest -q tests 为 15 通过，pip check 通过。docker compose logs 中已核对真实确认请求的 Java 网关、MCP 与 Python 三方 ID 一致。
- [x] P7、P8。npm run build 通过，主包仍有体积警告。docker compose up -d --build --wait agent web 后，用 LAB_DISPOSABLE=yes 执行 python -m scripts.memory_regression，同主体同会话由 QA1 读到 QA2，测试临时设备已移除。approval_regression.py、browser_test.py 通过，第二次演示工单 #6。WorkOrderView 使用设备选择器和提交中保护，manual_browser_test.py 真实新增、开始、完成水泵维修通过。默认库中本次两张合成诊断单 #5、#6 已按状态机驳回，记录保留，电机恢复正常。
- [x] P6、P9 复验。最终 Agent 镜像使用临时 schema 再跑 scripts.hybrid_regression 通过，模型仍为 D 盘本机服务。重新执行 300 行离线回归并逐行比较，除计时外完全一致。13 个 Markdown 文件 67 个本地链接有效，四个 Mermaid 代码块齐全，四组连接汇总从原始结果重算一致。git diff --check 和 docker compose --profile hybrid config --quiet 通过。
- [x] 当前分支 codex/agent-v2，基点 5a44c7e，未推送。默认 maintenance-v2-demo 六服务均健康，http://localhost:5173 可直接演示，未配置付费模型。临时 BGE 进程已停止，未清理权重或数据库卷。脚本重新启动前留意系统环境中的 DEEPSEEK_API_KEY 会覆盖 .env。
- [!] P9 真实独立样本、无依据率及更大规模对照仍不足，LangSmith 无密钥。P10 Docker 数据盘位于 C 盘，余量约 3.6 GB，未在此下载额外 Torch 镜像和第二份模型，不能把宿主机权重测试视为可选镜像冷启动验证。
- [ ] 下次先按 AGENTS.md 读五份文档、核 Git 和源码，运行 docker compose ps、python -m pytest -q tests。优先在容量充足的隔离环境按 operations.md 验证 models，再用独立新样本核查拒答与工具标注冲突。原回归集和结果保留，禁止为提高分数改写样本。

## 2026-12-18 · P10.3 演示账号与版本发布准备

- [x] 分支 codex/agent-v2，基点 7817648。用户确认将 V2 作为 GitHub 默认版本，保留 V1 供查阅。已核对远端 main 的原始提交，并创建 v1.0.0 注释标签。git ls-remote origin 确认标签解引用为 5a44c7ea7be5190a5009bf3282e0116929f2b79d。原始 equipment_db.sql 未改动。
- [x] backend/equipment-server/sql/demo.sql、AuthService.login、scripts 下的登录与迁移回归、README、API 和运维说明同步。早期记录中的带前缀名称仅是当时的测试信息，当前使用 README 中的 worker、admin、viewer。演示库原 ID 3、4、5 和角色保留，旧样例 1、2 仅在 V2 演示库改名停用。当前演示环境已轮换本地 JWT 签名密钥，旧会话须重新登录。
- [x] Maven 离线 package 通过。scripts/migration_regression.py 验证六张旧表原值和新演示账号，approval_regression.py 与 role_browser_test.py 通过。逐个验证新账号登录、角色、原 ID 与设备查询，旧名和旧密码均被拒。发布前检查 Markdown 链接、历史差异和密钥，未发现本地密钥被提交。
- [x] 2026-12-18 用户授权发布 V2 为主版本。git push origin HEAD:refs/heads/main 通过系统代理快进到 019cf9b。git ls-remote --symref origin 核实默认 HEAD 和 main 均指向该版本，v1.0.0 仍指向原版 5a44c7e。V2 README 可直达 V1 代码、原说明和 ZIP。后续提交按 Git 记录核对，下一次会话先核实本地与远端差异。本次推送授权仅用于本次发布，未完成验收项仍见 P9 与 P10.2。

## 2026-12-18 · V2.5 启动

- [-] 新分支 codex/agent-v2.5 从 v2.0.0 创建，基点 c924afe，已核远端 main、工作区和五份文档。pytest -q tests 基线 15 通过。项目和 .git 均在 D 盘，C 盘约 2.9 GB，D 盘约 90.6 GB。只在隔离环境验证，缓存与临时文件使用 D 盘，不迁移其他 Docker 项目。先做 A4/A6，之后按验收清单逐项推进。

### V2.5 · A4 / A6 · c7b0dd7

- [!] 提取 modules.approval.ApprovalService 与 modules.equipment.EquipmentEdit。以草稿 UUID 为操作号，新增内部和用户回执，Agent 在断线、恢复与确认失败时核对 MySQL 结果。已关联回执的工单禁止删除。增量 004 创建失效队列与反馈表，尚未应用到原演示库。
- [x] Maven -o package 2/2，pytest 18 通过（含三种终态恢复不执行写入），migration_regression.py 隔离 V1→004 通过。下一步双实例联调核实跨进程回执和编辑状态保护。

### V2.5 · A3 / A4 / A6 / A1 · 54995be

- [x] GrantStore Redis 短授权按主体共享限流，DeviceCache 共享短租约、布隆提示、负缓存、Lua 校验持有者、提交后删除并按 MySQL 队列重投。agent/runtime.py 每进程连接池，同会话绑定 PG 连接级锁。双进程首次建表复现阻塞锁与并发建索引死锁，改用有界 try-lock 轮询。scripts/session_regression.py 在空 schema 并行初始化、争用、释放通过。
- [x] em25lab 临时 MySQL/PG 和独立 Redis，Java 48080/48081、Agent 48000/48002，MCP 回调到第二台 Java。scripts/cluster_regression.py 交替实例确认、丢弃回执、恢复、再确认仍为 #5，跨账号查回执失败、设备资料不能覆盖故障状态，切换实例流转和缓存刷新通过。approval_regression.py 通过。暂停隔离 Redis，Agent 降级，order_regression.check 设备 5 同键 24 次均成功，仅 #6，独立故障 #7，恢复后失效队列 0。缓存失效为最终一致，重连至重投之间仍有短暂旧值窗口。
- [!] A1 agent/planner.py、workflow.py、DiagnosisView 实现组合任务规划与结果检查，模型只能排列允许的只读任务，条件任务按真实结果跳过。pytest 21 项通过，真实模型和新版 UI 待后续联调。

### 2026-12-22 · V2.5 · A1 / A2 / A5 / A7 · 基点 082049d

- [x] codex/agent-v2.5，在 D 盘恢复，em25lab 独立临时库。agent/planner.py 一次真实 DeepSeek 合成请求返回允许的三步计划，103 Token。scripts/browser_test.py 在 Chrome 通过条件查询（历史无滤网故障，跳过库存）、追问、确认、查看 #10。其余在线联调关闭大模型。
- [x] agent/hybrid.py 和 retrieval.py，python -m agent.retrieval 后 python -m scripts.hybrid_regression 在独立 schema 通过本机 CPU BGE、512 维、重排、HNSW 存在、词项补建、增量、删除、型号和版本检查。仅小语料功能验证，不推断大库性能。
- [x] modules/feedback、context.py、WorkOrderView。首次联调发现新旧表排序规则不同，改用二进制精确比较。Maven 离线 package 2/2，python -m scripts.feedback_regression 验证 #7 提交、越权拒绝、审核、型号变化、撤回、不可删除。scripts.cluster_regression 恢复 #8、重放和跨主体回执均通过。隔离库重复执行 004 成功，未动既有演示卷。
- [x] Java Actuator、Python Prometheus 和 OpenTelemetry。两台 Java 匿名 401，Agent 匿名 403，监控凭据访问均 200 并观察到网关、MCP 和 Agent 耗时。pytest -q tests 22 项通过，含内存导出器父子链路、预算中断后返回部分快照仍标错。未连接外部采集器，也未重建整套镜像。
- [-] A8 旧集 python -m evaluation.run 改写入 evaluation/v25/regression，行为 300/300，严格 255/300，45 例为注入、库外或无关追问提前停止读取。下一步冻结独立样本，分别核对证据、工具、副作用和拒答。

### 2026-12-22 · V2.5 · 3620a11 / 413616d 后续

- [x] A8。413616d 冻结 300 个合成对话与预期。scripts/evaluate.ps1 分开跑旧集和新集。旧集逐行与原版比较，除耗时外一致，严格 255/300。新集首轮 289/300。agent/retrieval.py 先按故障信号和词对排序再截断，同义词归一化后复测 299/300。拒答 40/40、工具序列 300/300、引用 170/170、候选 169/170。检查原始结果、失败条目、样本摘要及 82 个本地文档链接通过。详见 docs/evaluation.md。均为本地 BM25 和模拟工具，真实维修专家独立复核 0 条。
- [x] A2 追加隔离 schema 的 1000 份同文档副本，scripts.hybrid_regression 验证两路各 50 个候选且型号不匹配时两路为空。仅检查候选边界。pytest -q tests 24 通过。前端 npm.cmd run build 含 vue-tsc 通过，仍有单包超过 500 kB 警告。docker compose --profile hybrid config --quiet 通过。
- [x] A3–A5。Chrome 管理员核验并撤销 #5，反馈联调 #11 通过。浏览器留下 #9 和 #10 待处理，#12 完成后设备仍故障，发现 cluster_regression 误假设无其他工单。按原未结单数修正并增加独立新设备。复跑 #13 仍故障，#14 全结恢复正常，跨实例回执和重放通过。
- [!] A8.1 样本 S247 未命中预期候选，需更多独立标注判断支座振动与固定件关联，保留失败。V2.5 未重新构建完整 Compose 镜像、未接外部 OTLP 或 LangSmith，P9 与 P10.2 的历史限制仍在。D 盘仓库及 .git 已核实，C 盘约 2.44 GB 可用，未迁移 Docker 数据。

#### 发布前的隔离测试环境

- [x] 本地分支 codex/agent-v2.5，核对 git log -5 和 git status -sb。git ls-remote 对照本地附注标签，GitHub main 和 v2.0.0 对应 c924afe，v1.0.0 对应 5a44c7e。当时 V2.5 尚未推送。演示 http://localhost:45173 仅在临时进程运行时可用，em25lab 为独立临时数据库，停止或重启可能丢失数据，勿把它当作常用演示库。
### 2026-12-22 · V2.5.0 发布基线与接续

- [x] 用户授权将 V2.5 设为 GitHub 主版本并保留两个历史标签。发布前从 origin 获取 main，确认 c924afe 到 codex/agent-v2.5 的 1530d51 可快进。复跑 pytest -q tests，24 项通过。更新 README、版本导航、升级说明及会话恢复入口。
- [x] 发布采用 main 与附注标签 v2.5.0 指向同一提交的方式，保留 v1.0.0（5a44c7e）和 v2.0.0（c924afe）。接续先用 git ls-remote --symref origin HEAD refs/heads/main 'refs/tags/v*' 对照 git show-ref --tags -d 和 git status -sb。历史基线以标签解引用后的提交为准。
- [ ] 先运行 .venv/Scripts/python -m pytest -q tests 和 .\scripts\evaluate.ps1 核对结果。优先复核 S247 与新标注，避免按单例硬编码。若继续做全容器验收，先核实 Docker 数据盘空间并使用隔离项目和卷。不要重放 V1 快照或删除原有卷。
