from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from parsel import Selector

SCHEMA_VERSION = "1.0"
OUTPUT_FIELD_NAMES = ("title", "description", "author", "published_at", "content", "source")
MEDIA_FIELD_NAMES = ("images", "videos")
ALLOWED_FIELD_NAMES = frozenset(OUTPUT_FIELD_NAMES + MEDIA_FIELD_NAMES)
ATTR_RE = re.compile(r"[A-Za-z_:][-A-Za-z0-9_:.]*")
SIMPLE_TRANSFORMS = frozenset({"absolute_url", "dedupe", "dedupe_media"})
MEDIA_SIZE_SUFFIX_RE = re.compile(
    r"(?:[_-](?:a)?(\d+)x(\d+)|@([0-9.]+)x)(?=\.[A-Za-z0-9]+$)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PlanValidation:
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass(frozen=True)
class ExecutionResult:
    url: str
    fields: dict[str, Any]
    media: list[dict[str, str]]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    plan_version: str | None = None

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "plan_version": self.plan_version,
            "fields": self.fields,
            "media": self.media,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


def _validate_transform(transform: str) -> str | None:
    if transform in SIMPLE_TRANSFORMS:
        return None
    if transform.startswith("strip_prefix:"):
        prefix = transform.split(":", 1)[1]
        return None if prefix else "strip_prefix 的前缀不能为空"
    if transform.startswith("unix_to_iso:"):
        timezone_name = transform.split(":", 1)[1]
        if not timezone_name:
            return "unix_to_iso 的时区不能为空"
        try:
            ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError):
            return f"unix_to_iso 的时区无效：{timezone_name!r}"
        return None
    return f"未知 transform：{transform!r}"


