# AGENTS.md — rag-knowledge-base

## 技术栈
- 后端：Python 3.13 + FastAPI + Pydantic v2
- 检索：Qdrant（向量库）+ 关键词检索 + RRF + rerank
- 数据：MySQL + Redis（W10 起接入）
- 文档解析：PDF / Word / TXT / MD（W9 定库）
- 环境：共享 venv（工作区根 `.venv`），装包用清华源

## 目录约定
- 分层见 `docs/architecture.md`：`api → services → repositories → models`，禁止跨层反向依赖
- 解析 / 切片 / 向量化 / 检索 / 生成分别放 `services/` 下独立模块，便于替换与单测
- 配置统一从 `core/config.py` 读取，禁止硬编码密钥
- 上传文件与索引数据放 `data/`，不入库

## W9 落位约定（B-F01 / B-F02）
- 文档解析与清洗 → `services/parser.py`（PDF / Word / TXT / MD，类型、大小、空文件校验）
- 文本切片 → `services/chunker.py`（语义边界 + 400~800 token + overlap 50~100，纯函数、确定性）
- 编排服务 → `services/document_service.py`（解析→清洗→切片→落库）
- chunk 表 → `models/chunk.py`；读写封装 → `repositories/chunk_repository.py`
- 接口 → `api/v1/documents.py`（`POST /api/v1/documents/parse`、`GET /api/v1/documents/{doc_id}/chunks`）
- 禁止 `api/` 直连 `repositories/`，一律经 `services/` 中转

## W10 落位约定（B-F03 / B-F04）
- Embedding 客户端 → `services/embedding.py`（OpenAI 兼容 `/embeddings`、自动分批、L2 归一化、错误统一 `EmbeddingError`）
- 向量仓库 → `repositories/vector_repository.py`（Qdrant `ensure_collection` / `upsert` / `query_points` Top-K / `delete_by_doc` / `count`；集合默认 `rag_chunks`，余弦距离，1024 维）
- 入库服务 → `services/ingestion_service.py`（chunks 表 → 批量向量化 → upsert；point id = chunk_id，`doc_id`/`kb_id` 过滤 + `recreate` 重建）
- 入库脚本 → `scripts/ingest.py`（`--doc-id` / `--kb-id` / `--recreate`）
- 检索服务 → `services/retrieval_service.py`（问题向量化 → Top-K，支持 `kb_id` 过滤）
- 接口 → `api/v1/retrieval.py`（`POST /api/v1/retrieval/search`）
- 向量 payload 字段：`chunk_id` / `doc_id` / `kb_id` / `chunk_index` / `content` / `filename` / `file_type` / `token_count` / `page`（暂空，预留）

## W11 落位约定（B-F05 / B-F07）
- 大模型客户端 → `services/llm_client.py`（OpenAI 兼容 `/chat/completions`，错误统一 `LLMError`）
- 带引用回答 → `services/rag_service.py`（检索 → `RAG_MIN_SCORE` 相关性门禁 → 带编号 Prompt → `[1][2]` 角标归一化 → 无依据直接返回 `RAG_REFUSAL_TEXT`，不调用大模型）
- 问答接口 → `api/v1/rag.py`（`POST /api/v1/rag/answer`），返回 `answer / citations / refused / hit_count / top_score`
- 文档汇总 → `repositories/document_repository.py`（按 `doc_id` 聚合 `chunks` 表，不建冗余文档表）
- 知识库服务 → `services/kb_service.py`（列表/详情/删除先删向量再删 chunks/按范围重建索引/状态汇总）
- 知识库接口 → `api/v1/knowledge_base.py`（`GET /api/v1/kb/documents`、GET/DELETE `/api/v1/kb/documents/{doc_id}`、`POST /api/v1/kb/reindex`、`GET /api/v1/kb/status`）
- Web 后台 → `web/`（Vue3 + Vite）；构建产物 `web/dist` 由 FastAPI 同源托管（`SERVE_WEB=true`，最后注册避免遮挡 API/docs）
- 重建索引幂等：全量 `recreate=True` 删集合重建；指定 `kb_id` / `doc_id` 时仅清对应范围向量，不误删其他库

## commit 规范
- Conventional Commits：`<type>(<scope>): <subject>`
- type：feat | fix | docs | style | refactor | perf | test | build | ci | chore | revert
- 示例：`feat(rag): add hybrid retriever with RRF`
- 已启用校验：`git config core.hooksPath .githooks`

## 测试命令
- `cd <repo> && ../../.venv/bin/python -m pytest`（测试在 `tests/`）
- golden QA 回归脚本（W12 加入）：`../../.venv/bin/python -m tests.golden_qa`
