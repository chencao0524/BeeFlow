# BeeFlow 抖音只读同步

> 归档方案。当前默认使用 [Chrome](douyin-chrome.md)，旧 CLI 定时任务已停用。

## 日常使用

在 BeeFlow 根目录运行以下命令。agy、Claude Code、Codex 共用项目中的脱敏快照，无需各自登录。时间为 UTC，北京时间加 8 小时。

```bash
./beeflow douyin cli status
./beeflow douyin cli insights
./beeflow douyin cli favorites
./beeflow douyin cli videos
./beeflow douyin cli diagnosis
```

status 显示最近尝试和最近成功时间。insights 汇总首屏及本机历史唯一 ID 数。favorites、videos 输出字段覆盖和匹配统计。diagnosis 读取上次前台对照，不能当作实时结果。超过 1 小时会提示历史快照。失败、进行中或时间不对应时不要引用旧结果作为新数据。

## 首次部署

需要在原登录账号的 Mac 终端执行，使用已安装的 ~/.local/bin/douyin-open-cli 和系统 Python 3.9 或更新版本，无需 sudo。

```bash
cd /Users/chencao/Developer/BeeFlow
/usr/bin/python3 -I scripts/douyin-service.py install
```

安装先运行一次诊断，成功后注册当前用户的 local.beeflow.douyin。首次后台验证最多等待 120 秒。成功时输出“后台验证通过”，失败会尝试撤销任务并保留已有报告。前台报告成功且 status 显示 scheduled、ok 才能确认首次后台访问。再观察下一周期和重新登录后的时间戳，验证持续运行。默认每 30 分钟，可在安装命令后加 --minutes 60 等参数，范围 15 至 1440。Mac 休眠或用户退出时不保证准时运行。

如需提前刷新，可在当前用户会话运行 `launchctl kickstart gui/$(id -u)/local.beeflow.douyin`，随后核对 status 的完成时间是否前进。该操作仍遵守失败退避，命令退出不代表同步完成。

## 管理与恢复

从项目根目录按需执行单条命令。

| 命令 | 作用 |
| --- | --- |
| `/usr/bin/python3 -I scripts/douyin-service.py status` | 检查 launchd 注册状态 |
| `/usr/bin/python3 -I scripts/douyin-service.py once` | 立即同步一轮，可在未安装时前台运行 |
| `/usr/bin/python3 -I scripts/douyin-service.py diagnose` | 运行一轮并以相同时间上界对比 5、1、2 条收藏 |
| `/usr/bin/python3 -I scripts/douyin-service.py uninstall` | 停止并移除本任务和安装副本，保留历史与钥匙串 |

AUTH_REQUIRED 时在原终端执行 `~/.local/bin/douyin-open-cli auth login`，扫码后运行 once。未安装成功则重新 install。授权缺失自动退避 6 小时，其他查询失败退避 30 分钟至 4 小时。状态文件记录最早重试时间，无系统推送。升级服务先卸载再安装，移动项目目录前先卸载。只更新仓库代码不会更新已安装的后台副本。

## 数据边界

- 采集每类最新一页，请求量为 5，不自动遍历全部收藏。HasMore 表示仍有后页，详情为空也可能有后页。仅按有效正整数 ID 比对。Id 和 GroupId 的交集数是候选匹配，不能单凭计数推断具体对应关系。相同文本或分享链接只是辅助线索。
- 诊断额外比较两次较小查询，输出 ID 是否为零、有效值数量和文本、链接重合数量。不会用猜测的 ID 调用接口。
- 每轮结果写在 [接入批次](../batches/20261222-douyin-access-01/handoff.md) 的 artifacts/snapshots/。status.json 为最近尝试，latest.json 为最近成功，带时间的文件为历史。历史未设置自动清理。仅同步统计，不存私人正文、分享链接、真实 ID 或凭据。统计覆盖无法直接支持脚本内容分析。
- 服务副本、退避状态和 SQLite 放在 ~/Library/Application Support/BeeFlow/douyin/。数据库使用本地密钥对 ID 生成不可直接读出的代号，按来源去重，保留首次和末次发现时间。历史唯一数按本机服务累计，切换账号会混合计数，不代表当前账号总数。首版限定一个账号。
- 服务不监听端口，不读取工作区命令。任务文件在 ~/Library/LaunchAgents/local.beeflow.douyin.plist。源码见[采集器](../../services/douyin.py)、[安装管理](../../scripts/douyin-service.py)及[读取入口](../../beeflow)。测试命令为 `/usr/bin/python3 -B -m unittest discover -s tests -v`。

## 逐页核查和主动选样

在已登录抖音的 Mac 终端运行一次 `/usr/bin/python3 -I scripts/douyin-sample.py`。不改后台服务。先读最近 5 个收藏名额，若有未匹配 ID，按游标串行抽查，每页 1 条，最多 5 页。无后页、游标单位异常或未推进时停止。诊断只统计与首屏重合的 ID，不保存原始 ID。若出现账号授权错误，回到原登录终端处理。

本机预览可用条目后，回车仅做对照。输入序号选择一条后，允许把该条标题、文案、发布时间、四项计数和封面宽高保存到共享工作区供内部分析。另选 y 时调用一次官方 video text，只保存结果状态，不存文稿。选样不授权复制、发布或下载第三方素材。文案可能含私人信息，选择前请确认可分享。原始链接字段、封面地址和账号标识不入库。

运行 `./beeflow douyin cli coverage` 查看最后一次逐页核查，运行 `./beeflow douyin cli samples` 查看选定样本的文字特征和开场实验建议。数据在批次 artifacts/selection/，与自动快照分开。样本只表示一次观察，多次选同一条不会自动合并。文本信号来自规则匹配，不能代替观看、听取或效果评估。参见[创意实验设计](../batches/20261222-douyin-access-01/docs/insights.md)。
