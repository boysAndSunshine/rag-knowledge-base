# docker/

本仓库不单独维护 Compose。三服务基础设施（MySQL 8.0 + Redis 7 + Qdrant）统一由 C 仓库编排，A / B 共用：

- 路径：`repos/ai-engineering-scaffold/docker/docker-compose.yml`
- 说明：`repos/ai-engineering-scaffold/docker/README.md`

B 的连接串（仓库根 `.env` 已配）：MySQL 库 `rag_kb`、Redis `localhost:6379`、Qdrant `http://localhost:6333`。
