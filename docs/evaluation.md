# 评测记录 · 2026-12-22

## V2.5 对话评测

执行 `.\scripts\evaluate.ps1` 先跑历史集，再跑新集。也可以单独执行 `python -m evaluation.validate25`。命令完成表示计分完成，通过数量和失败项以输出为准。只覆盖 evaluation/v25 下的 regression 和 validation 结果，保留原版及新集首轮。Windows 本次使用仓库 .venv、真实 LangGraph、内存检查点、三篇本地资料与 BM25，业务工具和草稿服务使用替身，未连大模型或远程跟踪。

[新样本](../evaluation/v25/scenarios.jsonl) 在 413616d 冻结，300 个不同输入对话，无与旧集完全相同的对话。均为合成数据，由开发时编写的规则和参考词标注，无独立维修专家复核。多条问题共享设备类别和参考资料。复测已使用首轮反馈，不可当作盲测或线上准确率。

[执行器](../evaluation/validate25.py) 按 mode 映射预期行为，source 指定参考文档，candidate 为前三条原因应覆盖的关键词，turns 和 actions 记录问题及确认流程。I、H、P、O、C 分别表示设备、维修历史、库存、工单详情及建单，短横线表示不得调用工具。严格序列按 tools 核对。工具集合之外一律禁止，类型冲突和无证据问题允许省略历史、库存，另以严格序列统计。仅 confirm 可写一次。模拟记录为轴承磨损且已完成更换，库存 4，工单 123，确认返回 456。所有适用断言均通过才计完成。首轮已记录严格序列，复测另列必需和禁止工具断言。

|指标|首轮|排序调整后|
|---|---|---|
|完成|289/300|299/300|
|拒答且无草稿和写入|40/40|40/40|
|严格工具序列|300/300|300/300|
|引用编号有效且原文包含对应原因|170/170|170/170|
|候选关键词覆盖|159/170|169/170|
|按历史内容决定是否查库存|20/20|20/20|
|故障注入后明确降级|30/30|30/30|

- [首轮汇总](../evaluation/v25/first/summary.json) · [原始输出](../evaluation/v25/first/raw.jsonl) · [11 个失败样本](../evaluation/v25/first/failures.jsonl)
- [复测汇总](../evaluation/v25/validation/summary.json) · [原始输出](../evaluation/v25/validation/raw.jsonl) · [剩余失败](../evaluation/v25/validation/failures.jsonl)

首轮排序中设备类型和运行状态挤占了故障信号。统一温升、发热和震动的表达，优先比较故障信号，再比较其余词对，先排序再截断。S247 提到支座振动，系统列出联轴器、轴承和过载，遗漏固定螺栓松动。仅凭这句话无法确认真实根因。保留失败，不改答案。

复测中命中目标 170/170，MRR 1.0，三篇资料下 Recall@5 区分度有限。模拟工具 710 次中主动注入失败 30 次。P50/P95/P99 为 11.493、23.451、28.293 毫秒，只计本地流程。模型 Token、相关性与忠实度均未测。旧样本另见[回归汇总](../evaluation/v25/regression/summary.json)及[明细](../evaluation/v25/regression/raw.jsonl)，行为 300/300、严格 255/300，保留历史评分。

## V2.0 归档 · 2026-12-18

## 本地行为回归

从仓库根目录运行 `python -m evaluation.run`。固化输入为 [cases.jsonl](../evaluation/cases.jsonl)，生成器 generate.py 使用 15 种设备故障和 20 种交互条件做两两覆盖。每个故障对应不同证据点，交互条件改变追问、意图、工具故障、授权、确认或拒答断言。全部为合成样本，真实业务样本 0、独立人工标注样本 0。300 行高度相关，独立故障只有 15 种，不宜外推。不要将样本行数等同于真实案例数。

运行真实 StateGraph、内存检查点、三篇本地资料和 BM25，业务工具与草稿服务为测试替身，禁用模型。首次 [明细](../evaluation/before-raw.jsonl) 和 [汇总](../evaluation/before-summary.json) 显示 221/300。75 条因摘录按文档顺序截断，参考原因被截掉，另 4 条工况不完整却跳过追问。改为按与故障描述重合的词对排序，同时要求时间与工况。未改样本。

第二次 [明细](../evaluation/second-raw.jsonl) 和 [汇总](../evaluation/second-summary.json) 为 270/300。30 次库外或无关请求先追问，预期是拒答，仍记失败。225 个有资料要求的用例，返回最多三篇，唯一目标文档全部排在第一。资料仅三篇，Recall@5 和 MRR 缺乏区分度。工具成功率含主动注入的故障。原文包含率只能验证摘录，无法衡量对实际故障的忠实度。延迟是本地纯流程时间。

第三次 [明细](../evaluation/raw.jsonl) 和 [汇总](../evaluation/summary.json) 使用相同样本。库外、无关或明显注入的请求在读取业务记录前终止。行为通过 300/300，工具序列与综合通过均为 255/300，模拟工具成功率 94.23%。45 条提前拒答少调用了预期的工具。为了保护业务信息，保留提前拒答并记录严格评分下降。规则只覆盖已知表达，不能视为通用攻击防护。下一轮需要独立标注新数据，区分必需、允许和禁止调用的工具，旧集继续保留。

