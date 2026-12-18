# 设备运维与智能故障诊断 Agent 系统

维修员选择设备，描述异常，补充工况和持续时间。系统查询档案、维修记录与库存，列出可追溯的候选原因和排查建议。维修员核对草稿并确认后，Java 才创建工单。模型或 Agent 暂停时，仍可直接使用工单管理。

## 在 Windows 启动

准备 Docker Desktop 的 Linux 容器、JDK 17、Maven 3.9 和 PowerShell。首次构建需要网络。在仓库根目录运行以下命令。

```powershell
.\scripts\start.ps1
docker compose ps
Invoke-RestMethod http://localhost:8080/health
```

打开 [本机演示](http://localhost:5173)。脚本会在缺少 .env 时生成独立随机凭据。PowerShell 已有的环境变量优先于 .env。无外部模型密钥时默认使用本地 BM25 和原文摘录。若系统已配置 DEEPSEEK_API_KEY，诊断可能请求外部模型并计费。请只输入演示数据。

|演示账号|密码|可演示内容|
|---|---|---|
|demo-worker|Lab-worker-V2!|追问、诊断、确认、维修流转|
|demo-admin|Lab-admin-V2!|备件管理、管理员操作|
|demo-viewer|Lab-viewer-V2!|只读查询和写权限拦截|

以上账号来自空白演示库。禁止公开部署、复用演示密码或把旧数据库挂到初始化目录。已有数据请先看[迁移与排错](docs/operations.md)。

## 三分钟演示

1. 维修员登录，进入「智能诊断」，选主轴电机 EM-V2-M，输入“设备异常振动并伴随温度升高”。
2. 收到追问后补充“电机负载运行持续30分钟”。展开设备、历史与库存，核对检索方式、候选原因、原文和版本。
3. 生成草稿，检查设备、描述和依据。先取消一次，在工单列表核实没有新增。再次申请并确认，打开新工单详情，查看设备状态。
4. 在工单管理开始维修，填写处理结果后完成。若同设备还有未结单，设备状态按所有未结单汇总。
5. 换只读账号检查写入口。主动中断网络请求后先恢复会话、查看列表，避免误报修。

## 代码与证据

|关注点|入口|
|---|---|
|Spring Boot 业务、权限、事务、Spring AI MCP|[Java](backend/equipment-server/src/main/java/com/equipment) · [增量 SQL](backend/equipment-server/sql)|
|FastAPI、LangGraph、预算、检索|[Agent](agent) · [模型服务](models/server.py)|
|Vue 3、Element Plus、SSE|[诊断页面](frontend/equipment-maintenance-web/src/views/DiagnosisView.vue)|
|系统、流程、时序和数据关系|[V2 架构图](docs/architecture-v2.md) · [V1 基线](docs/architecture-v1.md) · [差距](docs/feature-gap-analysis.md)|
|演示与复现|[启动运维](docs/operations.md) · [接口](docs/api.md) · [面试指南](docs/interview-guide.md)|
|可验证的成果|[实测报告](docs/evaluation.md) · [简历核验](docs/resume-verification.md)|
|后续开发|[协作规则](AGENTS.md) · [计划](docs/upgrade-plan-v2.md) · [进度](docs/upgrade-progress.md) · [验收](docs/acceptance-checklist.md)|

本项目用于本地工程演示。诊断依赖三份示例资料，模型选择候选原因，工具规划依靠条件图和规则。所有建议待现场核实，高风险操作应由有资质的人员处理。真实连接评测仅覆盖 15 个单轮问题，另有 300 行合成流程回归，两组结果分开报告。
