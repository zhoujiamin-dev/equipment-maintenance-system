# 启动、迁移与排错

## Windows 本地演示

使用 PowerShell，在仓库根目录操作。准备 Java 17、Maven、Docker Desktop Linux 引擎和 Compose v2。检查 5173、8080 端口。前端在容器内用 Node 24 构建。开发测试另需 Python 3.12、Node 及 Chrome。

```powershell
java -version
docker version
docker compose version
.\scripts\start.ps1
docker compose ps
Invoke-RestMethod http://localhost:8080/health
```

Maven 未加入 PATH 时用 `.\scripts\start.ps1 -Maven 'D:\tools\maven\bin\mvn.cmd'`，路径换为本地实际文件。已缓存依赖可加 -Offline，仅影响 Maven。脚本会切到项目根目录，创建缺失的 .env、校验配置、打包 Java、构建镜像并等待健康。不要把含凭据的完整 compose config 结果贴到日志或工单。用 `docker compose config --quiet` 校验。

默认项目 maintenance-v2-demo，仅将 Java 和静态站点映射到回环地址。前端 API 默认 http://localhost:8080，CORS 允许 http://localhost:5173 。请用 localhost 访问页面。MySQL、Redis 仅业务网络可见。PG 与 Agent 位于 AI 网络，Java 同时加入两张网络。正常暂停用 `docker compose stop`，恢复用 `docker compose start`，保留 MySQL 和 PG 数据卷。勿删除数据卷。环境变量变更后需重建对应容器。不要在有数据后随意修改数据库密码。

## V2 演示账号

见 [README 登录表](../README.md)。三个账号只用于本地演示。V2 初始化时会在自己的空白库中停用快照带入的两个同名样例，保留原 ID。V1 的原始 SQL 和独立数据库不受影响。既有数据卷不会重放 demo.sql，禁止为修改账号重新导入整套初始化文件。账号改名后请退出旧会话再登录。

## 数据升级

1. 区分空白演示和已有库。空白卷由 Compose 按 V1 快照、001、002、003、004、demo 顺序初始化。原始 equipment_db.sql 有 DROP TABLE，demo.sql 添加演示账号和数据。已有库均禁止运行这两个文件。
2. 对已有 V1 库先做可恢复备份，确认目标实例、主键类型、字符集、已执行版本及停写窗口，在副本演练。比较原表行数、设备、角色和未结工单。MySQL DDL 可能隐式提交，不能依赖整体事务回滚。
3. 按顺序各执行一次 [001_orders](../backend/equipment-server/sql/001_orders.sql)、[002_tools](../backend/equipment-server/sql/002_tools.sql)、[003_approval](../backend/equipment-server/sql/003_approval.sql)、[004_platform](../backend/equipment-server/sql/004_platform.sql)。已有 V2.0 只需补 004。检查 cache_invalidation、repair_feedback、 work_order.version、唯一键、历史索引、spare_part、order_confirmation、equipment.model 和 VIEWER。旧记录 version 初始 0，request_key 为空。若中断，先核对已存在的列、表和索引，仅补未执行部分。
4. 在独立 PG 数据库准备 [pg.sql](../backend/equipment-server/sql/pg.sql)，确认 vector 扩展权限。检查点初次请求由 AsyncPostgresSaver.setup 初始化。V2 建索引使用下节命令，V1 的 knowledge_chunk 单独管理。不要覆盖已有库连接。验证查询、建单、状态和角色后再切换。失败时停写，恢复已验证的备份和对应应用版本。
5. 本地演练可运行 `python scripts/migration_regression.py`。脚本只操作它新建的无外网临时 MySQL，比较六张旧表原列的值，退出后自动移除该临时容器。

## 检索与模型

默认只需六个服务。没有 BGE_URL 就使用本地资料 BM25。没有 DEEPSEEK_API_KEY 就摘录候选原因。系统环境变量优先，若希望离线演示，先确认当前终端和 .env 均不提供模型密钥。模型只接收故障、待排序候选及裁剪的历史，可能含用户输入，禁止发送敏感数据。

启用混检需要更多磁盘、内存和下载时间。在已启动的演示环境执行以下命令，等待模型健康后建立索引。

```powershell
docker compose --profile hybrid up -d --build --wait models
$env:BGE_URL = 'http://models:8001'
docker compose run --rm --no-deps agent python -m agent.retrieval
docker compose up -d --wait agent
```