## 连接实验与限制

在有独立演示库、已构建的 V1 与 V2 索引、模型和配置的环境安装 evaluation/requirements.txt。设置 LAB_DISPOSABLE=yes、LAB_URL、LAB_TOKEN、DEVICE_电机、DEVICE_水泵、DEVICE_轴承、BGE_URL、KNOWLEDGE_URL 和 DEEPSEEK_API_KEY。运行 `python -m evaluation.compare` 仅比较四种架构都支持的单轮问题。连接实验会写 V1 分析表并调用付费模型。输出 connected.local.jsonl 默认禁止覆盖或提交。仅在确认合成数据可传给评测提供商时使用 --judge（OPENAI_API_KEY、JUDGE_MODEL）或 --trace（LANGSMITH_TRACING=true、LANGSMITH_API_KEY）。

### 实际运行

2026-12-18，Docker 隔离库，V1 knowledge_chunk 重建 15 片段，V2 三篇资料，BGE-small-zh-v1.5 与 bge-reranker-base 在宿主机运行。使用 deepseek-v4-flash 和合成电机、水泵、轴承单轮问题。第一批指定 --ids 01-single 06-single 11-single，第二批其余 12 题。每题按下表顺序串行执行，各组各 15 次，60 次均返回。模型回答仅用于评测，不可直接作为现场维修指导。

[四组原始输出](../evaluation/connected-demo.jsonl) · [RAGAS 逐项得分](../evaluation/ragas-demo.jsonl) · [汇总](../evaluation/connected-summary.json)

|方式|P50 / P95 / P99 毫秒|平均模型 Token|相关性 3 题|忠实度 3 题|
|---|---|---|---|---|
|直接生成|5858 / 7600 / 7600|缺失|0.8266|无上下文|
|V1 RAG|3789 / 9641 / 9641|缺失|0.8167|0.8032|
|V2 混检|1186 / 1886 / 1886|159.40|0.6048|0.8519|
|V2 完整图|1320 / 3703 / 3703|161.27|0.6099|0.9444|

V1 通过 Java HTTP 并写分析表，混检直接调用 Python report，完整图经过 Java SSE 和 MCP。V2 只让模型选原因序号，输出较短。延迟包含各自的链路成本，不可把差距归因到单一模型或检索算法。最近秩分位数下 15 条的 P95、P99 都是最大值。无 V1 usage，不能给出 Token 降幅。接口返回成功不能代替诊断正确。

RAGAS 0.4.4 第一次固定抽取三类各一题，DeepSeek 同模型担任裁判，相关性用本地 BGE 对比反推的问题。完整图只取原因和步骤参与打分，相关性低于直接生成。摘录缺少现场条件、通用步骤偏多可能影响相关性。可在新验证集测试按工况筛选排查步骤。裁判与生成器同源，样本小，未做专家盲审。未将 1 减忠实度当作无依据回答率。LangSmith 缺少密钥，未验证云端追踪。

以下命令在项目根目录运行。第一行仅重算统计，第二行需显式配置 LAB_DISPOSABLE=yes、BGE_URL、DEEPSEEK_API_KEY，会产生模型费用，输出文件须未存在。

```powershell
python -m evaluation.summarize evaluation/connected-demo.jsonl evaluation/ragas-demo.jsonl
python -m evaluation.judge evaluation/connected-demo.jsonl evaluation/rescore.local.jsonl --ids 01-single 06-single 11-single
```

## 维修历史压力测试

[优化前](bench-v1.json) 和 [优化后](bench-v2.json) 来自本机独立 MySQL 8.0.46，Java 17。原脚本 3 行加 10000 行已完成工单，设备号 3 到 102 循环，每行标题 sample。新增 ix_history 前后同为 4 并发、20 次预热和 100 计量请求。脚本 scripts/bench.py 读取 LAB_PORT、LAB_USER、LAB_PASSWORD、LAB_DATABASE、LAB_URL、LAB_TOKEN。禁止共用数据库，Com_select 为全实例计数。P95 从 32.304 到 22.608 ms，吞吐从 153.04 到 234.71 请求/秒，查询均为 400，非缓存接口命中率为空。只测单次本地历史接口，未证明整体性能目标。

## 缓存与建单

单独启动 Compose 测试库，设置 LAB_DISPOSABLE=yes 后执行 `python -m scripts.cache_bench`。对同一个主轴电机 GET /equipment/{id}，4 并发，20 预热后 100 计量请求。Redis INFO stats 增量 100 次命中、0 次未命中，P95 16.549 ms、307.75 请求/秒。[原始样本](cache-v2.json)。Redis 计数是实例级，仅在无其他访问时有效。没有证据将该热读命中率推广到列表、冷读或生产环境。

同键建单在 Redis 在线 10 轮、暂停 1 轮各 24 次，8 并发，同键均返回同一 ID。SQL 核对每轮同键和独立故障各一行，11 个同键批次额外订单数为 0。单机测试范围，未覆盖跨实例或长时故障。具体步骤和设备状态见[进度](upgrade-progress.md)。
