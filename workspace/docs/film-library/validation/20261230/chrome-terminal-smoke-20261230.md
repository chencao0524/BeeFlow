# Chrome 系统终端启动复测

- 日期：2026-12-30
- 方式：用户在 macOS 系统终端运行独立临时 Profile
- Profile：`/tmp/beeflow-hf-chrome-profile`
- 参数：`--headless=new --no-first-run --no-default-browser-check --disable-gpu --dump-dom about:blank`
- 结果：成功返回 `<html><head></head><body></body></html>`，命令回到 shell 提示符
- 观察到的警告：`CVDisplayLinkCreateWithCGDisplay failed`、`Trying to load the allocator multiple times`、`task_policy_set ... invalid argument`
- 判断：这些警告未阻止本次 Chrome 启动。当前证据证明从系统终端启动路径可用，之前的失败属于受限会话启动路径。未记录退出码，后续 HyperFrames 复跑需保留完整 JSON 输出。