def validate_plan(plan: dict[str, Any]) -> PlanValidation:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(plan, dict):
        return PlanValidation(("计划必须是 JSON 对象",), ())

    required_top = {"schema_version", "site", "page_type", "template", "meta", "fields"}
    for key in sorted(required_top):
        if key not in plan:
            errors.append(f"缺少顶层字段：{key}")

    extra_top = set(plan) - required_top
    if extra_top:
        warnings.append(f"存在未定义顶层字段：{', '.join(sorted(extra_top))}")

    if plan.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version 必须是 {SCHEMA_VERSION!r}")
    for key in ("site", "page_type", "template"):
        value = plan.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{key} 必须是非空字符串")

    meta = plan.get("meta")
    if not isinstance(meta, dict):
        errors.append("meta 必须是对象")
    else:
        if not isinstance(meta.get("plan_version"), str) or not meta.get("plan_version", "").strip():
            errors.append("meta.plan_version 必须是非空字符串")
        if not isinstance(meta.get("generated_at"), str) or not meta.get("generated_at", "").strip():
            errors.append("meta.generated_at 必须是非空字符串")

        examples = meta.get("examples")
        if not isinstance(examples, list) or not examples:
            errors.append("meta.examples 必须是非空数组")
        else:
            for index, example in enumerate(examples, start=1):
                prefix = f"meta.examples[{index}]"
                if not isinstance(example, dict):
                    errors.append(f"{prefix} 必须是对象")
                    continue
                url = example.get("url")
                if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                    errors.append(f"{prefix}.url 必须是 http(s) URL")
                for key in ("fixture", "note"):
                    if key in example and not isinstance(example[key], str):
                        errors.append(f"{prefix}.{key} 必须是字符串")

    fields = plan.get("fields")
    if not isinstance(fields, dict):
        errors.append("fields 必须是对象")
        return PlanValidation(tuple(errors), tuple(warnings))

    for required_field in ("title", "content"):
        if required_field not in fields:
            errors.append(f"缺少必填字段定义：{required_field}")
        elif isinstance(fields[required_field], dict) and fields[required_field].get("required") is not True:
            errors.append(f"fields.{required_field}.required 必须为 true")

    extra_fields = set(fields) - ALLOWED_FIELD_NAMES
    if extra_fields:
        warnings.append(f"存在未定义字段定义：{', '.join(sorted(extra_fields))}")

    for field_name, config in fields.items():
        prefix = f"fields.{field_name}"
        if not isinstance(config, dict):
            errors.append(f"{prefix} 必须是对象")
            continue

        extra_config = set(config) - {"candidates", "multiple", "join", "required", "transform"}
        if extra_config:
            errors.append(f"{prefix} 存在未定义配置项：{', '.join(sorted(extra_config))}")

        candidates = config.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            errors.append(f"{prefix}.candidates 必须是非空数组")
        else:
            if len(candidates) > 3:
                warnings.append(f"{prefix}.candidates 超过建议的 3 个")
            for index, candidate in enumerate(candidates, start=1):
                candidate_prefix = f"{prefix}.candidates[{index}]"
                if not isinstance(candidate, dict):
                    errors.append(f"{candidate_prefix} 必须是对象")
                    continue
                extra_candidate = set(candidate) - {"selector", "attr"}
                if extra_candidate:
                    errors.append(
                        f"{candidate_prefix} 只能包含 selector/attr，"
                        f"发现：{', '.join(sorted(extra_candidate))}"
                    )
                selector = candidate.get("selector")
                if not isinstance(selector, str) or not selector.strip():
                    errors.append(f"{candidate_prefix}.selector 必须是非空字符串")
                elif "::" in selector:
                    warnings.append(
                        f"{candidate_prefix}.selector 不应包含 ::text / ::attr，请使用 attr 字段"
                    )
                attr = candidate.get("attr", "text")
                if not isinstance(attr, str) or not ATTR_RE.fullmatch(attr):
                    errors.append(f"{candidate_prefix}.attr 非法：{attr!r}")

        multiple = config.get("multiple", False)
        if not isinstance(multiple, bool):
            errors.append(f"{prefix}.multiple 必须是布尔值")
            multiple = False

        required = config.get("required", False)
        if not isinstance(required, bool):
            errors.append(f"{prefix}.required 必须是布尔值")

        join = config.get("join")
        if join is not None and not isinstance(join, str):
            errors.append(f"{prefix}.join 必须是字符串或 null")
        if join is not None and not multiple:
            warnings.append(f"{prefix}.join 只对 multiple=true 生效")
        if field_name == "content":
            if not multiple:
                errors.append(f"{prefix}.multiple 必须为 true")
            if join is None:
                errors.append(f"{prefix}.join 必须为字符串（例如 \"\\n\"）")
        if field_name in MEDIA_FIELD_NAMES:
            if not multiple:
                errors.append(f"{prefix}.multiple 必须为 true")
            if join is not None:
                warnings.append(f"{prefix}.join 不适合图片/视频列表")

        transforms = config.get("transform", [])
        if not isinstance(transforms, list):
            errors.append(f"{prefix}.transform 必须是数组")
        else:
            for transform in transforms:
                if not isinstance(transform, str):
                    errors.append(f"{prefix}.transform 必须全部是字符串")
                    continue
                error = _validate_transform(transform)
                if error:
                    errors.append(f"{prefix}.transform：{error}")
                if transform in {"dedupe", "dedupe_media"} and not multiple:
                    warnings.append(f"{prefix}.transform 中的 {transform} 只对列表生效")
                if transform == "dedupe_media" and field_name not in MEDIA_FIELD_NAMES:
                    errors.append(f"{prefix}.transform 中的 dedupe_media 只适用于 images/videos")

            if field_name in MEDIA_FIELD_NAMES and "dedupe_media" not in transforms:
                warnings.append(f"{prefix} 建议使用 dedupe_media 合并同图不同规格")

    return PlanValidation(tuple(errors), tuple(warnings))


def _extract_candidate_values(
    selector: Selector,
    candidate: dict[str, Any],
    multiple: bool,
) -> list[str]:
    nodes = selector.css(candidate["selector"])
    attr = candidate.get("attr", "text")
    values: list[str] = []

    for node in nodes:
        if attr == "text":
            value = node.xpath("string(.)").get() or ""
        else:
            value = node.attrib.get(attr, "")
        value = value.strip()
        if not value:
            continue
        values.append(value)
        if not multiple:
            break

    return values


