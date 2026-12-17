"""系统健康检查路由。"""
from fastapi import APIRouter

from app.core.config import settings
from app.schemas.common import ErrorResponse, HealthResponse

router = APIRouter(tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="健康检查",
    description="返回服务存活状态与版本号，用于部署探活与联调自检。",
    responses={500: {"model": ErrorResponse, "description": "服务内部错误"}},
)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", version=settings.APP_VERSION)
