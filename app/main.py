"""RAG Knowledge Base 后端入口：创建 FastAPI 应用、注册路由与统一错误响应。"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import api_router
from app.api.v1.health import router as health_router
from app.core.config import REPO_ROOT, settings
from app.db.session import close_db, init_db
from app.repositories.vector_repository import close_vector_repository
from app.schemas.common import ErrorResponse

logger = logging.getLogger(__name__)

TAGS_METADATA = [
    {"name": "system", "description": "系统健康检查与运行状态"},
    {"name": "documents", "description": "文档解析与切片（B-F01 / B-F02）"},
    {"name": "retrieval", "description": "语义检索（B-F04）：问题向量化 + Qdrant Top-K"},
    {"name": "rag", "description": "带引用回答（B-F05）：证据门禁、[1][2] 角标与兜底拒答"},
    {"name": "knowledge-base", "description": "知识库管理后台（B-F07）：文档 CRUD、重建索引与状态展示"},
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    """启动时建表（幂等）；数据库不可用时不阻塞服务启动。"""
    try:
        await init_db()
        logger.info("database ready | tables ensured")
    except Exception as exc:  # pragma: no cover - 依赖外部容器
        logger.warning("database unavailable on startup, skip init_db: %s", exc)
    yield
    await close_vector_repository()
    await close_db()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=settings.APP_DESCRIPTION,
        openapi_tags=TAGS_METADATA,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # 版本化 API：/api/v1/...
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    # 顶层探活：/health（部署健康检查约定路径）
    app.include_router(health_router)

    # 同源托管知识库后台（B-F07：构建产物存在时挂到根路径，最后注册避免遮挡 API/docs）
    if settings.SERVE_WEB:
        web_dir = REPO_ROOT / settings.WEB_DIST_DIR
        if web_dir.is_dir():
            app.mount("/", StaticFiles(directory=str(web_dir), html=True), name="web")
            logger.info("serving knowledge-base web | dir=%s", web_dir)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        payload = ErrorResponse(code=exc.status_code, message=message)
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        payload = ErrorResponse(code=422, message="Validation Error", detail=str(exc.errors()))
        return JSONResponse(status_code=422, content=payload.model_dump())

    return app


app = create_app()
