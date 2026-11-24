from unittest.mock import patch

import pytest

from api_lab.config import LLMConfig
from api_lab.llm.client import LLMError, chat_completion

CONFIG = LLMConfig(
    api_key="test-key",
    base_url="https://api.deepseek.com",
    model="deepseek-flash",
)
MESSAGES = [{"role": "user", "content": "hi"}]


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload


def test_chat_completion_returns_data():
    payload = {
        "choices": [
            {
                "message": {"content": '{"summary": "ok"}'},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }

    with patch("api_lab.llm.client.requests.post", return_value=FakeResponse(payload=payload)):
        data = chat_completion(MESSAGES, config=CONFIG)

    assert data["choices"][0]["message"]["content"] == '{"summary": "ok"}'


def test_chat_completion_rejects_truncated_output():
    payload = {
        "choices": [
            {
                "message": {"content": ""},
                "finish_reason": "length",
            }
        ]
    }

    with patch("api_lab.llm.client.requests.post", return_value=FakeResponse(payload=payload)):
        with pytest.raises(LLMError, match="max_tokens"):
            chat_completion(MESSAGES, config=CONFIG)


def test_chat_completion_rejects_empty_content():
    payload = {
        "choices": [
            {
                "message": {"content": "   "},
                "finish_reason": "stop",
            }
        ]
    }

    with patch("api_lab.llm.client.requests.post", return_value=FakeResponse(payload=payload)):
        with pytest.raises(LLMError, match="内容为空"):
            chat_completion(MESSAGES, config=CONFIG)


def test_chat_completion_does_not_retry_auth_error():
    response = FakeResponse(status_code=401, text="unauthorized")

    with patch("api_lab.llm.client.requests.post", return_value=response) as post:
        with pytest.raises(LLMError, match="401"):
            chat_completion(MESSAGES, config=CONFIG)

    assert post.call_count == 1
