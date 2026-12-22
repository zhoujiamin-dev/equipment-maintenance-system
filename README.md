# 设备运维与智能故障诊断 Agent 系统

**V2.5.0 当前版本** · Spring Boot 业务服务 · FastAPI / LangGraph 诊断服务 · Vue 3 运维工作台

从一次“设备异常振动、温度升高”的报修开始。维修员选择设备，补充工况与持续时间，查看维修历史、资料原文和备件库存。系统列出待核实的原因与排查步骤，维修员确认草稿后才创建工单。即使诊断服务离线，仍可手工报修、开始维修和填写处理结果。

[快速启动](#快速启动) · [演示流程](#演示流程) · [系统架构](docs/architecture-v2.md) · [API](docs/api.md) · [实测报告](docs/evaluation.md)

## 版本导航

|版本|适用场景|源码与说明|
|---|---|---|
|V2.5.0 当前版|组合查询、跨实例恢复、反馈核验和监控|[版本源码](https://github.com/zhoujiamin-dev/equipment-maintenance-system/tree/v2.5.0) · [下载 ZIP](https://github.com/zhoujiamin-dev/equipment-maintenance-system/archive/refs/tags/v2.5.0.zip) · [部署手册](docs/operations.md)|
|V2.0 历史版|多轮诊断、MCP 工具、可追溯检索、人工确认与工单流转|[版本源码](https://github.com/zhoujiamin-dev/equipment-maintenance-system/tree/v2.0.0) · [原版 README](https://github.com/zhoujiamin-dev/equipment-maintenance-system/blob/v2.0.0/README.md)|
|V1.0 原版|企业设备运维与故障辅助分析系统，包含设备管理、维修工单、维修历史和 RAG 故障辅助分析|[原版源码](https://github.com/zhoujiamin-dev/equipment-maintenance-system/tree/v1.0.0) · [原版 README](https://github.com/zhoujiamin-dev/equipment-maintenance-system/blob/v1.0.0/README.md) · [下载 ZIP](https://github.com/zhoujiamin-dev/equipment-maintenance-system/archive/refs/tags/v1.0.0.zip)|

V1 固定在标签 `v1.0.0`，对应提交 `5a44c7e`。如需复现原版，可将它检出到独立目录，按原版 README 配置独立数据库。V1 和 V2 请使用独立的数据卷。

```bash
git clone --branch v1.0.0 --single-branch https://github.com/zhoujiamin-dev/equipment-maintenance-system.git equipment-v1
```

## V2.5 更新

- **组合查询**可以同时查设备档案、维修历史和库存。系统先列出计划，再根据前一步的结果决定是否继续查询。
- **跨实例恢复**通过共享授权、会话锁和审批回执核对建单结果。连接中断后可恢复会话查看原工单号。
- **维修反馈**由另一位管理员核验。后续诊断仅引用同设备且型号和类型仍匹配的经验，支持撤销。
- **检索与监控**支持持久化 BM25、HNSW 向量索引、并行检索和可选的 Prometheus 指标与 OpenTelemetry 追踪。

从 V2.0 升级前请备份数据库。已有演示库仅需增量建表，启用混合检索的环境还要补建词项索引。详见[升级步骤](docs/operations.md)。

## 快速启动

在 Windows 准备 Docker Desktop（Linux 容器）、JDK 17、Maven 3.9 和 PowerShell。首次构建需要网络。

```powershell
git clone https://github.com/zhoujiamin-dev/equipment-maintenance-system.git
Set-Location equipment-maintenance-system
.\scripts\start.ps1
docker compose ps
Invoke-RestMethod http://localhost:8080/health
```

已有 V2.5 源码时，从仓库根目录执行 `.\scripts\start.ps1`。等待六个服务健康后打开 [本机工作台](http://localhost:5173)。

|角色|账号|密码|可演示内容|
|---|---|---|---|
|维修员|`worker`|`worker123456`|诊断、确认、报修和维修流转|
|管理员|`admin`|`admin123456`|库存维护、维修反馈核验与撤销|
|只读用户|`viewer`|`viewer123456`|设备、历史与库存查询，验证写入限制|

以上是公开的本地演示凭据，只适用于隔离演示环境。完整初始化只在空白卷执行，启动脚本会为已有 V2 演示库补建两张表。已有数据请先看[数据库升级与故障排查](docs/operations.md)，不要重放原始 SQL。

脚本在缺少 `.env` 时生成独立随机的服务凭据。默认无模型配置时，诊断使用本地 BM25 与原文摘录。设置 BGE 服务并建立索引后可启用混合检索。配置 `DEEPSEEK_API_KEY` 会将诊断所需的部分文本发送给外部模型并可能产生费用。当前终端环境变量优先于 `.env`，请只使用演示数据。

## 演示流程

1. 使用 `worker` 登录，进入「智能诊断」，选择「主轴电机 · EM-V2-M」。
2. 输入“设备异常振动并伴随温度升高”，收到追问后补充“电机负载运行持续30分钟”。
3. 展开设备档案、历史和库存，检查报告里的可能原因、风险提示、资料版本及引用原文。
4. 生成工单草稿，核对设备、描述与依据。先取消一次，验证列表没有新增。重新申请并确认后，点击工单编号查看详情。
5. 在「工单管理」中开始维修，填写处理结果后完成。存在多张未结单时，系统按全部未结单汇总设备状态。
6. 已完成的工单可以提交维修反馈。由另一位管理员核验，下一次同设备诊断可引用经验。撤销后重新诊断，确认该经验不再显示。
7. 试问“先查设备档案和维修历史，如果发现滤网故障才查库存”，对照计划和实际调用。
8. 换用 `viewer` 检查只读权限。发生网络中断时，先恢复会话并核对工单列表。

## 系统怎样工作

```mermaid
flowchart LR
    UI[Vue 3 工作台] <-->|REST / SSE| J[Spring Boot]
    J --> DB[(MySQL)]
    J --> R[(Redis)]
    J <-->|HTTP / SSE| A[FastAPI + LangGraph]
    A -->|MCP 工具| J
    A --> K[BM25 + BGE + RRF + 精排]
    K --> PG[(PostgreSQL + pgvector)]
    A -->|会话检查点| PG
    A -.->|只读步骤排序和候选原因选择| L[DeepSeek]
```

|模块|职责与代码|
|---|---|
|业务服务|[Spring Boot](backend/equipment-server/src/main/java/com/equipment) 负责 JWT、角色权限、工单事务、版本冲突和 MCP 授权。Redis 加速设备读取，MySQL 唯一键约束重复建单。|
|诊断流程|[LangGraph 工作流](agent/workflow.py) 按问题选择工具、追问和恢复会话。[执行控制](agent/harness.py) 限制步骤、时间、工具和模型预算。|
|知识检索|[检索模块](agent/retrieval.py) 融合关键词与向量候选，精排后最多引用三条。模型只从已有依据中选择原因，证据不足时拒答。|
|人工确认|[Vue 诊断页](frontend/equipment-maintenance-web/src/views/DiagnosisView.vue) 展示授权前的草稿。Java 再检查用户、设备、会话、摘要与有效期，事务内消费确认记录。|

更多细节见[系统架构、工作流、时序与 ER 图](docs/architecture-v2.md)和[版本差异](docs/feature-gap-analysis.md)。

## 测试与评测

开发环境另需 Python 3.12 和 Node.js。以下脚本运行 Java 测试、Python 测试、前端构建及合成流程回归。

```powershell
.\scripts\test.ps1
.\scripts\evaluate.ps1
```

- 同键建单在单机隔离环境执行 11 轮，每轮 24 个请求，均只生成一张同键工单。另一个独立故障可单独建单。
- V2.5 另有 300 个合成对话。首次通过 289 个，改进排序后复测通过 299 个。剩下的 S247 未在前三个原因中列出固定螺栓松动。两轮均使用模拟业务工具、本地 BM25，未调用大模型。详见[明细](evaluation/v25/validation/summary.json)。
- V2.0 的 300 行合成回归覆盖 15 种故障与 20 种交互条件。严格判定通过 255 行，另外 45 行在拒答前跳过了样本预期的业务工具调用。
- 15 个单轮问题分别跑过直接生成、V1 RAG、V2 混检与完整 Agent，共 60 次真实调用。RAGAS 抽取其中三题评分。样本规模有限，不能推断生产准确率。

[复现实验与原始结果](docs/evaluation.md) · [浏览器联调与排错](docs/operations.md) · [验收清单](docs/acceptance-checklist.md) · [开发进度](docs/upgrade-progress.md) · [协作规则](AGENTS.md)

本项目用于本地工程演示。示例知识库只有三篇资料，建议须现场核实。高风险操作应由具备资质的人员处理。
