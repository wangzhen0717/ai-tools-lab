# ai-tools-lab

用于直接调用 API 处理各类场景的方法测试项目。当前为脚手架阶段，已完成虚拟环境、依赖管理、环境变量管理与测试基础设施。

> 详细的项目解说（逐行代码、技术概念、参数含义、排错与扩展建议）见 [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md)。

## 目录结构

```
.
├── main.py                      # 程序入口 / 冒烟测试
├── src/api_lab/config.py        # 环境变量读取与校验
├── src/api_lab/llm/             # LLM HTTP 调用与 JSON 校验
├── src/api_lab/crawler/         # DOM 摘要、选择器计划校验与执行
├── src/api_lab/usecases/        # 文本抽取、选择器计划生成
├── scripts/                     # 练习与评测入口
├── plans/_template.json         # 选择器计划模板（可提交）
├── data/                        # 本地数据与 fixture（不提交）
├── tests/                       # 单元测试
├── requirements.txt             # 运行时依赖（固定版本）
├── requirements-dev.txt         # 开发依赖（含 pytest）
├── .env.example                 # 环境变量模板
├── pytest.ini                   # pytest 配置
└── docs/PROJECT_GUIDE.md        # 详细解说文档
```

## 快速开始

```bash
python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements-dev.txt

cp .env.example .env
# 编辑 .env，填入 LLM_API_KEY（DeepSeek Key）
# LLM_BASE_URL 默认 https://api.deepseek.com
# LLM_MODEL 默认 deepseek-flash

python main.py
pytest -q
```

## 选择器计划实验（界面新闻）

```bash
# 生成计划草稿（写入 data/plans/，不进 Git）
python scripts/generate_plan.py \
  --html data/fixtures/jiemian/article_001.html \
  --url https://www.jiemian.com/article/15362768.html \
  --fixture data/fixtures/jiemian/article_001.html \
  --note "含 h3 小标题的汇总型文章" \
  --output data/plans/jiemian/news_article/standard_article.json

# 离线评测
python scripts/eval_plan.py \
  --plan data/plans/jiemian/news_article/standard_article.json \
  --only article_001.html article_002.html

# 改版修复（传入旧计划）
python scripts/generate_plan.py \
  --html data/fixtures/jiemian/article_001_mutated.html \
  --url https://www.jiemian.com/article/15362768.html \
  --base-plan data/plans/jiemian/news_article/standard_article.json \
  --output data/plans/jiemian/news_article/standard_article_mutated.json
```

生成的计划先放 `data/plans/` 作为草稿；人工确认后再复制到 `plans/<site>/<page_type>/<template>.json` 并提交。`data/` 不进 Git。

Windows 激活命令：

```powershell
.venv\Scripts\Activate.ps1
```

## 安全提示

- `.env` 保存真实密钥，**不要提交到 Git**。
- 仓库中只提交 `.env.example` 模板。
- 日志与终端输出不要打印完整 Key。

## 环境

- Python 3.14.4（如遇第三方 SDK 兼容问题，可改用 Python 3.12）
- `requests==2.34.2`
- `python-dotenv==1.2.4`
- `parsel==1.12.1`
- `pytest==9.2.0`
