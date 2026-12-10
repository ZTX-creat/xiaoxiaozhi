"""DeepSeek（OpenAI 兼容）对话客户端。"""

from __future__ import annotations

import httpx

from ..config import Settings


class LLMError(RuntimeError):
    """模型调用失败。消息面向用户，不包含密钥。"""


class DeepSeekClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        base = settings.llm_base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            base = base[: -len("/chat/completions")]
        self.endpoint = f"{base}/chat/completions"

    def chat(self, messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.3) -> dict:
        payload: dict = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        try:
            response = httpx.post(
                self.endpoint,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.settings.llm_api_key}",
                    "Content-Type": "application/json",
                },
                timeout=self.settings.llm_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise LLMError("模型响应超时，请稍后再试") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"连接模型服务失败：{exc.__class__.__name__}") from exc

        if response.status_code != 200:
            detail = ""
            try:
                detail = response.json().get("error", {}).get("message", "")
            except ValueError:
                detail = response.text[:200]
            raise LLMError(f"模型服务返回 {response.status_code}：{detail or '未知错误'}")

        try:
            data = response.json()
            message = data["choices"][0]["message"]
        except (ValueError, KeyError, IndexError) as exc:
            raise LLMError("模型返回格式异常") from exc

        return {
            "role": "assistant",
            "content": message.get("content") or "",
            "tool_calls": message.get("tool_calls") or [],
        }
