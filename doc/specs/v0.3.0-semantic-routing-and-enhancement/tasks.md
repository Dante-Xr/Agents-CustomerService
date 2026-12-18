# CustomerService v0.3.0 语义路由与增强任务清单

## 里程碑 M1：语义路由 PoC（Day 1-2，2 天）

- [ ] 安装 `sentence-transformers>=3.0.0`
- [ ] 创建 `src/customer_service/routers/semantic.py`
- [ ] 实现 `SemanticIntentRouter` 类
- [ ] 定义 `semantic_routes.yaml`
- [ ] 编写单元测试
- [ ] Shadow mode 验证准确率
- [ ] 准确率 >= 85% 验证通过

## 里程碑 M2：混合检索实现（Day 3-5，3 天）

- [ ] 安装依赖（sqlite-vec、rank-bm25、jieba）
- [ ] 创建 `src/customer_service/knowledge/hybrid_retrieval.py`
- [ ] 实现 `BM25Retriever`
- [ ] 实现 `SqliteVecRetriever`
- [ ] 实现 `HybridKnowledgeRetriever`
- [ ] 实现 RRF 融合算法
- [ ] 实现 Reranking（可选）
- [ ] 构建向量索引
- [ ] 测试混合检索效果

## 里程碑 M3：集成到 CustomerAgent（Day 6-7，2 天）

- [ ] 更新 `CustomerAgent` 集成语义路由
- [ ] 更新 `CustomerAgent` 集成混合检索
- [ ] 更新配置模型
- [ ] 更新 Factory
- [ ] 更新测试
- [ ] 全量测试通过（186+ passed）

## 里程碑 M4：A/B 测试和优化（Day 8-10，3 天）

- [ ] 部署 A/B 测试（10% 流量）
- [ ] 收集准确率数据
- [ ] 收集延迟数据
- [ ] 优化 threshold 和参数
- [ ] 扩大到 50% 流量
- [ ] 100% 切换

## 里程碑 M5：文档和发布（Day 11-12，2 天）

- [ ] 更新 README.md
- [ ] 编写 learning-notes/phase-41
- [ ] 同步教学代码
- [ ] 打 tag v0.3.0

**总工期**：12 天（2.5 周）
