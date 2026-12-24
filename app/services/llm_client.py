"""大模型回答服务（B-F05）：OpenAI 兼容 /chat/completions 客户端。"""
from __future__ import annotations

import httpx

from app.core.config import settings


class LLMError(RuntimeError):
    """大模型调用失败（网络错误 / 非 200 / 响应结构异常）。"""


async def generate_text(
    *,
    system_prompt: str,
    user_prompt: str,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """调用 OpenAI 兼容 chat completions，返回纯文本回答。"""
    url = (base_url or settings.LLM_BASE_URL).rstrip("/") + "/chat/completions"
    key = api_key if api_key is not None else settings.DEEPSEEK_API_KEY
    payload = {
        "model": model or settings.LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "stream": False,
    }
    client_kwargs: dict = {"timeout": timeout or settings.LLM_TIMEOUT_SECONDS}
    if transport is not None:
        client_kwargs["transport"] = transport
    try:
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise LLMError(f"大模型请求失败：{exc}") from exc
    if resp.status_code != 200:
        raise LLMError(f"大模型返回 {resp.status_code}：{resp.text[:200]}")
    try:
        content = resp.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMError("大模型响应结构异常") from exc
    if not isinstance(content, str):
        raise LLMError("大模型响应内容不是字符串")
    return content.strip()
