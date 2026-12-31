# BeeFlow

[按效果找素材和工具](workspace/docs/film-library/showcase.html) · [按作品找方法](workspace/docs/film-library/index.html) · [登记和检索](workspace/docs/film-library/README.md)

从抖音等媒体渠道的样本中提炼洞察，形成创意、脚本和分镜，再批量生成、检查和交付视频。

## 在任何项目用 BeeFlow 视频制作经验中心

**「把这次视频制作经验沉淀进 BeeFlow」** 或 **「开拍前先查 BeeFlow，按这次的镜头推荐可复用的做法」**。助手找到本文件后，直接读[共享 Skill](workspace/docs/film-library/beeflow-film-reuse/SKILL.md)和[跨项目提交与复用](workspace/docs/film-library/handoff.md)，按当前版本执行。其他项目只需能读取 BeeFlow，无需安装 Skill、写项目规则、复制模板或接入脚本。不要把归类、填表和运行命令留给用户。

从来源项目根目录调用，保持当前目录。`BF` 指向找到的 BeeFlow 根目录。本机一般与其他项目同在 `~/Developer` 下。

```sh
BF="$HOME/Developer/BeeFlow"
"$BF/beeflow" film reuse 录屏 卡顿
"$BF/beeflow" film handoff --help
```

先查[已有方法](workspace/docs/film-library/index.html)，再看本次实际文件。助手用 `film handoff new` 提炼方法或复用反馈，核对证据和相似项，封包、预检，能写入时完成接收并查回执。只能写来源项目时保留待收单，告知准确位置。只在 BeeFlow 更新规则和工具。无需保持任何会话在线。

## 在 BeeFlow 制作视频

从 BeeFlow 根目录启动 agy、Claude Code 或 Codex。三个平台共用 [协作规则](AGENTS.md) 和 [工作区索引](workspace/README.md)。切换平台时，把批次 ID 交给下一个 Agent 即可。

抖音默认使用 [Chrome DevTools](workspace/docs/douyin-chrome.md) 读取已登录的收藏页。运行 `./beeflow douyin latest` 查看最近一次快照。旧 CLI 保留为可选入口。

视频制作从[共享经验库](workspace/docs/film-library/index.html)和[复用与归档方法](workspace/docs/film-library/README.md)开始。`./beeflow film reuse` 可按风格、环节和具体问题查询。三个 Agent 在制作中和交付时用 `./beeflow film learn` 补充验证结果。

涉及镜头运动、手持道具、遮挡或局部重绘，参照[三维预演与本地视频](workspace/docs/三维预演与本地视频.md)。可从任意项目用 BeeFlow 统一核对机位、模型输入和画面保护范围。

[《共织山河》第五剪复盘](workspace/batches/20261222-douyin-crab-01/docs/共织山河-第五剪复盘.md) · [《秋汀小蟹》质感档案](workspace/batches/20261222-douyin-crab-01/artifacts/runs/autumn-look-study-01/output/秋汀小蟹-质感档案/index.html) · [短片制作工作法](workspace/docs/短片创作与复用.md) · [蜂羽映境透明水印](workspace/assets/brand/beemedia/v2/预览与用法.html)
