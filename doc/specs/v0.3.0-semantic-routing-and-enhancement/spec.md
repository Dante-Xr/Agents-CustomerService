# CustomerService v0.3.0 语义路由与增强规格说明

## 关联文档
- [v0.3.0 开发计划](../../plans/CustomerService-v0.3.0-semantic-routing-and-enhancement-plan.md)
- [v0.3.0 任务清单](./tasks.md)
- [v0.3.0 检查清单](./checklist.md)

## 1. 目标和边界

v0.3.0 引入语义路由和混合检索能力，从"LLM 调用优化"升级到"智能路由决策"。

**核心目标**：
- 引入 Semantic Router（语义意图识别）
- 实现混合检索（BM25 + Vector）
- 提升意图识别准确率（>= 85%）
- 提升知识库召回率（>= 85%）
- 标志 LLM 层架构升级完成

**边界说明**：
- ✅ 引入语义路由（替代关键词规则）
- ✅ 引入向量检索（sqlite-vec）
- ✅ 实现混合检索和 Reranking
- ❌ 不引入完整 LlamaIndex/Haystack
- ❌ 不引入 LangGraph（留到 v0.4.x）

## 2. 架构设计

### 2.1 语义路由层

```python
from sentence_transformers import SentenceTransformer

class SemanticIntentRouter:
    """语义意图识别路由器"""
    
    def __init__(self, routes_config: dict):
        self.encoder = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
        self.routes = self._build_routes(routes_config)
    
    def route(self, query: str) -> tuple[str, float]:
        """返回意图和置信度"""
        query_embedding = self.encoder.encode(query)
        
        best_intent = None
        best_score = 0.0
        
        for intent, prototype in self.routes.items():
            score = cosine_similarity(query_embedding, prototype)
            if score > best_score:
                best_score = score
                best_intent = intent
        
        return best_intent, best_score
```

### 2.2 混合检索架构

```
Query
  ├─ BM25 Retrieval（关键词匹配）
  │   → Top-10 candidates
  │
  ├─ Vector Retrieval（语义相似度）
  │   → Top-10 candidates
  │
  └─ Merge（RRF - Reciprocal Rank Fusion）
       → Top-20 candidates
       │
       ▼
     Reranking（Cross-Encoder）
       → Top-5 final results
```

### 2.3 配置结构

```yaml
# 语义路由配置
routing:
  semantic:
    enabled: false  # 默认关闭
    encoder: "paraphrase-multilingual-MiniLM-L12-v2"
    threshold: 0.7
    routes_config: "config/semantic_routes.yaml"

# 混合检索配置
knowledge:
  retrieval:
    mode: "keyword"  # keyword | hybrid
    
    hybrid:
      bm25_weight: 0.5
      vector_weight: 0.5
      rerank: true
      top_k: 5
    
    vector:
      db: "sqlite-vec"
      embedding_model: "paraphrase-multilingual-MiniLM-L12-v2"
```

## 3. 核心组件

### 3.1 语义路由

**semantic_routes.yaml**：
```yaml
routes:
  - name: "simple_faq"
    utterances:
      - "退货流程"
      - "发货时间"
      - "运费多少"
    model: "claude-haiku"  # 简单问题用便宜模型
  
  - name: "complex_issue"
    utterances:
      - "投诉商家欺诈"
      - "要求法律赔偿"
    model: "gpt-4"  # 复杂问题用强模型
```

### 3.2 混合检索

```python
class HybridKnowledgeRetriever:
    """混合检索引擎"""
    
    def __init__(
        self,
        bm25_retriever,
        vector_retriever,
        reranker,
        bm25_weight: float = 0.5,
    ):
        self.bm25 = bm25_retriever
        self.vector = vector_retriever
        self.reranker = reranker
        self.bm25_weight = bm25_weight
    
    async def retrieve(self, query: str, top_k: int = 5) -> list[RetrievalResult]:
        # 并行召回
        bm25_results, vector_results = await asyncio.gather(
            self.bm25.retrieve(query, top_k=10),
            self.vector.retrieve(query, top_k=10),
        )
        
        # RRF 融合
        merged = self._reciprocal_rank_fusion(bm25_results, vector_results)
        
        # Reranking
        if self.reranker:
            merged = await self.reranker.rerank(query, merged[:20])
        
        return merged[:top_k]
```

### 3.3 向量数据库（sqlite-vec）

```python
import sqlite_vec

class SqliteVecRetriever:
    """基于 sqlite-vec 的向量检索"""
    
    def __init__(self, db_path: str, encoder):
        self.conn = sqlite3.connect(db_path)
        self.conn.enable_load_extension(True)
        self.conn.load_extension("vec0")
        self.encoder = encoder
    
    async def retrieve(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        query_embedding = self.encoder.encode(query)
        
        results = self.conn.execute(
            """
            SELECT id, content, vec_distance_cosine(embedding, ?) as distance
            FROM knowledge_vectors
            ORDER BY distance
            LIMIT ?
            """,
            (query_embedding.tobytes(), top_k)
        ).fetchall()
        
        return [self._build_result(row) for row in results]
```

## 4. 依赖变更

```toml
[project.dependencies]
# 语义路由
sentence-transformers = ">=3.0.0"

# 混合检索
sqlite-vec = ">=0.1.0"
rank-bm25 = ">=0.2.2"
jieba = ">=0.42.1"  # 中文分词
```

## 5. 迁移路径

### 5.1 阶段划分

- **Phase 1**：语义路由 PoC（2 天）
- **Phase 2**：混合检索实现（3 天）
- **Phase 3**：集成到 CustomerAgent（2 天）
- **Phase 4**：A/B 测试和优化（3 天）
- **Phase 5**：文档和发布（2 天）

### 5.2 灰度策略

- 语义路由：先 shadow mode（不影响线上），验证准确率
- 混合检索：先 10% 流量，对比召回效果

## 6. 验收标准

- [ ] 语义路由准确率 >= 85%
- [ ] 知识库召回 Recall@10 >= 85%
- [ ] P95 延迟增加 < 100ms
- [ ] 成本无明显增加
- [ ] 文档完善

## 7. 性能影响

| 组件 | 延迟增加 | 内存增加 | 磁盘增加 |
|------|---------|---------|---------|
| Semantic Router | ~30ms | ~200MB | ~50MB |
| Vector Retrieval | ~50ms | ~300MB | ~500MB |
| Reranking | ~25ms | ~300MB | ~80MB |
| **总计** | ~100ms | ~800MB | ~630MB |

## 8. 风险与缓解

### 风险 1：语义路由准确率不达预期

**缓解**：
- Shadow mode 验证
- 设置保守 threshold（0.7+）
- 低置信度走兜底逻辑

### 风险 2：向量检索延迟过高

**缓解**：
- 限制候选数（top-50）
- 异步检索 + 流式返回
- 考虑 GPU 加速

## 9. 后续版本预留

- v0.4.0：售前/售后流程自动化（LangGraph）
- v0.5.0：多模态支持（图片、语音）

## 10. 当前实施状态

截至 2026-07-03，v0.3.0 等待 v0.2.8 完成后实施。
