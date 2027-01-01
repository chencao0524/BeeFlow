# BeeFlow 项目级保留范围

## 项目级保留

- 根规则、精简工作区索引和恢复记录
- `beeflow` 的 legacy、film 和 douyin 入口
- `scripts/film.py`、`film_assets.py`、`film_handoff.py`、`film_library.py`、`film_package.py`、`film_preflight.py`、`film_guide.py`、`film_previz.py`、`film_qa.py`、`film_surface.py`、`film_ltx.py`、`film_ltx_set.py`
- `scripts/qinghe_legacy/`、旧版青禾渲染和封面、混音、试片回执工具
- 抖音只读服务、共享 film library、品牌素材、film 模板和必要测试
- external LTX、TTS、PM TTS、iCloud archive worker 及其启动脚本
- 六个 12 月 29 日批次与 `workspace/batches/` 内的其他本机制品
- 旧法 v1.2 方法说明和必要的创意、分镜、审片、发布规则

## 剥离范围

- 12 月 30 日以后新增的统一生产流水线、请求路由、热点抓取、视觉研究门禁、执行日志、看板和方法注册器
- 课件视频生产脚本、课件模板和课件专属方法包
- hosted infographic、gpu-video、lecture-ppt 等非旧法方法包
- 只服务后续自动框架的流程审计、流程图、独立性分析和旧实验说明
- `workspace/docs/methods/` 中除 `qinghe-legacy-direct-v1.2/` 以外的内容

## 保护边界

- 六个批次不删除，不移动，不改写原始素材和用户版本。
- `workspace/assets/`、`workspace/.runtime/` 和外部 worker 保留。
- 删除前完整代码可从 `pre-restore-20270101` 标签恢复。
