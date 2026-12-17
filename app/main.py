"""RAG Knowledge Base 后端入口：创建 FastAPI 应用、注册路由与统一错误响应。"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import api_router
from app.api.v1.health import router as health_router
from app.core.config import settings
from app.schemas.common import ErrorResponse

TAGS_METADATA = [
    {"name": "system", "description": "系统健康检查与运行状态"},
]


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=settings.APP_DESCRIPTION,
        openapi_tags=TAGS_METADATA,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # 版本化 API：/api/v1/...
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    # 顶层探活：/health（部署健康检查约定路径）
    app.include_router(health_router)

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