如需持久化，在 .env 设置同一 BGE_URL。停止模型前应先清空该配置并重建 agent。若使用本机模型服务，用容器可达的 BGE_URL 和 EMBEDDING_URL，后者需含 /embed。实测采用本机权重模式，Compose 的 models 独立镜像首次下载未完整验证。可设置 MODEL_DIR，在 Python 3.12 环境跑 `python scripts/fetch_models.py` 校验固定版本的权重，再在安装了兼容 CPU Torch、sentence-transformers、FastAPI 和 Uvicorn 的环境用相同 MODEL_DIR 启动 `python -m uvicorn models.server:app --host 127.0.0.1 --port 48001`。Windows Docker Desktop 可尝试 http://host.docker.internal:48001 。先从容器内检查 /health 能否访问。

知识源为 backend/equipment-server/src/main/resources/knowledge 下的 UTF-8 txt，可能原因和排查建议按现有标题分节。同名 JSON 可写 type、model、version。未指定版本时使用摘要前十位。资料打包进 agent 镜像，更新后先重新构建镜像，再基于完整目录执行索引命令并更新 agent。索引会清除已从源目录消失的资料。禁止用残缺目录对正式索引执行。混检不可用会标注降级，正常检索但证据不足时拒答。

## 测试

```powershell
.\scripts\test.ps1
.\scripts\evaluate.ps1
$env:LAB_DISPOSABLE='yes'
.venv\Scripts\python scripts/approval_regression.py
.venv\Scripts\python scripts/role_browser_test.py
.venv\Scripts\python -m scripts.memory_regression
.venv\Scripts\python scripts/manual_browser_test.py
$env:LAB_USERNAME='worker'
$env:LAB_PASSWORD='worker123456'
$env:LAB_EQUIPMENT='EM-V2-M'
.venv\Scripts\python scripts/browser_test.py
```

test.ps1 运行 Maven 测试、安装 Python 依赖、跑 pytest、npm ci 和构建。evaluate.ps1 重新生成离线 raw.jsonl 和 summary.json，比较时保留旧数据。集成脚本仅针对隔离演示库，会写确认记录、库存和真实测试工单。型号更新测试会新增、修改并移除一台带随机编号的临时设备。真实模型评测还需 evaluation/requirements.txt，步骤见[评测报告](evaluation.md)。

## 排错顺序

|症状|先查什么|
|---|---|
|Docker 管道失败|检查 Docker Desktop 和 docker version 的 Server 部分。先确认其他项目状态，再决定是否重启引擎|
|MySQL 已启动，Java 503|核实 001–004、数据库用户和 JDBC 目标。健康检查读取 MySQL 表结构，不能指向 PG。已有卷不会重放初始化脚本|
|中文乱码|核查源文件 UTF-8、客户端 SET NAMES utf8mb4 和库中实际值。修改 SQL 文件不会修复既有数据|
|登录后空页面或 401|确认浏览器使用 localhost，Java 已健康，重新登录。切换测试环境时旧 JWT 失效|
|SSE 报错或无响应|查 docker compose ps 和 server、agent 最近日志。按 request_id、trace_id、session_id 关联。检查共享密钥、PG、并发和超时。日志对外提供前脱敏|
|保存后断线|先恢复原设备会话并查工单列表。中断浏览器连接不能撤回已提交事务。摘要变更或超时应申请新草稿|
|没有向量结果|确认服务 /health、BGE_URL、512 维向量、索引版本、型号和资料完整性。检索与检查点共用 PG 时，PG 离线可导致整轮 Agent 不可用|
|重复 409|核对版本、同键请求体、数据库唯一索引和旧客户端时间桶。禁止在结果未知时自动换键重发|

演示采用单个 Java 和 Agent 实例。V2.5 已在共享 MySQL、Redis 和 PG 的两组进程间测试授权、回执、会话锁及失效。仍需根据实际部署验证容量和故障切换。不要直接将本配置作为生产部署。

## V2.5 启动与观测

默认演示项目的 scripts/start.ps1 等待 MySQL 就绪，执行挂载的 04.sql 追加两张表。手动部署要先确认目标库并备份，再补 004。旧混检索引需重新运行一次建索引命令以补齐词项。V1、V2 使用独立卷。

配置独立随机 MONITOR_TOKEN 后，用 Authorization 请求头传 Bearer 令牌。Java 的 /actuator/prometheus 提供 maintenance_agent_gateway_seconds 和 maintenance_mcp_tool_seconds，管理员也可登录读取。Agent 内网的 /metrics 提供 maintenance_agent_turn_seconds、maintenance_agent_tool_seconds、maintenance_retrieval_seconds 和 maintenance_agent_tokens_total。默认不启用监控令牌。按 action、outcome、tool 或 path 聚合，避免在标签写入用户或会话标识。可选 OTEL_EXPORTER_OTLP_TRACES_ENDPOINT 填写可信 OTLP HTTP 接收端完整地址（含 /v1/traces）。按去掉连字符的 request_id 关联 Java 请求日志与 Agent trace。
