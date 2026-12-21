"""数据库连接与异步 Session 管理（SQLAlchemy 2.0 + aiomysql）。"""
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _normalize_async_url(url: str) -> str:
    """把 .env 常见的 pymysql 同步 URL 规范为 aiomysql 异步 URL，并补 utf8mb4。"""
    if url.startswith("mysql+pymysql://"):
        url = "mysql+aiomysql://" + url[len("mysql+pymysql://"):]
    elif url.startswith("mysql://"):
        url = "mysql+aiomysql://" + url[len("mysql://"):]
    if url.startswith("mysql+aiomysql://") and "charset=" not in url:
        url = f"{url}{'&' if '?' in url else '?'}charset=utf8mb4"
    return url


def get_engine() -> AsyncEngine:
    """进程级 engine 单例。"""
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            _normalize_async_url(settings.DATABASE_URL),
            pool_pre_ping=True,
            pool_recycle=1800,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """进程级 Session 工厂。"""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _session_factory


async def init_db() -> None:
    """启动时建表（幂等 create_all；正式迁移后续接 Alembic）。"""
    import app.models  # noqa: F401  确保所有表模型已注册到 Base.metadata
    from app.models.base import Base

    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """释放连接池（应用关闭时调用）。"""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖：每请求一个 Session，退出自动关闭。"""
    async with get_session_factory()() as session:
        yield session
