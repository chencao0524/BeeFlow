# BeeFlow 版本快照（2027-01-01）

## 目的

为当前 BeeFlow 工作区建立可回滚的 Git 快照。当前沙箱无法写入项目根目录的 `.git`，GitHub 连接对 `chencao0524/BeeFlow` 仅有读取权限，因此本次先生成本地 Git 提交和 bundle，不宣称已经推送到远端。

## 基线与快照

- 原始历史快照：项目根目录 `BeeFlow-source.bundle`
- 原始历史基线：`857684e`（`chore: ignore local source bundle`）
- 当前快照仓库：`/private/tmp/beeflow-versioned`
- 当前快照 bundle：`/private/tmp/BeeFlow-current-20270101.bundle`
- bundle SHA-256：在生成后的终端输出中核对，避免文档与新快照产生漂移
- 快照分支：`main`
- 快照提交：在生成后的终端输出中以 `git rev-parse HEAD` 为准

## 纳入范围

纳入当前源代码、脚本、服务、测试、项目规则、工作区文档、模板和方法包。保留原有历史，并把当前工作区相对原始 bundle 的变更作为新提交。

## 排除范围

批次制品、视频音频、模型运行时、缓存、外部工具仓库和临时上传文件不进入源代码版本库，包括 `workspace/batches/`、`workspace/assets/`、`workspace/.runtime/`、`workspace/third_party/`、`workspace/tools/facefusion/`、`output/`、根目录 `artifacts/`、`upload03.mp4`、`BeeFlow-source.bundle` 及缓存文件。它们继续留在本机，按批次 handoff 和制品归档管理。

## 推送条件

GitHub API 已返回 403 `Resource not accessible by integration`，仓库元数据显示当前连接 `push=false`。获得仓库写权限或在宿主机登录 GitHub 后，可执行：

```bash
git clone /private/tmp/BeeFlow-current-20270101.bundle "$HOME/Developer/BeeFlow-versioned"
cd "$HOME/Developer/BeeFlow-versioned"
git remote remove origin
git remote add origin https://github.com/chencao0524/BeeFlow.git
git push -u origin main
```

推送后再核对：

```bash
git ls-remote origin refs/heads/main
```

这一步会保留当前快照历史，不覆盖原始批次和现有工作区。
