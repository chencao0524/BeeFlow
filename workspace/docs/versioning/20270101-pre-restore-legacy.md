# 2027-01-01 恢复 12 月 29 日主线前置记录

## 目的

将工作区恢复到 12 月 29 日主线和六个批次使用的本地制作环境。六个批次及其制品、原始素材、逐帧证据、经验库和 12 月 29 日前已有工具保留。

## 保护范围

- `workspace/batches/20261229-douyin-time-01/`
- `workspace/batches/20261229-douyin-wishes-01/`
- `workspace/batches/20261229-douyin-memory-02/`
- `workspace/batches/20261229-douyin-color-01/`
- `workspace/batches/20261229-douyin-newyear-06/`
- `workspace/batches/20261229-douyin-nanyue-01/`
- `workspace/docs/film-library/`
- 12 月 29 日前已有的抖音接入、film 复用、film 预演、film 质检和 film 交接工具
- `workspace/assets/`、`workspace/.runtime/`、`workspace/.tmp/` 与其他批次目录不在本轮删除范围

## 删除范围

删除 12 月 30 日以后新增的程序框架入口及其专属实现，包括流水线、请求路由、热点抓取、视觉研究门禁、执行看板、讲课流水线和 2027 年 1 月新增的青禾方法注册与旧版渲染框架。外部 worker、模型适配、队列启动脚本和 iCloud 归档 worker 保留。批次内同名源码和制品不删除。

## 回退点

删除前的完整代码状态保存在 Git 提交 `pre-restore checkpoint`，并打标签 `pre-restore-20270101`。删除动作使用独立提交，便于恢复或逐文件取回。

## 验证边界

恢复后只声明代码和目录边界已完成。六个批次的视频继续以各自 handoff、成片文件和审片证据为准，不把环境恢复等同于视频重新验收或平台状态变化。
