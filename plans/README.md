# 选择器计划

- `_template.json`：计划格式模板，可以复制修改。
- 模型生成的草稿放在 `data/plans/`，该目录不进 Git。
- 人工确认后的计划放到 `plans/<site>/<page_type>/<template>.json`，再提交到 Git。
- 每份计划至少保留一个示例页面的 `url`，方便人工溯源。
- `images` / `videos` 使用 `dedupe_media`，合并同一张图的不同规格 URL。
