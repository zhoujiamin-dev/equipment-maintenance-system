# 评测记录 · 2026-12-18

## 本地行为回归

从仓库根目录运行 `python -m evaluation.run`。固化输入为 [cases.jsonl](../evaluation/cases.jsonl)，生成器 generate.py 使用 15 种设备故障和 20 种交互条件做两两覆盖。每个故障对应不同证据点，交互条件改变追问、意图、工具故障、授权、确认或拒答断言。全部为合成样本，真实业务样本 0、独立人工标注样本 0。300 行高度相关，独立故障只有 15 种，不宜外推。不要将样本行数等同于真实案例数。

运行真实 StateGraph、内存检查点、三篇本地资料和 BM25，业务工具与草稿服务为测试替身，禁用模型。首次 [明细](../evaluation/before-raw.jsonl) 和 [汇总](../evaluation/before-summary.json) 显示 221/300。75 条因摘录按文档顺序截断，参考原因被截掉，另 4 条工况不完整却跳过追问。改为按与故障描述重合的词对排序，同时要求时间与工况。未改样本。

第二次 [明细](../evaluation/raw.jsonl) 和 [汇总](../evaluation/summary.json) 为 270/300。30 次库外或无关请求先追问，预期是拒答，仍记失败。下一步应在追问前识别领域边界。225 个有资料要求的用例，返回最多三篇，唯一目标文档全部排在第一。资料仅三篇，Recall@5 和 MRR 缺乏区分度。工具成功率含主动注入的故障。原文包含率只能验证摘录，无法衡量对实际故障的忠实度。延迟是本地纯流程时间。

## 连接实验与限制

在有独立演示库、已构建的 V1 与 V2 索引、模型和配置的环境安装 evaluation/requirements.txt。设置 LAB_DISPOSABLE=yes、LAB_URL、LAB_TOKEN、DEVICE_电机、DEVICE_水泵、DEVICE_轴承、BGE_URL、KNOWLEDGE_URL 和 DEEPSEEK_API_KEY。运行 `python -m evaluation.compare` 仅比较四种架构都支持的单轮问题。连接实验会写 V1 分析表并调用付费模型。输出 connected.local.jsonl 默认禁止覆盖或提交。仅在确认合成数据可传给评测提供商时使用 --judge（OPENAI_API_KEY、JUDGE_MODEL）或 --trace（LANGSMITH_TRACING=true、LANGSMITH_API_KEY）。

真实四组对照、RAGAS 忠实度与相关性、LangSmith 远端追踪和模型 Token 对比均未执行。不可用值留空。直接模型没有检索依据，不比较检索指标。只比较同问题、同模型且各组成功的交集，同时独立报告失败分母。V1 无 usage，不能算 Token 改善。

## 维修历史压力测试

[优化前](bench-v1.json) 和 [优化后](bench-v2.json) 来自本机独立 MySQL 8.0.46，Java 17。原脚本 3 行加 10000 行已完成工单，设备号 3 到 102 循环，每行标题 sample。新增 ix_history 前后同为 4 并发、20 次预热和 100 计量请求。脚本 scripts/bench.py 读取 LAB_PORT、LAB_USER、LAB_PASSWORD、LAB_DATABASE、LAB_URL、LAB_TOKEN。禁止共用数据库，Com_select 为全实例计数。P95 从 32.304 到 22.608 ms，吞吐从 153.04 到 234.71 请求/秒，查询均为 400，非缓存接口命中率为空。只测单次本地历史接口，未证明整体性能目标。
