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

## commit 规范
- Conventional Commits：`<type>(<scope>): <subject>`
- type：feat | fix | docs | style | refactor | perf | test | build | ci | chore | revert
- 示例：`feat(rag): add hybrid retriever with RRF`
- 已启用校验：`git config core.hooksPath .githooks`

## 测试命令
- `cd <repo> && ../../.venv/bin/python -m pytest`（测试在 `tests/`）
- golden QA 回归脚本（W12 加入）：`../../.venv/bin/python -m tests.golden_qa`
