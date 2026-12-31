# 抖音官方 CLI 能力核查

2026-12-22 · Codex · 桌面调研，未安装、未登录、未调用账号数据。适用对象为 douyin-open-cli。

[官方版本接口](https://open.douyin.com/api/douyin/v1/cli/version/) 当日返回 latest_version 为 1.0.12，err_no 为 0。接口会更新。[官方安装指南](https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/douyin-open-cli-installation-guide.md) 提供安装、扫码和作品列表示例。完整命令范围依据[小众软件逐版核对](https://www.appinn.com/douyin-cli-47-to-9)及[授权账号实测记录](https://xinqai.com/posts/douyin-open-cli-guide/)。

| 公开命令 | BeeFlow 可用方向 |
| --- | --- |
| video list | 获取本人已发布作品，按标题、文案建立复盘样本 |
| user favorites | 获取本人收藏列表，作为人工选样入口 |
| video text、video parse | 获取或解析本人发布的作品文本，两者共用接口。不能据此假设可解析收藏中的他人作品 |
| auth login、auth status、auth logout、self update、help | 授权、状态、退出、升级和帮助 |

首发的全站搜索、评论读写、投稿、历史记录及 AI 分身管理已从这个版本的公开命令移除。未见热榜、竞品账号批量跟踪、成片生成接口。[开放接口使用说明](https://lf3-cdn-tos.draftstatic.com/obj/ies-hotsoon-draft/microapp/86028a46-aa98-44d8-96eb-7b6add11cbe9.html) 涵盖的授权范围更广，并禁止批量营销与骚扰等行为。

## 下一步验证

1. 接入前先核查版本及各命令帮助。获得账号授权后先查少量本人作品和收藏，核对 ID、链接、时间、标题、互动计数、分页及缺失字段。
2. 用本人作品对照 text 和 parse 的输出，区分描述、口播转写与时间戳。未核实播放量、完播率、留存等字段前，不据此设计排名。
3. 收藏样本带有选择偏差，仅用于创意参考。全站趋势另找有授权的数据源，视频制作和发布分别接入。共享记录只保留必要的脱敏字段。
