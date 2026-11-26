import json
from unittest.mock import patch

from api_lab.usecases.generate_plan import generate_plan

HTML = """
<html>
  <head><meta name="description" content="Desc"></head>
  <body>
    <article>
      <h1>Hello</h1>
      <span class="author">Alice</span>
      <time data-ts="1795505006"></time>
      <div class="content"><p>First paragraph with enough text to pass the minimum content length check.</p><p>Second paragraph with even more text so the total content length is clearly above fifty characters.</p></div>
      <span class="source">来源：News</span>
      <img src="/a.jpg">
    </article>
  </body>
</html>
"""

CONTENT_1 = "First paragraph with enough text to pass the minimum content length check."
CONTENT_2 = "Second paragraph with even more text so the total content length is clearly above fifty characters."

FIELDS = {
    "fields": {
        "title": {"candidates": [{"selector": "h1"}], "required": True},
        "description": {
            "candidates": [{"selector": "meta[name='description']", "attr": "content"}]
        },
        "author": {"candidates": [{"selector": ".author"}]},
        "published_at": {
            "candidates": [{"selector": "time", "attr": "data-ts"}],
            "transform": ["unix_to_iso:Asia/Shanghai"],
        },
        "content": {
            "candidates": [{"selector": ".content p"}],
            "multiple": True,
            "join": "\n",
            "required": True,
        },
        "source": {
            "candidates": [{"selector": ".source"}],
            "transform": ["strip_prefix:来源："],
        },
        "images": {
            "candidates": [{"selector": "article img", "attr": "src"}],
            "multiple": True,
            "transform": ["absolute_url", "dedupe_media"],
        },
        "videos": {
            "candidates": [{"selector": "article video", "attr": "src"}],
            "multiple": True,
            "transform": ["absolute_url", "dedupe_media"],
        },
    }
}


def fake_response(content: str) -> dict:
    return {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def test_generate_plan_returns_valid_plan():
    with patch(
        "api_lab.usecases.generate_plan.chat_completion",
        return_value=fake_response(json.dumps(FIELDS, ensure_ascii=False)),
    ) as mocked:
        plan, meta = generate_plan(
            HTML,
            "https://example.com/news/1",
            examples=[{"url": "https://example.com/news/1", "note": "test"}],
        )

    assert mocked.call_count == 1
    assert meta["attempts"] == 1
    assert plan["meta"]["plan_version"] == "v1"
    assert plan["meta"]["examples"][0]["note"] == "test"
    assert plan["fields"]["title"]["candidates"][0]["selector"] == "h1"
    assert meta["execution"]["fields"]["title"] == "Hello"
    assert meta["execution"]["fields"]["content"] == f"{CONTENT_1}\n{CONTENT_2}"


def test_generate_plan_retries_after_invalid_json():
    with patch(
        "api_lab.usecases.generate_plan.chat_completion",
        side_effect=[
            fake_response("not json"),
            fake_response(json.dumps(FIELDS, ensure_ascii=False)),
        ],
    ) as mocked:
        plan, meta = generate_plan(
            HTML,
            "https://example.com/news/1",
            examples=[{"url": "https://example.com/news/1"}],
        )

    assert mocked.call_count == 2
    assert meta["attempts"] == 2
    assert plan["fields"]["title"]["candidates"][0]["selector"] == "h1"
