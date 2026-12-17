"""应用配置：统一从环境变量 / 仓库根 .env 读取，禁止业务代码直接读 os.environ。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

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


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
