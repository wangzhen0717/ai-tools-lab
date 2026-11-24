import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from api_lab.usecases.generate_plan import PlanGenerationError, generate_plan

DEFAULT_OUTPUT = ROOT / "data" / "plans" / "jiemian" / "news_article" / "standard_article.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="用 LLM 生成 HTML 选择器计划")
    parser.add_argument("--html", required=True, type=Path, help="本地 HTML 文件")
    parser.add_argument("--url", required=True, help="页面 URL，用于示例和相对链接")
    parser.add_argument("--site", default="jiemian")
    parser.add_argument("--page-type", default="news_article")
    parser.add_argument("--template", default="standard_article")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--plan-version", default="v1")
    parser.add_argument("--fixture", help="可选：本地 fixture 路径，写入 meta.examples")
    parser.add_argument("--note", help="可选：示例页面备注")
    parser.add_argument("--base-plan", type=Path, help="可选：上一版计划，用于修复")
    parser.add_argument("--max-attempts", type=int, default=2)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.html.exists():
        print(f"HTML 文件不存在：{args.html}", file=sys.stderr)
        return 1

    html = args.html.read_text(encoding="utf-8")
    example = {"url": args.url}
    if args.fixture:
        example["fixture"] = args.fixture
    if args.note:
        example["note"] = args.note

    previous_plan = None
    if args.base_plan:
        if not args.base_plan.exists():
            print(f"旧计划不存在：{args.base_plan}", file=sys.stderr)
            return 1
        previous_plan = json.loads(args.base_plan.read_text(encoding="utf-8"))

    try:
        plan, meta = generate_plan(
            html,
            args.url,
            site=args.site,
            page_type=args.page_type,
            template=args.template,
            examples=[example],
            plan_version=args.plan_version,
            previous_plan=previous_plan,
            max_attempts=args.max_attempts,
        )
    except PlanGenerationError as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        for detail in exc.details:
            print(f"- {detail}", file=sys.stderr)
        return 1
    except (RuntimeError, ValueError) as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    execution = meta["execution"]
    print(f"计划已保存：{args.output}")
    print(f"尝试次数：{meta['attempts']}")
    print(f"DOM 摘要字符数：{meta['outline_chars']}")
    print(f"执行错误：{len(execution['errors'])}")
    print(f"执行警告：{len(execution['warnings'])}")
    for warning in meta["warnings"]:
        print(f"  - {warning}")
    if meta.get("usage"):
        print(f"Token：{json.dumps(meta['usage'], ensure_ascii=False)}")
    print()
    print(json.dumps(execution, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
