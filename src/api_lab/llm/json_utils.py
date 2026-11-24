from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

ENTITY_TYPES = frozenset(
    {"person", "org", "product", "location", "role", "document", "event", "other"}
)
TOP_LEVEL_KEYS = frozenset({"summary", "entities", "keywords", "confidence"})


@dataclass(frozen=True)
class ValidationResult:
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()
    if lines:
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def extract_json(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("模型返回内容为空")

    cleaned = _strip_code_fence(text)
    candidates = [cleaned]

    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(cleaned[first_brace : last_brace + 1])

    for candidate in dict.fromkeys(candidates):
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data

    raise ValueError("无法从模型返回中解析出 JSON 对象")


def validate_extraction(data: dict[str, Any], source_text: str) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ValidationResult(("顶层结果必须是 JSON 对象",), ())

    extra_keys = set(data) - TOP_LEVEL_KEYS
    if extra_keys:
        warnings.append(f"存在未定义字段：{', '.join(sorted(extra_keys))}")

    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        errors.append("summary 必须是非空字符串")
    elif len(summary.strip()) > 200:
        errors.append("summary 过长（超过 200 字）")

    entities = data.get("entities")
    if not isinstance(entities, list):
        errors.append("entities 必须是数组")
    else:
        if len(entities) > 12:
            errors.append(f"entities 超过 12 个（当前 {len(entities)} 个）")

        role_count = 0
        for index, entity in enumerate(entities, start=1):
            prefix = f"entities[{index}]"
            if not isinstance(entity, dict):
                errors.append(f"{prefix} 必须是对象")
                continue

            name = entity.get("name")
            entity_type = entity.get("type")
            evidence = entity.get("evidence")

            if not isinstance(name, str) or not name.strip():
                errors.append(f"{prefix}.name 必须是非空字符串")
            elif name not in source_text:
                errors.append(f"{prefix}.name 未在原文中出现：{name!r}")

            if entity_type not in ENTITY_TYPES:
                errors.append(
                    f"{prefix}.type 非法：{entity_type!r}，允许值为 {sorted(ENTITY_TYPES)}"
                )
            elif entity_type == "role":
                role_count += 1

            if not isinstance(evidence, str) or not evidence.strip():
                errors.append(f"{prefix}.evidence 必须是非空字符串")
            elif evidence not in source_text:
                errors.append(f"{prefix}.evidence 不是原文中的连续片段：{evidence!r}")
            elif len(evidence) > 100:
                errors.append(f"{prefix}.evidence 过长（超过 100 字）")
            elif len(evidence) > 50:
                warnings.append(f"{prefix}.evidence 超过建议的 50 字")

        if role_count > 3:
            warnings.append(f"role 类型实体超过建议的 3 个（当前 {role_count} 个）")

    keywords = data.get("keywords")
    if not isinstance(keywords, list):
        errors.append("keywords 必须是数组")
    else:
        if not 1 <= len(keywords) <= 8:
            errors.append(f"keywords 数量应为 1-8 个（当前 {len(keywords)} 个）")

        seen: set[str] = set()
        for index, keyword in enumerate(keywords, start=1):
            if not isinstance(keyword, str) or not keyword.strip():
                errors.append(f"keywords[{index}] 必须是非空字符串")
                continue
            if keyword in seen:
                errors.append(f"keywords 存在重复项：{keyword!r}")
                continue
            seen.add(keyword)
            if keyword not in source_text:
                warnings.append(f"keywords 未在原文中直接出现：{keyword!r}")

    confidence = data.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        errors.append("confidence 必须是 0-1 之间的数字")
    elif not 0 <= confidence <= 1:
        errors.append(f"confidence 超出范围：{confidence}")

    return ValidationResult(tuple(errors), tuple(warnings))
