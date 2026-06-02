# 阶段 5 学习记录：本地知识库

- 版本：v0.1.0
- 开发日期：2026-05-26
- 关联任务：阶段 5 - 本地知识库

## 本阶段目标

实现服务自身知识库的基础能力，包括知识条目创建、编辑、发布、归档、tenant 隔离和关键词检索。

这一阶段的目标是让客服服务不再只依赖规则和模型，而是具备可维护、可发布、可查询的业务知识层。

## 本次完成内容

- 新增 `src/customer_service/knowledge/models.py`。
- 新增 `src/customer_service/knowledge/repository.py`。
- 新增 `src/customer_service/knowledge/service.py`。
- 新增 `src/customer_service/api/admin_knowledge.py` 管理 API 骨架。
- 新增 `tests/test_local_knowledge.py`。
- 同步新增 `learning-code/customer_service/knowledge/` 学习镜像。

## 涉及文件

- [src/customer_service/knowledge/models.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/knowledge/models.py)
- [src/customer_service/knowledge/repository.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/knowledge/repository.py)
- [src/customer_service/knowledge/service.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/knowledge/service.py)
- [src/customer_service/api/admin_knowledge.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/admin_knowledge.py)
- [tests/test_local_knowledge.py](D:/coding/codex-project/Agents/CustomerService/tests/test_local_knowledge.py)
- [learning-code/customer_service/knowledge/](D:/coding/codex-project/Agents/CustomerService/learning-code/customer_service/knowledge)

## Python 知识点

### 1. `StrEnum`

`KnowledgeStatus` 使用 `StrEnum`：

```python
class KnowledgeStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"
```

它既像枚举，又能以字符串形式序列化到 JSON，适合 API 响应。

### 2. `Protocol`

`KnowledgeRepository` 使用 `Protocol` 定义仓库接口。只要对象实现了 `save`、`get`、`list_by_tenant`，就可以被 `KnowledgeService` 使用。

这让测试能用内存仓库，未来生产可替换成数据库仓库。

### 3. `model_copy(update=...)`

Pydantic 模型的 `model_copy(update=...)` 可以创建更新后的新对象，避免直接修改原对象，更利于测试和审计记录。

## 知识库架构知识点

### 1. models / repository / service 分层

- `models.py`：定义数据结构和状态流转。
- `repository.py`：定义数据存取方式。
- `service.py`：定义业务规则。
- `api/admin_knowledge.py`：定义 HTTP 接口。

这样能避免 API 层直接操作存储，也方便后续替换数据库。

### 2. tenant 隔离

知识库条目使用 `(tenant_id, entry_id)` 作为 key。

这样不同独立站的数据不会互相覆盖，也不会互相检索。

### 3. 发布状态控制

只有 `PUBLISHED` 状态的知识才会进入聊天检索。

- `DRAFT`：草稿，不可检索。
- `PUBLISHED`：已发布，可检索。
- `ARCHIVED`：已归档，不可检索。

## 检索规则

当前版本使用简单关键词检索，不使用向量数据库。

检索范围：

- 标题
- 正文
- 标签

多关键词查询至少命中 2 个词，避免因为单字命中导致误召回。

## LangChain 关联知识点

本阶段还没有直接调用 LangChain，但知识库检索结果会在后续 Chat API 阶段进入 prompt。

后续流程大致是：

```text
用户问题 -> 规则引擎 -> 模板系统 -> 知识库检索 -> LangChain ChatModel
```

本地知识库返回的 `KnowledgeEntry` 会被转成上下文片段，交给 LLM 生成更准确的客服回答。

## 调试命令

```powershell
python -m pytest -q tests/test_local_knowledge.py
python -c "from src.customer_service.knowledge.repository import InMemoryKnowledgeRepository; from src.customer_service.knowledge.service import KnowledgeService; s=KnowledgeService(InMemoryKnowledgeRepository()); e=s.create_entry(tenant_id='t1', title='退货政策', content='7天内可退货', tags=['售后']); s.publish_entry(tenant_id='t1', entry_id=e.id); print(s.search(tenant_id='t1', query='退货'))"
```

## 常见错误

### 1. 检索不到知识

检查：

- 知识是否已经发布。
- tenant_id 是否一致。
- query 是否能命中标题、正文或标签。
- 条目是否已归档。

### 2. tenant 之间串数据

检查 repository 是否使用 `(tenant_id, entry_id)` 作为 key，service 查询时是否调用 `list_by_tenant(tenant_id)`。

### 3. 检索误召回

先写一个具体测试，例如“退货 7 天不应召回物流时效”，再调整关键词拆分和最低命中分数。

## 排查思路

当检索结果不对时，按这个顺序看：

1. 条目是否已发布。
2. tenant 是否匹配。
3. query 是否真的包含关键词。
4. 是否被归档。

## 验收结果

本阶段完成了本地知识库的增删改查、发布控制和基础检索，为后续宿主站知识库接入和 Chat API 检索链路打下了基础。
