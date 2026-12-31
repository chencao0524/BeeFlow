# HyperFrames GitHub 免费本地模板调研

- 调研日期：2026-12-30
- 范围：GitHub 公开仓库，只读检查
- 目标：筛选适合 BeeFlow HyperFrames 工程的免费、本地可用视频模板
- 当前状态：未下载、未安装、未渲染，不改变现有工程

## 结论

有合适候选，但需要区分两种情况。

1. **可直接作为本地离线样板**
   - HyperFrames 官方 `path-traced-3d`
2. **适合作为模板来源，先把 CDN、字体和外部素材本地化后再纳入经验库**
   - `nexu-io/html-video`
   - `nateherkai/herk-edit-kit`
   - HyperFrames 官方 2D examples

Cloudflare、Vercel、Modal 版本属于云端部署模板，不纳入本地离线模板清单。

当前已将 `path-traced-3d` 的完整源文件和 vendor bundle 保存到本地快照，HyperFrames lint 通过。Chrome 运行检查在当前沙箱中被 SIGABRT 终止，因此仍保留“实际预览与 MP4 导出待验”状态。

## 首选清单

| 优先级 | 仓库/模板 | 适合内容 | 许可证 | 离线状态 | 处理建议 |
|---|---|---|---|---|---|
| A | [heygen-com/hyperframes `path-traced-3d`](https://github.com/heygen-com/hyperframes/tree/main/registry/examples/path-traced-3d) | 产品材质、物体展示、空间感 3D 片段 | HyperFrames Apache-2.0，内置 Three 相关依赖为 MIT | **可直接离线**。入口和 three-path-tracer 均在仓库内，vendor README 明确说明无需网络 | 先做本机试渲染，适合作为 3D 物件镜头模板 |
| A- | [nexu-io/html-video](https://github.com/nexu-io/html-video) 中的 `frame-data-chart-nyt`、`frame-decision-tree`、`frame-glitch-title`、`frame-product-promo`、`frame-vignelli` | 信息图、解释型短片、产品演示、标题动效、竖屏社媒 | 主要模板为 Apache-2.0，`frame-product-promo-30s` 为 MIT 派生 | **本地渲染架构可用，但提交版本有 CDN/Google Fonts 依赖** | 复制到 BeeFlow 后把 GSAP、Tailwind 和字体 vendoring 到工程，移除外部 MP4 或重新登记素材 |
| A- | [nateherkai/herk-edit-kit](https://github.com/nateherkai/herk-edit-kit) | 短视频动效卡、深色网格纸、玻璃弹出层、标题和过渡 | 主仓库 MIT。AIS 品牌资产及第三方字体/素材另有限制 | **启动样例可本地跑，完整库需本地化字体和外部依赖** | 适合作为短视频卡片库。去掉 AIS 品牌资产，先只取通用卡片和场景模板 |
| B | [heygen-com/hyperframes 官方 examples](https://github.com/heygen-com/hyperframes/tree/main/registry/examples) 中的 `decision-tree`、`kinetic-type`、`nyt-graph`、`play-mode`、`product-promo`、`swiss-grid`、`vignelli`、`warm-grain` | 解释图、动态图表、排版、产品演示、社媒视觉 | HyperFrames Apache-2.0 | **多数需要本地化**。检查到 GSAP CDN、Google Fonts 或外部媒体 | 可作为官方风格基线，不直接标记为离线合格 |

## 具体推荐

### 1. 信息图主线

优先从 `nexu-io/html-video` 取下面几类，改成 BeeFlow 的本地模板：

- `frame-data-chart-nyt`：动态图表和数据解释
- `frame-decision-tree`：流程、判断、知识解释
- `frame-glitch-title`：开头标题和转场
- `frame-product-promo`：产品或功能演示
- `frame-vignelli`：竖屏社媒排版

这些模板与 HyperFrames 的 HTML/CSS/JavaScript 时间线方式匹配，适合先做 9:16 信息图、科技解释和产品演示。当前提交版本中发现 CDN Tailwind、CDN GSAP 或 Google Fonts，需先本地化才能进入“离线可用”清单。

### 2. 短视频动效卡片

`herk-edit-kit` 更适合做可复用的短视频卡片和包装层。它提供深色网格纸和左侧玻璃弹出层两种场景，以及大量 motion-graphics cards。启动样例不需要素材或 API key，适合先在本机验证。完整使用时需：

- 移除 AIS 品牌元素
- 固定并随项目保存字体
- 检查所有卡片是否还引用 Google Fonts 或其他 CDN
- 只保留无需 ElevenLabs、Kie 等可选云服务的本地路径
- 每个最终模板补充来源、许可证和本地渲染证据

### 3. 3D 物件镜头

官方 `path-traced-3d` 是当前发现的最接近“开箱即可离线”的样例。它自带本地 vendor 依赖，可作为产品材质、物体旋转、空间光影镜头的起点。它不替代 2D 信息图模板，建议单独归类为“3D 视觉模板”。

## 明确排除

| 仓库 | 排除原因 |
|---|---|
| [hyperframes-cloudflare-template](https://github.com/heygen-com/hyperframes-cloudflare-template) | 渲染链路依赖 Cloudflare Container、R2 和付费计划，不属于本地离线模板 |
| [hyperframes-vercel-template](https://github.com/heygen-com/hyperframes-vercel-template) | 渲染 API 依赖 Vercel Sandbox、环境变量和 Vercel Blob，不属于本地离线模板 |
| [hyperframes-modal-template](https://github.com/heygen-com/hyperframes-modal-template) | 依赖 Modal 部署和按量计费云服务，不属于本地离线模板 |
| `nexu-io/html-video` 中仍引用外部字体、CDN 或外部 MP4 的原始模板 | 先本地化或替换素材，完成实际离线渲染后再登记为合格模板 |

## 离线合格判定

后续纳入经验库前逐个完成以下检查：

1. 断网状态能打开模板并完成 HyperFrames 预览。
2. 断网状态能导出 MP4，不访问 CDN、Google Fonts、云端 API 或外部存储。
3. 依赖、字体、图片、视频、音频均有本地路径和许可证记录。
4. `ffprobe` 能读到完整视频流，实际播放器能正常回放。
5. 记录模板仓库、具体目录、许可证、固定版本或 commit、改动、渲染命令、输出文件和验证结果。

## 备注

本轮通过 GitHub API 和用户系统终端，将选定的风格和模板保存到 `workspace/third_party/hyperframes-templates/20261230/`，并把 6 个视频模板与 2 个视觉风格登记到 `workspace/docs/film-library/resources/hyperframes-github-20261230.json`。已重建素材橱窗与案例页。它们目前均为“已下载、待离线验证”，仍需补齐字体、Tailwind、外部视频并完成断网预览、MP4 导出、ffprobe 和回放后，才能进入可先试用。

## 视觉风格与视频模板的分层

视觉风格和视频模板分别登记。风格描述视觉语言、色彩、材质、字体、构图和节奏。模板描述可执行的 HTML/CSS/JavaScript 结构、镜头时长、动画时间线、素材插槽和可调参数。

### GitHub 上适合 BeeFlow 的视觉风格

| 风格 | GitHub 参考 | 视觉特征 | 适合选题 | 可配模板 |
|---|---|---|---|---|
| Swiss Grid / Vignelli | [HyperFrames swiss-grid](https://github.com/heygen-com/hyperframes/tree/main/registry/examples/swiss-grid)、[vignelli](https://github.com/heygen-com/hyperframes/tree/main/registry/examples/vignelli) | 网格、留白、黑白或单色强调、几何排版 | AI 工具解释、流程、步骤、方法论 | `frame-decision-tree`、`frame-vignelli`、标题卡 |
| NYT 编辑部数据风格 | [frame-data-chart-nyt](https://github.com/nexu-io/html-video/tree/main/templates/frame-data-chart-nyt) | 米白纸张、衬线标题、红色重点、等宽数据标记 | 热点数据、趋势解释、账号运营数据 | `frame-data-chart-nyt`、数据图表 |
| Warm Grain / 纸张质感 | [HyperFrames warm-grain](https://github.com/heygen-com/hyperframes/tree/main/registry/examples/warm-grain) | 暖色底、纸张纹理、颗粒、柔和动效 | 生活方式、文化、记忆、情绪型内容 | `frame-warm-grain`、图片卡片、片尾 |
| Kinetic Type / Glitch | [HyperFrames kinetic-type](https://github.com/heygen-com/hyperframes/tree/main/registry/examples/kinetic-type)、[frame-glitch-title](https://github.com/nexu-io/html-video/tree/main/templates/frame-glitch-title) | 字体运动、切入切出、轻微故障和节奏冲击 | 热点开场、反常识标题、短促信息 | `frame-glitch-title`、标题入场、转场 |
| Glass Studio / Dark Grid | [Herk Edit Kit](https://github.com/nateherkai/herk-edit-kit) | 深色网格纸、玻璃卡片、边缘高光、信息分层 | AI 制作流程、后台数据、工具演示、教程 | Herk 场景模板、动效卡、弹窗卡 |
| Electric Studio / Product Demo | [html-video templates](https://github.com/nexu-io/html-video/tree/main/templates) 中的 `frame-electric-studio`、`frame-product-promo` | 深色背景、亮色光带、产品聚焦、镜头感 | 产品功能、品牌演示、发布预告 | `frame-product-promo`、`frame-electric-studio` |
| 3D Material / Path Traced | [HyperFrames path-traced-3d](https://github.com/heygen-com/hyperframes/tree/main/registry/examples/path-traced-3d) | 材质、反射、阴影、空间旋转 | 产品材质、结构拆解、物体展示 | `path-traced-3d`、3D 物件镜头 |

### 建议的第一批组合

| 组合 | 风格 | 模板 | 适合 BeeFlow |
|---|---|---|---|
| A | Swiss Grid | Decision Tree + Data Chart | 热点解释、步骤拆解、运营数据 |
| B | NYT 编辑部数据 | Data Chart NYT | 高互动作品拆解、趋势数据、账号复盘 |
| C | Dark Grid + Glass | Herk 场景 + 动效卡 | AI 视频制作、工具流程、后台演示 |
| D | Warm Grain | Warm Grain + 图片卡片 | 生活方式、文化记忆、柔和故事 |
| E | Electric Studio | Product Promo | 产品功能和服务演示 |
| F | 3D Material | Path Traced 3D | 产品结构、材质、空间镜头 |

同一条片可以采用一个主视觉风格，再搭配多个视频模板。当前建议每条片只选一个主风格，标题卡、数据卡和片尾沿用同一套颜色、字体和间距，避免风格在镜头之间跳变。

### Herk Edit Kit 里另外两套可参考风格

GitHub 的 `style-library/registry.json` 目前登记了两套风格和 406 张动效卡，适合作为风格参考和卡片来源。两套都标为 draft，AIS 品牌色、品牌资产和第三方字体需要单独核对，不能直接当作 BeeFlow 的品牌规范。

- **Vox Explainer**。暖纸张、旧版画或半色调图片、粗衬线标题、蓝色视觉锚点、手绘箭头和剪纸式分层。适合热点解释、科普、历史和文化题材。
- **Kallaway**。深色冷色背景、蓝色极光光晕、玻璃卡片、边缘发光和数据胶囊。适合 AI 工具、产品功能、后台数据和创作者教程。

这两套属于视觉风格库。`dark-graph-paper-template` 和 `left-glass-popout` 属于可直接复制的场景模板。动效卡再按 `section`、`title`、`transition`、`data` 等用途组合。
