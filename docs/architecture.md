# 架构与分层约定（项目 B）

## 后端分层（app/）

| 层 | 目录 | 职责 |
|----|------|------|
| 接口层 | `api/` | 路由、上传、出入参绑定 |
| 业务层 | `services/` | 解析、切片、Embedding、混合检索、rerank、带引用生成 |
| 数据访问 | `repositories/` | MySQL 与 Qdrant 读写封装 |
| 模型层 | `models/` | 数据库表模型 |
| 出入参 | `schemas/` | Pydantic 请求/响应模型 |
| 横切 | `core/` | 配置、日志、异常 |

依赖方向：`api → services → repositories → models`。检索实现面向接口，Qdrant 可替换。

## 关键流程（W9 起逐步落地）

```
上传 → 解析清洗 → 语义边界切片(chunk 表) → Embedding → Qdrant
提问 → 向量化 → 混合检索(Top-K) → RRF + rerank → Prompt(带引用) → 回答[1][2]
```

## chunk 表（W9）

`chunks`：`id` / `doc_id`（uuid hex，索引）/ `kb_id`（可空，W12 归属校验）/ `filename` / `file_type` / `chunk_index` / `content`（LONGTEXT）/ `token_count` / `created_at`；唯一约束 `(doc_id, chunk_index)`；同 `doc_id` 重建时先删后插保证幂等。

## 向量层（W10：B-F03 / B-F04）

```
chunks 表 → embedding.embed_texts（1024 维 + L2 归一化）→ Qdrant upsert（point id = chunk_id）
问题 → embedding.embed_query → Qdrant query_points（Cosine, limit=top_k, 可选 kb_id 过滤）→ 命中切片 + score
```

- 集合：`rag_chunks`（`EMBEDDING_DIM=1024`，`Distance.COSINE`）
- payload：`chunk_id` / `doc_id` / `kb_id` / `chunk_index` / `content` / `filename` / `file_type` / `token_count` / `page`（暂空，预留）
- 入库幂等：point id = `chunks.id` → 重复执行 upsert 覆盖；`--recreate` 全量重建；`--doc-id` 先删该文档旧点
- 检索接口：`POST /api/v1/retrieval/search`（`query`、`top_k` 1~20 默认 5、`kb_id` 可选）

## 命名约定

- 模块/包：snake_case；类：PascalCase；常量：UPPER_SNAKE_CASE
- `services/` 文件名按职责：`parser.py` / `chunker.py` / `embedding.py` / `retriever.py` / `rag.py`
