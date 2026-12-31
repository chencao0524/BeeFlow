# 信息图选型 · 2026-12-26

[当前选型与工程入口](../视频生产架构.md) · 新二维项目优先 HyperFrames。下表保留首轮调研记录，工具是否已跑通以实测记录为准。

[HyperFrames GitHub 模板调研（2026-12-30）](HyperFrames-GitHub模板调研-20261230.md) · 已保存选定源文件和风格快照，完整离线验证待补。

[本地 HyperFrames 风格与模板快照](../../third_party/hyperframes-templates/20261230/README.md)

[12 月 28 日实拍与框架使用记录](实拍与框架使用记录.md) · 哪些框架进入了成片，哪些只参考方法，怎样按动作找回同一段素材。

GitHub 首轮采集。以下 30 项含框架、库和配套工具，按镜头选用。末列为读取的 README 文件 blob 短标识，不代表发行版本。用途和风险是选型建议，尚未在本批次渲染。后续按题继续检索，采用时另记锁定版本、依赖和授权。
 
| 上游 | 适合镜头 | 小样先查 | README |
|---|---|---|---|
| [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) | HTML 时间轴与字幕|逐帧跳转核对字体加载 | `889aa140f1` |
| [antvis/Infographic](https://github.com/antvis/Infographic) | 关系图与流程图|删掉模板装饰，检查标签遮挡 | `916754d299` |
| [motion-canvas/motion-canvas](https://github.com/motion-canvas/motion-canvas) | 旁白同步的矢量动画|核对停顿和时间点 | `446c8db1aa` |
| [mrdoob/three.js](https://github.com/mrdoob/three.js) | 球视角和轨道镜头|核对透视与裁切 | `7237aa514f` |
| [d3/d3](https://github.com/d3/d3) | 刻度、路径、速度曲线|核对坐标域与单位 | `cf409a546f` |
| [ManimCommunity/manim](https://github.com/ManimCommunity/manim) | 几何证明与数学变换|检查公式和投影 | `2d272267cd` |
| [remotion-dev/remotion](https://github.com/remotion-dev/remotion) | React 批量视频合成|先核对团队商业许可与渲染成本 | `201be69a62` |
| [apache/echarts](https://github.com/apache/echarts) | 常规统计图与多轴图|关闭多余图例，核对轴起点 | `35164a15e3` |
| [vega/vega-lite](https://github.com/vega/vega-lite) | 同数据多图比较|固定域与排序 | `71db9bab05` |
| [observablehq/plot](https://github.com/observablehq/plot) | 快速探索分布|静态图需另编排时间 | `7e1eb0b59c` |
| [visgl/deck.gl](https://github.com/visgl/deck.gl) | 大规模地理点线层|抽样检查坐标与精度 | `ab14539b8a` |
| [maplibre/maplibre-gl-js](https://github.com/maplibre/maplibre-gl-js) | 矢量底图与路线|底图、署名及地图合规另核 | `003feca171` |
| [CesiumGS/cesium](https://github.com/CesiumGS/cesium) | 地球与地形远景|瓦片授权、空间尺度另核 | `7e0d6e0a3d` |
| [pixijs/pixijs](https://github.com/pixijs/pixijs) | 二维粒子与精灵|逐帧固定随机性 | `79984b916c` |
| [BabylonJS/Babylon.js](https://github.com/BabylonJS/Babylon.js) | 三维材质与交互场景|检查离线资源和光照 | `dae9a1a73c` |
| [pmndrs/react-three-fiber](https://github.com/pmndrs/react-three-fiber) | React 复用三维部件|检查组件更新与帧同步 | `d14eaf7e89` |
| [airbnb/lottie-web](https://github.com/airbnb/lottie-web) | 矢量图标动效回放|抽查遮罩与字体兼容 | `98de95b945` |
| [mathjax/MathJax](https://github.com/mathjax/MathJax) | 复杂公式排版|先等字体与排版就绪 | `bba809fe85` |
| [KaTeX/KaTeX](https://github.com/KaTeX/KaTeX) | 短公式与数值标注|核对支持的命令 | `136aa4d167` |
| [rough-stuff/rough](https://github.com/rough-stuff/rough) | 手绘解释线条|测量线保持精确 | `954b9b3ad5` |
| [paperjs/paper.js](https://github.com/paperjs/paper.js) | 贝塞尔路径与裁切|检查曲线自交 | `938e555dfe` |
| [processing/p5.js](https://github.com/processing/p5.js) | 生成式纹理与波形|固定种子及模拟步长 | `b243c9a478` |
| [theatre-js/theatre](https://github.com/theatre-js/theatre) | 关键帧和机位调度|回读镜头端点与缓动 | `6a0cf34cf9` |
| [blender/blender](https://github.com/blender/blender) | 微距材质与物理灯光|先测渲染耗时与噪点 | `b84e8622c8` |
| [svgdotjs/svg.js](https://github.com/svgdotjs/svg.js) | 精确矢量分层|核对变换中心 | `e02fcd1039` |
| [fabricjs/fabric.js](https://github.com/fabricjs/fabric.js) | 图形编辑和素材拼版|检查缩放后的清晰度 | `47027a59e0` |
| [konvajs/konva](https://github.com/konvajs/konva) | 多层画布与标注|验证像素比和导出 | `cb018368db` |
| [plotly/plotly.js](https://github.com/plotly/plotly.js) | 科学曲线与三维图表|验证导出与标尺 | `03b8b4bc43` |
| [openscad/openscad](https://github.com/openscad/openscad) | 参数化剖面与部件|统一尺寸后转入渲染器 | `68e05c3ecd` |
| [godotengine/godot](https://github.com/godotengine/godot) | 实时三维场景与仿真预演|核对固定步长和录制帧率 | `aa4bc5f484` |

## 本地采集
以下为供查阅的文本快照和图标原件，未安装或自动执行。Skill 相关依赖和附属参考需按实际任务另查。采用时连同许可核对署名，框架许可不覆盖外部字体、音乐、模型和地图。

- [hyperframes-SKILL.md.txt](hyperframes-SKILL.md.txt) · [上游](https://github.com/heygen-com/hyperframes/blob/main/skills/hyperframes/SKILL.md) · `bcc66d0529b5247e78399c28d427bf8af8f52895`
- [hyperframes-LICENSE](hyperframes-LICENSE) · [上游](https://github.com/heygen-com/hyperframes/blob/main/LICENSE) · `ae06b37e1c5116ccfaa615ac25ec1aabf5658d8c`
- [Infographic-SKILL.md.txt](Infographic-SKILL.md.txt) · [上游](https://github.com/antvis/Infographic/blob/main/skills/infographic-creator/SKILL.md) · `cadecd788fc891869eeeec0de9d5a3ea1b3a551d`
- [Infographic-LICENSE](Infographic-LICENSE) · [上游](https://github.com/antvis/Infographic/blob/main/LICENSE) · `d52dc4b1325f6fef156f544eff1d12cf5cd863bc`
- [lucide-calendar.svg](lucide-calendar.svg) · [上游](https://github.com/lucide-icons/lucide/blob/main/icons/calendar.svg) · `4679497031a9540a311f6223da003ce26f638e24`
- [lucide-battery.svg](lucide-battery.svg) · [上游](https://github.com/lucide-icons/lucide/blob/main/icons/battery.svg) · `6854b42f7d67385daec8472c2ef5ec0ad0ca6917`
- [lucide-train-front.svg](lucide-train-front.svg) · [上游](https://github.com/lucide-icons/lucide/blob/main/icons/train-front.svg) · `d340f46d1c588c5e4c48286740ef6b204aa4f20d`
- [lucide-LICENSE](lucide-LICENSE) · [上游](https://github.com/lucide-icons/lucide/blob/main/LICENSE) · `718bb3f0e44153809972abed31839375804bf652`

## 2026-12-27 · 青禾双标的 SVG 输出候选

- [resvg](https://github.com/linebender/resvg) 适合离线批量栅格化。候选，未安装。先查细线、半透明边缘和字形一致性，README 对象 9d5c04c83。
- [CairoSVG](https://github.com/Kozea/CairoSVG) 适合 Python 工程在导出时做 SVG 转换。候选，未安装。先试透明混合和尺寸，README 对象 526fb30e4。

[搜索、许可与原始文件](../../batches/20261226-multi-science-01/artifacts/runs/qinghe-radio-02/refs/README.md) · [实际宽度试验](../../batches/20261226-multi-science-01/artifacts/runs/qinghe-radio-01/trial/sizes/phones.png) · [本次选用原生 Cairo 独立输出 PNG 与 SVG 的路径源码](../../batches/20261226-multi-science-01/artifacts/runs/qinghe-radio-02/source/radio.cpp)。没有把前两项记作已验证引擎。
