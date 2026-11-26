import copy
import json
from pathlib import Path

from api_lab.crawler.plan import execute_plan, validate_plan

ROOT = Path(__file__).resolve().parents[1]

PARAGRAPH_1 = "First paragraph with enough text to pass the minimum content length check."
PARAGRAPH_2 = "Second paragraph with even more text so the total content length is clearly above fifty characters."

HTML = f"""
<html>
  <head>
    <meta name="description" content="Desc">
  </head>
  <body>
    <article>
      <h1 class="title">Hello</h1>
      <span class="author">Alice</span>
      <time data-ts="1795505006"></time>
      <div class="content">
        <h3>Sub</h3>
        <p>{PARAGRAPH_1}</p>
        <p>{PARAGRAPH_2}</p>
      </div>
      <span class="source">来源：News</span>
      <img src="/a.jpg">
      <img src="/a.jpg">
      <video src="/v.mp4"></video>
    </article>
  </body>
</html>
"""

URL = "https://example.com/news/1"


def make_plan() -> dict:
    return {
        "schema_version": "1.0",
        "site": "test",
        "page_type": "news_article",
        "template": "standard",
        "meta": {
            "plan_version": "v1",
            "generated_at": "2026-11-24T00:00:00+08:00",
            "examples": [{"url": URL}],
        },
        "fields": {
            "title": {
                "candidates": [{"selector": "h1.title"}],
                "required": True,
            },
            "description": {
                "candidates": [{"selector": "meta[name='description']", "attr": "content"}]
            },
            "author": {
                "candidates": [{"selector": ".author"}]
            },
            "published_at": {
                "candidates": [{"selector": "time", "attr": "data-ts"}],
                "transform": ["unix_to_iso:Asia/Shanghai"],
            },
            "content": {
                "candidates": [{"selector": ".content h3, .content p"}],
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
        },
    }


def test_template_is_valid():
    plan = json.loads((ROOT / "plans" / "_template.json").read_text(encoding="utf-8"))

    validation = validate_plan(plan)

    assert validation.ok, validation.errors


def test_execute_plan_extracts_fields_and_media():
    plan = make_plan()

    result = execute_plan(plan, HTML, URL)

    assert result.ok, result.errors
    assert result.fields["title"] == "Hello"
    assert result.fields["description"] == "Desc"
    assert result.fields["author"] == "Alice"
    assert result.fields["published_at"] == "2026-11-24T15:23:26+08:00"
    assert result.fields["content"] == f"Sub\n{PARAGRAPH_1}\n{PARAGRAPH_2}"
    assert result.fields["source"] == "News"
    assert {
        (item["type"], item["url"]) for item in result.media
    } == {
        ("image", "https://example.com/a.jpg"),
        ("video", "https://example.com/v.mp4"),
    }


def test_missing_required_field_is_an_error():
    plan = make_plan()
    html = HTML.replace('<h1 class="title">Hello</h1>', "")

    result = execute_plan(plan, html, URL)

    assert not result.ok
    assert any("title" in error for error in result.errors)
    assert result.fields["title"] is None


def test_optional_missing_fields_are_allowed():
    plan = make_plan()
    html = HTML.replace('<span class="author">Alice</span>', "").replace(
        '<span class="source">来源：News</span>', ""
    )

    result = execute_plan(plan, html, URL)

    assert result.ok, result.errors
    assert result.fields["author"] is None
    assert result.fields["source"] is None


def test_plan_requires_examples():
    plan = make_plan()
    plan["meta"]["examples"] = []

    validation = validate_plan(plan)

    assert not validation.ok
    assert any("examples" in error for error in validation.errors)


def test_plan_rejects_unknown_transform():
    plan = make_plan()
    plan["fields"]["source"]["transform"] = ["unknown_transform"]

    validation = validate_plan(plan)

    assert not validation.ok
    assert any("transform" in error for error in validation.errors)


def test_invalid_plan_returns_errors_without_crashing():
    plan = copy.deepcopy(make_plan())
    del plan["fields"]["title"]

    result = execute_plan(plan, HTML, URL)

    assert not result.ok
    assert any("title" in error for error in result.errors)
    assert result.fields == {}


def test_plan_rejects_candidate_level_multiple():
    plan = make_plan()
    plan["fields"]["content"]["candidates"][0]["multiple"] = True

    validation = validate_plan(plan)

    assert not validation.ok
    assert any("只能包含 selector/attr" in error for error in validation.errors)


def test_plan_requires_content_multiple_and_join():
    plan = make_plan()
    plan["fields"]["content"].pop("multiple")
    plan["fields"]["content"].pop("join")

    validation = validate_plan(plan)

    assert not validation.ok
    assert any("content.multiple" in error for error in validation.errors)
    assert any("content.join" in error for error in validation.errors)


def test_source_label_is_rejected():
    plan = make_plan()
    html = HTML.replace("来源：News", "原创新闻")

    result = execute_plan(plan, html, URL)

    assert not result.ok
    assert any("source" in error and "标签值" in error for error in result.errors)


def test_unix_timestamp_requires_transform():
    plan = make_plan()
    plan["fields"]["published_at"].pop("transform")

    result = execute_plan(plan, HTML, URL)

    assert not result.ok
    assert any("Unix 时间戳" in error for error in result.errors)


def test_dedupe_media_prefers_original():
    plan = make_plan()
    html = HTML.replace('<img src="/a.jpg">', '<img src="/a_300x200.jpg">', 1)

    result = execute_plan(plan, html, URL)

    assert result.ok, result.errors
    image_urls = [item["url"] for item in result.media if item["type"] == "image"]
    assert image_urls == ["https://example.com/a.jpg"]


def test_dedupe_media_prefers_largest_variant_without_original():
    plan = make_plan()
    html = HTML.replace('<img src="/a.jpg">', '<img src="/a_300x200.jpg">', 1).replace(
        '<img src="/a.jpg">', '<img src="/a_800x600.jpg">', 1
    )

    result = execute_plan(plan, html, URL)

    assert result.ok, result.errors
    image_urls = [item["url"] for item in result.media if item["type"] == "image"]
    assert image_urls == ["https://example.com/a_800x600.jpg"]


def test_dedupe_media_keeps_distinct_images():
    plan = make_plan()
    html = HTML.replace('<img src="/a.jpg">', '<img src="/b.jpg">', 1)

    result = execute_plan(plan, html, URL)

    assert result.ok, result.errors
    image_urls = {item["url"] for item in result.media if item["type"] == "image"}
    assert image_urls == {"https://example.com/a.jpg", "https://example.com/b.jpg"}


def test_exact_dedupe_keeps_different_sizes():
    plan = make_plan()
    plan["fields"]["images"]["transform"] = ["absolute_url", "dedupe"]
    html = HTML.replace('<img src="/a.jpg">', '<img src="/a_300x200.jpg">', 1)

    result = execute_plan(plan, html, URL)

    assert result.ok, result.errors
    image_urls = {item["url"] for item in result.media if item["type"] == "image"}
    assert image_urls == {
        "https://example.com/a.jpg",
        "https://example.com/a_300x200.jpg",
    }


def test_dedupe_media_only_for_media_fields():
    plan = make_plan()
    plan["fields"]["source"]["transform"] = ["dedupe_media"]

    validation = validate_plan(plan)

    assert not validation.ok
    assert any("dedupe_media" in error for error in validation.errors)
