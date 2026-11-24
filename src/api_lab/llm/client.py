import time
from typing import Any

import requests

from api_lab.config import LLMConfig, get_llm_config

DEFAULT_TIMEOUT_SECONDS = 60.0
DEFAULT_MAX_TOKENS = 4096
DEFAULT_MAX_RETRIES = 2


class LLMError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        response_text: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text


def _retry_delay(attempt: int) -> float:
    return 1.5**attempt


def chat_completion(
    messages: list[dict[str, str]],
    *,
    config: LLMConfig | None = None,
    temperature: float = 0.2,
    max_tokens: int | None = DEFAULT_MAX_TOKENS,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> dict[str, Any]:
    config = config or get_llm_config()
    url = f"{config.base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens

    last_error: LLMError | None = None

    for attempt in range(max_retries + 1):
        try:
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=timeout,
            )
        except requests.Timeout as exc:
            last_error = LLMError(f"请求超时（{timeout:g} 秒）")
            if attempt < max_retries:
                time.sleep(_retry_delay(attempt))
                continue
            raise last_error from exc
        except requests.RequestException as exc:
            last_error = LLMError(f"网络请求失败：{exc}")
            if attempt < max_retries:
                time.sleep(_retry_delay(attempt))
                continue
            raise last_error from exc

        status_code = response.status_code
        response_text = response.text[:500]

        if status_code == 200:
            try:
                data = response.json()
                choice = data["choices"][0]
                content = choice["message"]["content"]
                finish_reason = choice.get("finish_reason")
            except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                raise LLMError(
                    "API 返回结构异常，无法读取 choices[0].message.content",
                    status_code=status_code,
                    response_text=response_text,
                ) from exc

            if finish_reason == "length":
                raise LLMError(
                    f"输出被 max_tokens={max_tokens} 截断（finish_reason=length）。"
                    "可以提高 max_tokens，或改用非推理模型。",
                    status_code=status_code,
                    response_text=response_text,
                )

            if not isinstance(content, str) or not content.strip():
                raise LLMError(
                    f"API 返回内容为空（finish_reason={finish_reason!r}）",
                    status_code=status_code,
                    response_text=response_text,
                )

            return data

        if status_code in {401, 402, 403}:
            raise LLMError(
                f"鉴权或余额问题（HTTP {status_code}）：请检查 LLM_API_KEY 和账户余额",
                status_code=status_code,
                response_text=response_text,
            )

        if status_code == 429 or 500 <= status_code < 600:
            last_error = LLMError(
                f"服务端或限流错误（HTTP {status_code}）",
                status_code=status_code,
                response_text=response_text,
            )
            if attempt < max_retries:
                time.sleep(_retry_delay(attempt))
                continue
            raise last_error

        raise LLMError(
            f"API 返回错误（HTTP {status_code}）：{response_text}",
            status_code=status_code,
            response_text=response_text,
        )

    raise last_error or LLMError("未知错误")
