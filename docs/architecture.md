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

## 命名约定

- 模块/包：snake_case；类：PascalCase；常量：UPPER_SNAKE_CASE
- `services/` 文件名按职责：`parser.py` / `chunker.py` / `embedding.py` / `retriever.py` / `rag.py`
