# 图的样式约定（给画图的人）

架构与机制配图均由 [`make_diagrams.py`](make_diagrams.py) 生成纯矢量 SVG，不使用 Mermaid、外部字体、外部嵌入位图、毛玻璃模糊滤镜、`foreignObject` 或 CSS media query。
每张架构图成对输出 `<name>-light.svg` 与 `<name>-dark.svg`（英文页配套 `<name>-en-light.svg` 与 `<name>-en-dark.svg`），Markdown 中通过 `<picture>` 按系统明暗主题自动切换。

## 画布
- `viewBox="0 0 1280 H"`，`width="100%"`，H 按内容密度设定（常规不超过 720）。
- 外边距 32。背景使用不透明铺满 `<rect rx="10">`，保证在任意渲染器与底色上对比度一致。

## 字体
- 正文字体：`font-family="-apple-system, 'Segoe UI', 'PingFang SC', 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"`
- 等宽代码与协议字段：`font-family="ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"`
- 主标题 21，分栏标题 14–15，节点标题 13，技术参数与注释 11–12。
- 估算宽度：中文每字约 `1.02 em`，常规西文约 `0.56 em`，等宽西文约 `0.62 em`。生成器内建溢出断言，任何文字不得出框或重叠。

## 颜色体系（午夜深蓝-靛紫高对比色板）
| 用途 | light | dark |
|---|---|---|
| 画布背景 (`bg`) | `#ffffff` | `#060913` |
| 模块实心卡片 (`card`) | `#f8fafc` | `#0b1120` |
| 卡片内嵌槽 (`inset`) | `#ffffff` | `#070b16` |
| 主文字 (`fg`) | `#0f172a` | `#f1f5f9` |
| 次要文字 (`sub` / `mute`) | `#334155` / `#64748b` | `#cbd5e1` / `#7c8ba1` |
| 边框与分隔线 (`line`) | `#cbd5e1` | `#1e293b` |
| 青蓝强调 (`blue`) | `#0284c7`（底 `#e0f2fe`） | `#38bdf8`（底 `#0b2239`） |
| 靛蓝强调 (`indigo`) | `#4f46e5`（底 `#e0e7ff`） | `#818cf8`（底 `#151b3d`） |
| 紫罗兰强调 (`purple`) | `#9333ea`（底 `#f3e8ff`） | `#c084fc`（底 `#22143a`） |
| 翠绿强调 (`green`) | `#059669`（底 `#d1fae5`） | `#34d399`（底 `#092620`） |
| 琥珀强调 (`orange`) | `#d97706`（底 `#fef3c7`） | `#fbbf24`（底 `#291d09`） |

## 形状与几何元素
- 主模块卡片采用实心底色 + `1.2 px` 边框 + 顶部 `3.2 px` 彩色语义色条（`accent_card`），不使用半透明毛玻璃或高斯阴影。
- 箭头使用显式几何 `<polygon>` 三角箭头（避免不同 SVG 1.1 渲染器对 `<marker>` 缩放不一致），连线宽 `1.5–1.8 px`。
- 架构图禁止添加任何 CSS / SMIL 动画。

## 校验
每次修改 `make_diagrams.py` 后，将 `-light.svg` 与 `-dark.svg` 在 `2x` 分辨率（`2560 px` 宽）下光栅化逐张目视核查，并运行 `python3 scripts/validate_handbook.py` 与 `npm run docs:build` 验证所有引用路径与明暗配对完整无误。