def _apply_scalar_transforms(value: str, transforms: list[str], base_url: str) -> str:
    value = value.strip()
    for transform in transforms:
        if transform in {"dedupe", "dedupe_media"}:
            continue
        if transform.startswith("strip_prefix:"):
            prefix = transform.split(":", 1)[1]
            if value.startswith(prefix):
                value = value[len(prefix) :]
        elif transform.startswith("unix_to_iso:"):
            timezone_name = transform.split(":", 1)[1]
            value = datetime.fromtimestamp(int(value), tz=ZoneInfo(timezone_name)).isoformat()
        elif transform == "absolute_url":
            value = urljoin(base_url, value)
        else:
            raise ValueError(f"未知 transform：{transform!r}")
        value = value.strip()
    return value


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _media_variant_key_and_score(url: str) -> tuple[str, tuple[int, int]]:
    parsed = urlsplit(url)
    match = MEDIA_SIZE_SUFFIX_RE.search(parsed.path)
    if not match:
        return url, (1, 0)

    path = parsed.path[: match.start()] + parsed.path[match.end() :]
    canonical = urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, parsed.fragment))

    if match.group(1) and match.group(2):
        score = int(match.group(1)) * int(match.group(2))
    else:
        score = 0
    return canonical, (0, score)


def _dedupe_media(values: list[str]) -> list[str]:
    groups: dict[str, list[tuple[str, tuple[int, int]]]] = {}
    order: list[str] = []

    for url in values:
        key, score = _media_variant_key_and_score(url)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((url, score))

    result: list[str] = []
    for key in order:
        best_url = max(groups[key], key=lambda item: item[1])[0]
        result.append(best_url)
    return result


def _validate_value(
    field_name: str,
    value: Any,
    multiple: bool,
    errors: list[str],
    warnings: list[str],
) -> None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return
    if isinstance(value, list) and not value:
        return

    if field_name == "title" and isinstance(value, str) and len(value) > 300:
        warnings.append("fields.title 过长（超过 300 字）")
    elif field_name == "content":
        if isinstance(value, str) and len(value) < 50:
            errors.append("fields.content 过短（少于 50 字）")
        elif isinstance(value, str):
            lines = [line.strip() for line in value.splitlines() if len(line.strip()) >= 30]
            if len(lines) != len(set(lines)):
                errors.append("fields.content 存在重复段落，可能匹配到了多个重复容器")
    elif field_name in {"author", "source"} and isinstance(value, str) and len(value) > 100:
        warnings.append(f"fields.{field_name} 过长（超过 100 字）")
    elif field_name == "source" and isinstance(value, str):
        if value in {"原创", "原创新闻", "转载", "编译"}:
            errors.append(f"fields.source 不能是标签值：{value!r}")
        elif value.startswith("来源："):
            errors.append("fields.source 仍包含“来源：”前缀，请添加 strip_prefix:来源：")
    elif field_name == "published_at" and isinstance(value, str):
        if value.isdigit() and len(value) in {10, 13}:
            errors.append("fields.published_at 看起来是 Unix 时间戳，请添加 unix_to_iso:Asia/Shanghai")
        else:
            try:
                datetime.fromisoformat(value)
            except ValueError:
                warnings.append(f"fields.published_at 不是 ISO 时间：{value!r}")
    elif field_name in MEDIA_FIELD_NAMES and isinstance(value, list):
        for url in value:
            if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                warnings.append(f"fields.{field_name} 中存在非绝对 URL：{url!r}")


