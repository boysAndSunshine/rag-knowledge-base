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

W1 骨架阶段，运行方式在 W9 前逐步补齐。
