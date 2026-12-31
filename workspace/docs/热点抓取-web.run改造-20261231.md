# 热点抓取 web.run 改造记录

日期：2026-12-31

## 改造目的

BeeFlow 沙箱禁止直接 DNS 和外网连接，原 `topic_fetch.py` 使用 Python `urllib` 会在沙箱内得到 `fetch_failed`。热点抓取现在按项目边界由 Agent 通过 `web.run` 访问网页，CLI 继续负责参数、证据格式和门禁。

## 新流程

1. 运行 `./beeflow topic-run fetch ...`。
2. CLI 写入 `raw-hot-board.web-run-request.json`，其中包含平台、时间范围、每个来源的搜索词、日期和回写路径。此时快照状态为 `needs_web_run`，不能进入选题或生产。
3. Agent 读取查询计划，用 web.run 的 `search_query` 执行查询，把标题、直接 URL、检索时间和返回文本原样保存为 `web-run-response.json`。
4. 运行 `./beeflow topic-run import-web --request ... --response ... --out ...`。
5. CLI 解析名次、原词、热度单位、榜单时间和来源 URL，保存响应 SHA-256、日期覆盖、失败状态和标准快照。只有 `status=ok` 才能进入模型选题。

## 边界

- web.run 负责网络访问和搜索结果返回。
- Agent 负责选择可信榜单页，不把搜索摘要缺失的热度补成 0。
- CLI 负责确定性解析、去重、哈希、日期覆盖和状态门禁。
- `--transport direct` 仅用于宿主机诊断，沙箱默认不使用。
- 近 3 天、7 天、30 天或 90 天必须有每个请求日期的可验证证据，不能用当天页面冒充历史范围。

## 验证

- `python3 -m unittest tests.test_topic_sources -v` 通过，11 项。
- `python3 -m unittest discover -s tests -q` 通过，173 项。
- 实测默认 fetch 只生成 `needs_web_run` 请求，不触发沙箱 DNS。
- 实测 import-web 能解析普通文本、Markdown 表格和带趋势标记的 web.run 摘要，并保留哈希。