def execute_plan(plan: dict[str, Any], html: str, url: str) -> ExecutionResult:
    plan_validation = validate_plan(plan)
    if not plan_validation.ok:
        return ExecutionResult(
            url=url,
            fields={},
            media=[],
            errors=plan_validation.errors,
            warnings=plan_validation.warnings,
            plan_version=(plan.get("meta") or {}).get("plan_version"),
        )

    try:
        selector = Selector(text=html)
    except Exception as exc:
        return ExecutionResult(
            url=url,
            fields={},
            media=[],
            errors=(f"HTML 解析失败：{exc}",),
            warnings=plan_validation.warnings,
            plan_version=(plan.get("meta") or {}).get("plan_version"),
        )

    fields: dict[str, Any] = {name: None for name in OUTPUT_FIELD_NAMES}
    errors: list[str] = list(plan_validation.errors)
    warnings: list[str] = list(plan_validation.warnings)

    for field_name, config in plan["fields"].items():
        if field_name in MEDIA_FIELD_NAMES:
            continue

        multiple = config.get("multiple", False)
        required = config.get("required", False)
        transforms = config.get("transform", [])
        join = config.get("join")

        values: list[str] = []
        candidate_errors: list[str] = []
        for candidate in config["candidates"]:
            try:
                values = _extract_candidate_values(selector, candidate, multiple)
            except Exception as exc:
                candidate_errors.append(f"{candidate['selector']!r}: {exc}")
                continue
            if values:
                break

        if not values:
            message = f"{field_name}: 未提取到值"
            if candidate_errors:
                message += "；" + "；".join(candidate_errors)
            if required:
                errors.append(message)
            elif candidate_errors:
                warnings.append(message)
            fields[field_name] = [] if multiple and join is None else None
            continue

        try:
            if multiple:
                transformed = [
                    _apply_scalar_transforms(value, transforms, url) for value in values
                ]
                transformed = [value for value in transformed if value]
                if "dedupe" in transforms:
                    transformed = _dedupe(transformed)
                if not transformed:
                    message = f"{field_name}: 转换后为空"
                    (errors if required else warnings).append(message)
                    fields[field_name] = "" if join is not None else []
                    continue
                fields[field_name] = join.join(transformed) if join is not None else transformed
            else:
                fields[field_name] = _apply_scalar_transforms(values[0], transforms, url)
        except (ValueError, OverflowError, OSError) as exc:
            message = f"{field_name}: transform 失败：{exc}"
            (errors if required else warnings).append(message)
            fields[field_name] = None if not multiple or join is not None else []
            continue

        _validate_value(field_name, fields[field_name], multiple, errors, warnings)

    media: list[dict[str, str]] = []
    for media_field, media_type in (("images", "image"), ("videos", "video")):
        config = plan["fields"].get(media_field)
        if not isinstance(config, dict):
            continue

        multiple = config.get("multiple", True)
        transforms = config.get("transform", [])
        values: list[str] = []
        candidate_errors: list[str] = []

        for candidate in config["candidates"]:
            try:
                values = _extract_candidate_values(selector, candidate, multiple)
            except Exception as exc:
                candidate_errors.append(f"{candidate['selector']!r}: {exc}")
                continue
            if values:
                break

        if not values:
            if candidate_errors:
                warnings.append(f"{media_field}: 未提取到值；" + "；".join(candidate_errors))
            continue

        try:
            transformed = [
                _apply_scalar_transforms(value, transforms, url) for value in values
            ]
            transformed = [value for value in transformed if value]
            if "dedupe_media" in transforms:
                transformed = _dedupe_media(transformed)
            elif "dedupe" in transforms:
                transformed = _dedupe(transformed)
        except (ValueError, OverflowError, OSError) as exc:
            warnings.append(f"{media_field}: transform 失败：{exc}")
            continue

        for value in transformed:
            if not value.startswith(("http://", "https://")):
                warnings.append(f"{media_field}: 非绝对 URL：{value!r}")
                continue
            media.append({"type": media_type, "url": value})

    return ExecutionResult(
        url=url,
        fields=fields,
        media=media,
        errors=tuple(errors),
        warnings=tuple(warnings),
        plan_version=(plan.get("meta") or {}).get("plan_version"),
    )
