"""通用响应模型（OpenAPI 统一出入参）。"""
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class HealthResponse(BaseModel):
    """健康检查响应。"""

    status: str = Field(default="ok", examples=["ok"], description="服务状态")
    version: str = Field(..., examples=["1.0.0"], description="应用版本")


class ErrorResponse(BaseModel):
    """统一错误响应（HTTPException / 校验失败 / 未捕获异常）。"""

    code: int = Field(..., examples=[404], description="HTTP 状态码")
    message: str = Field(..., examples=["Not Found"], description="错误信息")
    detail: str | None = Field(default=None, description="可选详细说明")


class ApiResponse(BaseModel, Generic[T]):
    """通用成功响应包裹（带 data 的业务接口使用）。"""

    code: int = Field(default=0, description="业务码，0 表示成功")
    message: str = Field(default="ok", description="提示信息")
    data: T | None = Field(default=None, description="业务数据")
