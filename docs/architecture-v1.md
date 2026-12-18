# V1 源码基线 · 5a44c7e

本地 main 与 origin/main 的本地引用一致。远端查询连接重置，未据此断言远端最新状态。后端目录 backend/equipment-server，Java 包 com.equipment。前端目录 frontend/equipment-maintenance-web。

- Vue Router 以 localStorage token 做导航检查。LoginView、EquipmentView、WorkOrderView、AiAnalysisView 通过 utils/request.ts 的 Axios 向 localhost:8080 发请求，超时 10 秒。分析页调用 /rag/analyze，成功后按 analysisId 建单。无流式会话。
- Spring Boot 3.5.5 / Java 17 / MyBatis-Plus 3.5.12。AuthService 用 BCrypt，JwtUtil 用 jjwt 0.12.6。WebConfig 排除登录，JwtInterceptor 查用户与角色，仅设备删除明确限制 ADMIN。依赖 security-crypto，无完整 Security 过滤链。
- equipment_db.sql 包含 equipment、work_order、ai_analysis、sys_user、sys_role、sys_user_role 和样例。原始脚本含 DROP，禁止在存量库执行。WorkOrderService.add 先数未结束单再插入，有竞争窗口。开始与完成使用事务，通用 update 可绕过流转。AiAnalysisService 负责分析关联。
- EquipmentService 缓存 equipment:{id}，固定十分钟。工单联动在提交前删缓存，Redis 故障可中断业务。
- KnowledgeVectorService 读取 resources/knowledge 三份中文资料，向外部 /embed 请求向量后全表清空 knowledge_chunk 再导入。仓库缺少该表初始化和模型服务。RagRetrievalService 按文本检测设备类型，余弦阈值 0.60。RagAnalysisService 取三条，RestTemplate 同步请求 DeepSeek 并写 ai_analysis。/ai/analyze 另有直接模型入口。仓库外同机 embedding-service/app.py 指向 BAAI/bge-small-zh-v1.5，不能据此认定已部署。未找到精排、BM25 或 SSE。
- 后端 Compose 编排 MySQL 8、Redis 7、pgvector pg16、预构建 jar，依赖宿主机 8001。无前端和 Agent 容器。README 为功能说明，未见 src/test 或前端测试脚本。构建结果见进度表。
