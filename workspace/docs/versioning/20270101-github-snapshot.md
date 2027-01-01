# BeeFlow 版本快照（2027-01-01）

## 目的

为当前 BeeFlow 工作区建立可回滚的 Git 版本，并推送到 `https://github.com/chencao0524/BeeFlow`。本次保留原始历史和本机批次制品，源码、脚本、测试、方法包和工作区文档进入 Git。

## 当前远端状态

- 远端分支：`main`
- 当前远端提交：`614484ca2e2950e9c859a018ac0064b58593bc39`
- 当前快照提交：`dacd7a5ec38731824f0477766a24b52c88121453`
- 当前快照标签：`snapshot-20270101-current`
- 原先的快照标签：`snapshot-20270101`，保留不覆盖
- 本地工作区已绑定 `origin` 并跟踪 `main`

## 本地 bundle

- 文件：`BeeFlow-current-20270101.bundle`
- SHA-256：`92647b0d3f1941449ceac0319a8be22e2790dc2e0ea56e4e013864234392a4ad`
- bundle 包含 `main` 和 `snapshot-20270101`，可用于离线恢复

恢复方式：

```bash
git clone "$HOME/Developer/BeeFlow/BeeFlow-current-20270101.bundle" "$HOME/Developer/BeeFlow-rollback"
cd "$HOME/Developer/BeeFlow-rollback"
git log --oneline --decorate -5
```

## 纳入范围

纳入当前源代码、脚本、服务、测试、项目规则、工作区文档、模板和方法包。保留原有历史，并把当前工作区相对原始 bundle 的变更作为新提交。

## 排除范围

批次制品、视频音频、模型运行时、缓存、外部工具仓库和临时上传文件不进入源代码版本库，包括 `workspace/batches/`、`workspace/assets/`、`workspace/.runtime/`、`workspace/third_party/`、`workspace/tools/facefusion/`、`output/`、根目录 `artifacts/`、上传文件和本地 bundle。它们继续留在本机，按批次 handoff 和制品归档管理。

## 验证

- `git ls-remote origin refs/heads/main` 已回读到 `614484ca2e2950e9c859a018ac0064b58593bc39`
- `git ls-remote origin refs/tags/snapshot-20270101-current` 已回读到当前快照标签
- 从 bundle 克隆后能读取 `snapshot-20270101`
- 本地工作区 `git status` 已清洁
