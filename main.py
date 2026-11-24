import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from api_lab.config import get_llm_config


def main() -> None:
    try:
        config = get_llm_config()
    except RuntimeError as exc:
        print(exc)
        return

    print(
        f"LLM 配置读取正常：model={config.model}，"
        f"base_url={config.base_url}，Key 长度 {len(config.api_key)}。"
    )


if __name__ == "__main__":
    main()
