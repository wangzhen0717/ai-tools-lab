import os
from dataclasses import dataclass

from dotenv import load_dotenv

PLACEHOLDER_API_KEY = "your_api_key_here"
PLACEHOLDER_LLM_API_KEY = "your_llm_api_key_here"
DEFAULT_LLM_BASE_URL = "https://api.deepseek.com"
DEFAULT_LLM_MODEL = "deepseek-flash"


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str


def load_env() -> None:
    load_dotenv()


def get_zhipu_api_key() -> str | None:
    load_dotenv()

    api_key = os.getenv("ZHIPU_API_KEY")
    if api_key is None:
        return None

    api_key = api_key.strip()
    if not api_key or api_key == PLACEHOLDER_API_KEY:
        return None

    return api_key


def get_llm_config() -> LLMConfig:
    load_dotenv()

    api_key = (os.getenv("LLM_API_KEY") or "").strip()
    if not api_key or api_key in {PLACEHOLDER_API_KEY, PLACEHOLDER_LLM_API_KEY}:
        raise RuntimeError(
            "LLM_API_KEY 未配置：请在 .env 中设置 LLM_API_KEY（不要提交到 Git）。"
        )

    base_url = (os.getenv("LLM_BASE_URL") or DEFAULT_LLM_BASE_URL).strip().rstrip("/")
    if not base_url:
        base_url = DEFAULT_LLM_BASE_URL

    model = (os.getenv("LLM_MODEL") or DEFAULT_LLM_MODEL).strip()
    if not model:
        raise RuntimeError("LLM_MODEL 未配置：请在 .env 中设置 LLM_MODEL。")

    return LLMConfig(api_key=api_key, base_url=base_url, model=model)
