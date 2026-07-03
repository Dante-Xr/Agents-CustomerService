# Phase 36：RAG Retrieval Adapter 预留

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M11 - RAG adapter 预留接口

## 本阶段目标

本阶段为未来引入 LlamaIndex、Haystack 或其他检索框架预留统一 adapter 边界。

当前不迁移到向量数据库，不引入 LlamaIndex/Haystack 依赖，也不改变现有本地知识库和宿主站知识库能力。

## 本次完成内容

- 新增 [retrieval.py](../../../src/customer_service/knowledge/retrieval.py)。
- 定义 `RetrievalQuery`。
- 定义 `RetrievalResult`。
- 定义 `RetrievalAdapter` 协议。
- 新增 `LocalKnowledgeRetrievalAdapter`，桥接当前 `KnowledgeService`。
- 新增测试确认 `pyproject.toml` 没有引入 LlamaIndex/Haystack。
- 同步 `learning-code/` 学习镜像。

## 为什么要先定义 retrieval 边界

RAG 的实现通常会变化：

- 初期：关键词检索。
- 中期：向量检索。
- 后期：混合检索、重排、权限过滤、来源引用。

如果 Agent 直接依赖某个框架，后续替换成本高。统一 adapter 后，Agent 只关心：

```python
results = adapter.retrieve(query)
```

底层可以是：

- 本地知识库。
- 宿主站知识库 API。
- LlamaIndex。
- Haystack。
- 自建向量数据库。

## 统一结果结构

`RetrievalResult` 包含：

- `source_id`
- `source_type`
- `title`
- `content`
- `score`
- `metadata`

这些字段能支持：

- 回复时引用来源。
- 调试召回结果。
- 过滤不同知识来源。
- 后续把检索内容传给 LLM。

## 本地知识库 adapter

`LocalKnowledgeRetrievalAdapter` 把当前 `KnowledgeService.search()` 结果转换为统一结构。

这样现有代码不需要立即改成向量检索，也能先拥有 RAG adapter 边界。

## 调试命令

```powershell
python -m pytest -q tests/test_retrieval_ports.py
```

## 后续演进

未来真正接入 LlamaIndex 或 Haystack 时，需要新增：

- 向量索引构建。
- 文档切分策略。
- metadata 权限过滤。
- tenant 隔离。
- rerank。
- 来源引用。
- 检索失败降级。

关键原则：先保持 `RetrievalQuery` / `RetrievalResult` 稳定，再替换底层检索实现。
