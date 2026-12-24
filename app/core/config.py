"""应用配置：统一从环境变量 / 仓库根 env 读取，禁止业务代码直接读 os.environ。

加载顺序（后者覆盖前者）：代码默认值 < .env < .env.<APP_ENV> < 进程环境变量。
APP_ENV=production 时启用密钥安全校验（C-F09）：必填密钥缺失 / 仍用默认占位 → 拒绝启动。
"""
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _resolve_app_env() -> str:
    """进程环境变量 APP_ENV 决定加载 .env.<APP_ENV>；默认 development。"""
    raw = (os.getenv("APP_ENV") or "development").strip().lower()
    return raw if raw in ("development", "production") else "development"


APP_ENV_NAME = _resolve_app_env()
REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILES = (str(REPO_ROOT / ".env"), str(REPO_ROOT / f".env.{APP_ENV_NAME}"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # 运行环境：development（本地）/ production（部署，启用密钥安全校验）
    APP_ENV: Literal["development", "production"] = APP_ENV_NAME

    # 应用元信息（写入 OpenAPI 文档）
    APP_NAME: str = "RAG Knowledge Base API"
    APP_VERSION: str = "1.0.0"
    APP_DESCRIPTION: str = "企业知识库 RAG 问答服务：解析切片、向量检索与带引用回答（W9+ 迭代接入）"
    API_V1_PREFIX: str = "/api/v1"

    # 大模型（DeepSeek，OpenAI 兼容）
    DEEPSEEK_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_MODEL: str = "deepseek-chat"

    # Embedding（独立的 OpenAI 兼容端点，DeepSeek 无 embedding）
    EMBEDDING_BASE_URL: str = "https://api.siliconflow.cn/v1"
    EMBEDDING_API_KEY: str = ""
    EMBEDDING_MODEL: str = "BAAI/bge-m3"

    # 检索与数据层（W10 起接入）
    QDRANT_URL: str = "http://localhost:6333"
    DATABASE_URL: str = ""

    # 文档解析与切片（W9：B-F01 / B-F02）
    UPLOAD_MAX_BYTES: int = 10 * 1024 * 1024  # 单文件上限 10MB
    CHUNK_MIN_TOKENS: int = 400
    CHUNK_MAX_TOKENS: int = 800
    CHUNK_OVERLAP_TOKENS: int = 80  # 规划书要求 overlap 50~100

    # 向量检索（W10：B-F03 / B-F04）
    QDRANT_COLLECTION: str = "rag_chunks"
    EMBEDDING_DIM: int = 1024  # BAAI/bge-m3 输出维度
    EMBEDDING_BATCH_SIZE: int = 16
    EMBEDDING_TIMEOUT_SECONDS: float = 30.0
    RETRIEVAL_TOP_K: int = 5
    RETRIEVAL_MAX_TOP_K: int = 20

    # 带引用回答（W11：B-F05）
    LLM_TIMEOUT_SECONDS: float = 60.0
    RAG_MIN_SCORE: float = 0.50  # 低于该分数的命中视为无依据，触发兜底拒答
    RAG_REFUSAL_TEXT: str = "根据现有知识库资料，无法回答该问题。"

    # 知识库后台同源托管（B-F07）
    SERVE_WEB: bool = True
    WEB_DIST_DIR: str = "web/dist"

    @model_validator(mode="after")
    def _guard_production_secrets(self) -> "Settings":
        """生产环境 fail fast：必填密钥为空或仍为占位值 → 拒绝启动。"""
        if self.APP_ENV != "production":
            return self
        problems: list[str] = []
        if not self.DEEPSEEK_API_KEY.strip():
            problems.append("DEEPSEEK_API_KEY 不能为空")
        if not self.EMBEDDING_API_KEY.strip():
            problems.append("EMBEDDING_API_KEY 不能为空")
        if not self.DATABASE_URL.strip():
            problems.append("DATABASE_URL 不能为空")
        placeholder_prefixes = ("<CHANGE_ME", "change-me")
        for name, value in (
            ("DEEPSEEK_API_KEY", self.DEEPSEEK_API_KEY),
            ("EMBEDDING_API_KEY", self.EMBEDDING_API_KEY),
        ):
            if value.strip().lower().startswith(placeholder_prefixes):
                problems.append(f"{name} 仍为占位值，请注入真实密钥")
        if problems:
            raise ValueError("生产配置校验失败：" + "；".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
