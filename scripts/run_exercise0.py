import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from api_lab.usecases.extract_answer import extract_answer

DEFAULT_SAMPLE = ROOT / "data" / "samples" / "exercise0_answer.txt"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="练习 0：从一篇文本中抽取摘要、实体和关键词"
    )
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=DEFAULT_SAMPLE,
        help="输入文本路径",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    path = args.path

    if not path.exists():
        print(f"文件不存在：{path}", file=sys.stderr)
        return 1

    text = path.read_text(encoding="utf-8").strip()
    is_placeholder = text.startswith("<<") and text.endswith(">>")
    if not text or is_placeholder or len(text) < 50:
        print(
            f"请先在 {path} 中粘贴一篇真实的网页正文（纯文本，至少 50 字）。",
            file=sys.stderr,
        )
        return 1

    started = time.perf_counter()
    try:
        result, meta = extract_answer(text)
    except (RuntimeError, ValueError) as exc:
        print(f"失败：{exc}", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - started

    print(f"文件：{path}")
    print(f"字符数：{len(text)}")
    print(f"尝试次数：{meta.attempts}")
    print(f"耗时：{elapsed:.1f}s")
    print("JSON：合法")
    print("校验：通过")
    if meta.warnings:
        print("警告：")
        for warning in meta.warnings:
            print(f"  - {warning}")
    else:
        print("警告：无")
    if meta.usage:
        print(f"Token：{json.dumps(meta.usage, ensure_ascii=False)}")
    print()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
