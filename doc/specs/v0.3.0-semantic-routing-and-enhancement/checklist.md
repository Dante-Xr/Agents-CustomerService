# CustomerService v0.3.0 语义路由与增强检查清单

## 语义路由检查
- [ ] `sentence-transformers` 已安装
- [ ] `SemanticIntentRouter` 实现完成
- [ ] routes_config.yaml 已定义
- [ ] 意图识别准确率 >= 85%
- [ ] 延迟 < 50ms（P95）
- [ ] Shadow mode 测试通过

## 混合检索检查
- [ ] `sqlite-vec` 已安装
- [ ] `rank-bm25` 已安装
- [ ] `HybridKnowledgeRetriever` 实现完成
- [ ] BM25 检索工作正常
- [ ] Vector 检索工作正常
- [ ] RRF 融合逻辑正确
- [ ] Reranking 生效
- [ ] Recall@10 >= 85%

## 向量数据库检查
- [ ] sqlite-vec 扩展加载成功
- [ ] 向量索引构建完成
- [ ] 向量查询正确
- [ ] 性能满足要求

## 集成检查
- [ ] CustomerAgent 集成语义路由
- [ ] CustomerAgent 集成混合检索
- [ ] Pipeline 流程正确
- [ ] 所有测试通过（186+ passed）

## 性能检查
- [ ] P95 延迟增加 < 100ms
- [ ] 内存增加 < 1GB
- [ ] 磁盘占用可接受

## 质量检查
- [ ] 意图识别准确率 >= 85%
- [ ] 知识库召回率 >= 85%
- [ ] 回复质量无下降
- [ ] 用户满意度无下降

## 文档检查
- [ ] README.md 更新
- [ ] learning-notes/phase-41 完成
- [ ] 教学代码同步

## 发布检查
- [ ] Tag v0.3.0 已创建
- [ ] CHANGELOG.md 已更新
