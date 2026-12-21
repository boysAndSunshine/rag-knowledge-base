# 企业知识库 RAG 问答（rag-knowledge-base）

项目 B：从文档到可溯源答案的知识库。解析切片 → Embedding → Qdrant → 混合检索 + rerank → 带引用回答。

## 目录结构

```
rag-knowledge-base/
├── app/
│   ├── api/                  # 路由层（api/v1/）
│   ├── core/                 # 配置 / 日志 / 异常
│   ├── models/               # 数据库模型
│   ├── schemas/              # Pydantic 出入参
│   ├── services/             # 解析 / 切片 / 向量化 / 检索 / RAG
│   ├── repositories/         # 数据访问
│   └── db/                   # 连接与 Session
├── tests/
├── docker/                   # Compose（W1D4 起）
├── docs/                     # 架构文档
├── .githooks/                # commit-msg 校验钩子
├── requirements.txt
└── AGENTS.md                 # AI 协作约定
```

## 快速开始

- 后端依赖安装在共享 venv：`/Users/scott/WorkBuddy/ai-job-portfolio/.venv`
- 装包统一用清华源：`-i https://pypi.tuna.tsinghua.edu.cn/simple`

```bash
# 1. 准备配置：仓库根 .env（从 .env.example 复制并填写）
# 2. 启动后端
../../.venv/bin/uvicorn app.main:app --reload --port 8001
# 3. 打开 Swagger 文档
open http://127.0.0.1:8001/docs
```

- 健康检查：`curl http://127.0.0.1:8001/health` → `{"status":"ok","version":"1.0.0"}`（版本化路径 `/api/v1/health` 同）
- OpenAPI：`/openapi.json` 自动生成，规范见 C 仓库 `docs/standards/openapi.md`

## 文档解析与切片接口（W9：B-F01 / B-F02）

- 支持格式：PDF / Word(docx) / TXT / MD（类型白名单 + 空文件 + 10MB 上限校验）
- 清洗：统一换行、去零宽/控制字符、压缩行内空白与多余空行，幂等
- 切片：语义边界（段落/句子）优先，每片 400~800 token（CJK 1 token、其他 4 字符 1 token 近似），相邻片 overlap 约 80 token，确定性输出
- 落库：`chunks` 表（`doc_id` + `chunk_index` 唯一）

```bash
# 上传并解析切片
curl -X POST http://127.0.0.1:8001/api/v1/documents/parse \
  -F "file=@handbook.pdf" -F "kb_id=kb-default"

# 查询某文档的切片
curl http://127.0.0.1:8001/api/v1/documents/{doc_id}/chunks
```

## 向量入库与语义检索（W10：B-F03 / B-F04）

- Embedding：OpenAI 兼容 `/embeddings`（默认硅基流动 `BAAI/bge-m3`，1024 维，自动分批 + L2 归一化）
- 向量库：Qdrant `rag_chunks` 集合（Cosine）；payload 带 `chunk_id / doc_id / kb_id / chunk_index / content / filename / file_type / token_count`
- 入库脚本：读取 `chunks` 表 → 批量 embedding → Qdrant upsert（point id = chunk_id，可幂等重跑）

```bash
# 全量重建索引（先删集合再入库）
../../.venv/bin/python scripts/ingest.py --recreate
# 只重建某个文档 / 某个知识库
../../.venv/bin/python scripts/ingest.py --doc-id <doc_id>
../../.venv/bin/python scripts/ingest.py --kb-id <kb_id>
```

- 检索 API：

```bash
curl -X POST http://127.0.0.1:8001/api/v1/retrieval/search \
  -H "Content-Type: application/json" \
  -d '{"query": "年假有几天？", "top_k": 5, "kb_id": "demo-kb"}'
```

- 演示文档集：`docs/demo-docs/`（5 篇，约 24 个切片，`kb_id=demo-kb`）
