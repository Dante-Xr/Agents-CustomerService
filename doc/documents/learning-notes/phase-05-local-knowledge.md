# 阶段 5 学习记录：本地知识库

版本：v0.1.0  
开发日期：2026-05-26  
关联任务：阶段 5 - 本地知识库

## 本阶段目标

本阶段实现服务自身知识库的基础能力，包括知识条目创建、编辑、发布、归档、tenant 隔离和关键词检索。

完成内容：

- 新增 `src/customer_service/knowledge/models.py`。
- 新增 `src/customer_service/knowledge/repository.py`。
- 新增 `src/customer_service/knowledge/service.py`。
- 新增 `src/customer_service/api/admin_knowledge.py` 管理 API 骨架。
- 新增 `tests/test_local_knowledge.py`。
- 同步新增 `learning-code/customer_service/knowledge/` 学习镜像。

## Python 知识点

### 1. `StrEnum`

`KnowledgeStatus` 使用 `StrEnum`：

```python
class KnowledgeStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"
```

它既是枚举，又能以字符串形式序列化到 JSON，适合 API 响应。

### 2. `Protocol`

`KnowledgeRepository` 使用 `Protocol` 定义仓库接口。只要一个对象实现了 `save`、`get`、`list_by_tenant`，就可以被 `KnowledgeService` 使用。

这让测试可以用内存仓库，未来生产可以换成数据库仓库。

### 3. `model_copy(update=...)`

Pydantic 模型的 `model_copy(update=...)` 可以创建一个更新后的新对象，避免直接修改原对象。

这种写法更容易测试，也方便未来做审计日志和版本记录。

## 架构知识点

### 1. models / repository / service 分层

- `models.py`：定义数据结构和状态流转。
- `repository.py`：定义数据存取方式。
- `service.py`：定义业务规则。
- `api/admin_knowledge.py`：定义 HTTP 接口。

这种分层可以避免 API 层直接操作存储，也方便后续替换数据库。

### 2. tenant 隔离

内存仓库使用 `(tenant_id, entry_id)` 作为 key。

这样不同独立站或店铺的数据不会互相覆盖，也不会互相检索。

### 3. 发布状态控制

只有 `PUBLISHED` 状态的知识会进入聊天检索。

- `DRAFT`：草稿，不可检索。
- `PUBLISHED`：已发布，可检索。
- `ARCHIVED`：已归档，不可检索。

## 检索规则

当前版本使用简单关键词检索，不使用向量数据库。

检索范围：

- 标题
- 正文
- 标签

多关键词查询至少命中 2 个词，避免因为单字命中导致误召回。例如查询 `退货 7 天` 时，不应仅因为物流条目含有 `天` 就返回物流条目。

## LangChain 关联知识点

本阶段还没有直接调用 LangChain，但知识库检索结果会在后续 Chat API 阶段进入 prompt。

后续流程大致是：

```text
用户问题 -> 规则引擎 -> 模板系统 -> 知识库检索 -> LangChain ChatModel
```

本地知识库返回的 `KnowledgeEntry` 会被转成上下文片段，交给 LLM 生成更准确的客服回复。

## 调试命令

### 运行本地知识库测试

```bash
python -m pytest -q tests/test_local_knowledge.py
```

### 手动创建和检索知识

```bash
python -c "from src.customer_service.knowledge.repository import InMemoryKnowledgeRepository; from src.customer_service.knowledge.service import KnowledgeService; s=KnowledgeService(InMemoryKnowledgeRepository()); e=s.create_entry(tenant_id='t1', title='退货政策', content='7天内可退货', tags=['售后']); s.publish_entry(tenant_id='t1', entry_id=e.id); print(s.search(tenant_id='t1', query='退货'))"
```

## 常见错误与排查

### 1. 检索不到知识

检查：

- 知识是否已经发布。
- tenant_id 是否一致。
- query 是否能命中标题、正文或标签。
- 条目是否被归档。

### 2. tenant 之间串数据

检查 repository 是否使用 `(tenant_id, entry_id)` 作为 key，service 查询时是否调用 `list_by_tenant(tenant_id)`。

### 3. 检索误召回

先写一个具体测试，例如“退货 7 天不应召回物流时效”，再调整关键词拆分和最低命中分数。

## 日志样例

后续接入日志后，可以记录：

```text
INFO knowledge created tenant=tenant-a entry_id=xxx status=draft
INFO knowledge published tenant=tenant-a entry_id=xxx
INFO knowledge search tenant=tenant-a query="退货 7 天" results=1
```