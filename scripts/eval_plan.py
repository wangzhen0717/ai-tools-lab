import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from api_lab.crawler.plan import execute_plan

SCALAR_FIELDS = ("title", "description", "author", "published_at", "content", "source")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="用本地 fixtures 离线评测选择器计划")
    parser.add_argument("--plan", required=True, type=Path, help="计划 JSON 路径")
    parser.add_argument(
        "--fixtures",
        type=Path,
        default=ROOT / "data" / "fixtures" / "jiemian",
        help="fixtures 目录",
    )
    parser.add_argument(
        "--only",
        nargs="*",
        help="只评测指定文件名或 stem，例如 article_001.html 或 article_001",
    )
    return parser.parse_args()


def normalize(value: Any) -> Any:
    if isinstance(value, str):
        return " ".join(value.split())
    return value


def media_set(media: list[dict[str, Any]]) -> set[tuple[str, str]]:
    return {
        (item.get("type", ""), item.get("url", ""))
        for item in media
        if isinstance(item, dict)
    }


def compare(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    failures: list[str] = []

    for field in SCALAR_FIELDS:
        if field not in expected:
            continue
        expected_value = normalize(expected.get(field))
        actual_value = normalize(actual.get("fields", {}).get(field))
        if expected_value != actual_value:
            failures.append(
                f"{field}: 期望 {str(expected_value)[:80]!r}，实际 {str(actual_value)[:80]!r}"
            )

    if "media" in expected:
        expected_media = media_set(expected.get("media", []))
        actual_media = media_set(actual.get("media", []))
        if expected_media != actual_media:
            missing = expected_media - actual_media
            extra = actual_media - expected_media
            failures.append(
                f"media: 缺少 {len(missing)} 个，多出 {len(extra)} 个"
            )

    return failures


def main() -> int:
    args = parse_args()
    if not args.plan.exists():
        print(f"计划不存在：{args.plan}", file=sys.stderr)
        return 1
    if not args.fixtures.exists():
        print(f"fixtures 目录不存在：{args.fixtures}", file=sys.stderr)
        return 1

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    html_files = sorted(path for path in args.fixtures.glob("*.html"))
    if args.only:
        wanted = set(args.only)
        html_files = [
            path for path in html_files if path.name in wanted or path.stem in wanted
        ]
    if not html_files:
        print(f"没有找到 HTML：{args.fixtures}", file=sys.stderr)
        return 1

    total = 0
    passed = 0

    for html_path in html_files:
        expected_path = html_path.with_name(html_path.stem + ".expected.json")
        if not expected_path.exists():
            print(f"跳过 {html_path.name}：缺少 {expected_path.name}")
            continue

        total += 1
        expected_payload = json.loads(expected_path.read_text(encoding="utf-8"))
        expected = expected_payload.get("expected", expected_payload)
        html = html_path.read_text(encoding="utf-8")
        source_url = expected_payload.get("meta", {}).get("source_url", html_path.as_uri())

        result = execute_plan(plan, html, source_url)
        failures = compare(expected, result.to_dict())
        failures.extend(result.errors)

        print(f"\nfixture：{html_path.name}")
        print(f"计划版本：{result.plan_version}")
        print(f"字段：{json.dumps(result.fields, ensure_ascii=False)[:300]}")
        print(f"媒体：{len(result.media)} 项")
        if result.warnings:
            for warning in result.warnings:
                print(f"警告：{warning}")

        if failures:
            for failure in failures:
                print(f"FAIL：{failure}")
        else:
            passed += 1
            print("PASS")

    print(f"\n结果：{passed}/{total} 通过")
    return 0 if total and passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
