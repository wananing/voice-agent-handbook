#!/usr/bin/env python3
"""Generate bilingual (zh + en), dual-theme (light + dark) SVG diagrams for voice-agent-handbook.

Strictly follows assets/STYLE.md:
- Pure SVG, viewBox="0 0 1200 H" (H <= 700), outer margin 32, opaque background rect.
- System sans-serif font stack, sizes 20 / 14 / 12 only (never < 12).
- GitHub light/dark palette, at most 3 accent colors per diagram.
- rx="6", stroke-width="1.5", single <defs> marker set, no shadows, gradients, or animations.
"""

from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parent
FONT = "-apple-system, 'Segoe UI', 'PingFang SC', 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"

PAL = {
    "light": {
        "bg": "#ffffff",
        "fg": "#1f2328",
        "mute": "#656d76",
        "line": "#d0d7de",
        "soft": "#f6f8fa",
        "blue": "#0969da",
        "green": "#1a7f37",
        "orange": "#bc4c00",
        "purple": "#8250df",
        "blue_bg": "#ddf4ff",
        "green_bg": "#dafbe1",
        "orange_bg": "#fff1e5",
        "purple_bg": "#fbefff",
    },
    "dark": {
        "bg": "#0d1117",
        "fg": "#e6edf3",
        "mute": "#8b949e",
        "line": "#30363d",
        "soft": "#161b22",
        "blue": "#58a6ff",
        "green": "#3fb950",
        "orange": "#d29922",
        "purple": "#a371f7",
        "blue_bg": "#122d4d",
        "green_bg": "#12361f",
        "orange_bg": "#3d2306",
        "purple_bg": "#2d1b4e",
    },
}


def est_width(text: str, size: int) -> float:
    w = 0.0
    for ch in text:
        w += size * (1.02 if ord(ch) > 127 else 0.56)
    return w


class Svg:
    def __init__(self, height: int, palette: dict[str, str], markers: tuple[str, ...] = ("mute", "blue", "green", "orange", "purple")):
        assert height <= 700, f"Height {height} exceeds STYLE.md limit 700"
        self.h = height
        self.c = palette
        self.markers = markers
        self.parts: list[str] = []

    def rect(self, x: float, y: float, w: float, h: float, fill: str = "soft", stroke: str = "line", dash: bool = False, rx: int = 6) -> None:
        d = ' stroke-dasharray="5 4"' if dash else ""
        self.parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
            f'fill="{self.c[fill]}" stroke="{self.c[stroke]}" stroke-width="1.5"{d}/>'
        )

    def text(
        self,
        x: float,
        y: float,
        s: str,
        size: int = 14,
        color: str = "fg",
        anchor: str = "start",
        bold: bool = False,
        halo: bool = False,
    ) -> None:
        assert size in (12, 14, 20), f"Disallowed font size {size}"
        if halo:
            tw = est_width(s, size) + 10.0
            th = size + 5.0
            rx = x - 5.0 if anchor == "start" else (x - tw / 2.0 if anchor == "middle" else x - tw + 5.0)
            ry = y - size - 1.0
            self.parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{tw:.1f}" height="{th:.1f}" rx="3" fill="{self.c["bg"]}"/>'
            )
        b = ' font-weight="600"' if bold else ""
        esc = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{self.c[color]}" text-anchor="{anchor}"{b}>{esc}</text>'
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: str = "mute",
        arrow: bool = False,
        arrow_start: bool = False,
        dash: bool = False,
        width: float = 1.5,
        opacity: float | None = None,
    ) -> None:
        ms = f' marker-start="url(#a-{color})"' if arrow_start else ""
        me = f' marker-end="url(#a-{color})"' if arrow else ""
        d = ' stroke-dasharray="5 4"' if dash else ""
        op = f' stroke-opacity="{opacity:.2f}"' if opacity is not None else ""
        self.parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{self.c[color]}" stroke-width="{width}"{d}{op}{ms}{me}/>'
        )

    def circle(self, cx: float, cy: float, r: float = 3.0, color: str = "blue") -> None:
        self.parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{self.c[color]}"/>')

    def box_label(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        line1: str,
        line2: str | None = None,
        fill: str = "bg",
        stroke: str = "line",
        dash: bool = False,
        title_color: str = "fg",
        bold_title: bool = False,
    ) -> None:
        self.rect(x, y, w, h, fill=fill, stroke=stroke, dash=dash)
        cx = x + w / 2
        if line2 is None:
            assert est_width(line1, 14) <= w - 10, f"Label overflow: {line1!r} ({est_width(line1, 14):.1f} > {w - 10:.1f})"
            self.text(cx, y + h / 2 + 5, line1, 14, title_color, "middle", bold=bold_title)
        else:
            assert est_width(line1, 14) <= w - 8, f"Line1 overflow: {line1!r} ({est_width(line1, 14):.1f} > {w - 8:.1f})"
            assert est_width(line2, 12) <= w - 8, f"Line2 overflow: {line2!r} ({est_width(line2, 12):.1f} > {w - 8:.1f})"
            mid = y + h / 2
            self.text(cx, mid - 3, line1, 14, title_color, "middle", bold=bold_title)
            self.text(cx, mid + 15, line2, 12, "mute", "middle")

    def render(self) -> str:
        defs = "".join(
            f'<marker id="a-{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{self.c[k]}"/></marker>'
            for k in self.markers
        )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {self.h}" width="100%" font-family="{FONT}">\n'
            f"<defs>{defs}</defs>\n"
            f'<rect x="0" y="0" width="1200" height="{self.h}" fill="{self.c["bg"]}"/>\n'
            + "\n".join(self.parts)
            + "\n</svg>\n"
        )


def latency_timeline(c: dict[str, str], lang: str) -> str:
    """Accent colors used (3): blue (ASR/endpointing), purple (LLM/S2S inference), green (TTS/playout)."""
    zh = lang == "zh"
    s = Svg(560, c, markers=("mute", "blue", "purple", "green"))
    s.text(
        32,
        52,
        "单轮对话首音延迟分解（松键至首个有内容音频）" if zh else "Single-Turn First-Audio Latency Breakdown (Button Release to First Content Audio)",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "按键说话（PTT）基准：实线框为实测分段，虚线框为理论推算或目标值" if zh else "Push-to-talk (PTT) baseline: solid boxes are measured stages; dashed boxes are calculated targets",
        14,
        "mute",
    )

    # Legend row at y=98..114
    leg_y = 100
    legends = (
        [
            (210, "blue_bg", "blue", False, "判停与语音识别"),
            (352, "purple_bg", "purple", False, "模型推理与切句"),
            (494, "green_bg", "green", False, "语音合成与播放"),
            (652, "soft", "mute", False, "实测数据"),
            (748, "soft", "mute", True, "推算 / 待实测"),
        ]
        if zh
        else [
            (210, "blue_bg", "blue", False, "Endpointing & ASR"),
            (372, "purple_bg", "purple", False, "Model Inference"),
            (518, "green_bg", "green", False, "TTS & Playout"),
            (654, "soft", "mute", False, "Measured"),
            (758, "soft", "mute", True, "Calculated / Target"),
        ]
    )
    for lx, bf, bs, dash, label in legends:
        s.rect(lx, leg_y, 14, 12, fill=bf, stroke=bs, dash=dash, rx=3)
        s.text(lx + 20, leg_y + 11, label, 12, "fg")

    s.line(900, leg_y - 1, 900, leg_y + 13, "fg", width=2.0)
    s.text(910, leg_y + 11, "有内容首音" if zh else "First content audio", 12, "fg")
    s.line(1018 if zh else 1044, leg_y - 1, 1018 if zh else 1044, leg_y + 13, "mute", dash=True, width=2.0)
    s.text(1028 if zh else 1054, leg_y + 11, "有声音首音（提示音）" if zh else "First sound (cue)", 12, "mute")

    # Time scale: x0=210 (0.0s) to x1=1160 (2.5s) -> 380 px per second
    x0 = 210.0
    px_per_s = 380.0
    for sec in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5):
        gx = x0 + sec * px_per_s
        s.line(gx, 126, gx, 446, "line", width=1.0)

    # Row 1: Cascade (y=136)
    y1 = 136
    s.text(32, y1 + 20, "级联链路" if zh else "Cascade", 14, bold=True)
    s.text(32, y1 + 38, "流式 STT → LLM → TTS" if zh else "Streaming STT → LLM → TTS", 12, "mute")
    s.box_label(x0, y1, 0.37 * px_per_s - 2, 52, "STT 定稿" if zh else "STT Final", "≈0.37 s", "blue_bg", "blue")
    s.box_label(
        x0 + 0.37 * px_per_s + 2,
        y1,
        0.55 * px_per_s - 2,
        52,
        "LLM 首 token + 首短语" if zh else "LLM TTFT + First Phrase",
        "≈0.55 s",
        "purple_bg",
        "purple",
    )
    s.box_label(
        x0 + 0.92 * px_per_s + 2,
        y1,
        0.28 * px_per_s - 2,
        52,
        "TTS 首包" if zh else "TTS First",
        "≤0.28 s",
        "green_bg",
        "green",
        dash=True,
    )
    s.box_label(
        x0 + 1.20 * px_per_s + 2,
        y1,
        0.20 * px_per_s - 2,
        52,
        "播放" if zh else "Play",
        "0.2 s",
        "green_bg",
        "green",
        dash=True,
    )
    m1 = x0 + 1.40 * px_per_s + 2
    s.line(m1, y1 - 6, m1, y1 + 58, "fg", width=2.0)
    s.text(m1 + 10, y1 + 21, "有内容首音 1.40 s（P50 实测）" if zh else "Content first-audio 1.40 s (P50 measured)", 12, "fg", bold=True, halo=True)
    s.text(m1 + 10, y1 + 39, "工具回合同为 ≈1.4 s（前导正文并行生成）" if zh else "Tool turns also ≈1.4 s (parallel lead-in speech)", 12, "mute", halo=True)

    # Row 2: Half-cascade (y=214)
    y2 = 214
    s.text(32, y2 + 20, "半级联链路" if zh else "Half-Cascade", 14, bold=True)
    s.text(32, y2 + 38, "音频理解 LLM → 自有 TTS" if zh else "Audio LLM → Local/Cloud TTS", 12, "mute")
    s.box_label(
        x0,
        y2,
        0.56 * px_per_s - 2,
        52,
        "音频 LLM 首 token + 切分" if zh else "Audio LLM TTFT + Phrase",
        "≈0.56 s",
        "purple_bg",
        "purple",
        dash=True,
    )
    s.box_label(
        x0 + 0.56 * px_per_s + 2,
        y2,
        0.34 * px_per_s - 2,
        52,
        "TTS 首包" if zh else "TTS First Chunk",
        "≤0.34 s",
        "green_bg",
        "green",
        dash=True,
    )
    s.box_label(
        x0 + 0.90 * px_per_s + 2,
        y2,
        0.20 * px_per_s - 2,
        52,
        "播放" if zh else "Play",
        "0.2 s",
        "green_bg",
        "green",
        dash=True,
    )
    m2 = x0 + 1.10 * px_per_s + 2
    s.line(m2, y2 - 6, m2, y2 + 58, "fg", width=2.0)
    s.text(m2 + 10, y2 + 21, "设计目标 P50 ≤ 1.10 s" if zh else "Design target P50 ≤ 1.10 s", 12, "fg", bold=True, halo=True)
    s.text(m2 + 10, y2 + 39, "省去独立 ASR 定稿等待，保留出声前文本层" if zh else "Eliminates separate ASR finalization; retains text inspection", 12, "mute", halo=True)

    # Row 3: S2S Ordinary Turn (y=292)
    y3 = 292
    s.text(32, y3 + 20, "端到端 S2S" if zh else "End-to-End S2S", 14, bold=True)
    s.text(32, y3 + 38, "常规对话回合" if zh else "Ordinary Turn", 12, "mute")
    s.box_label(
        x0,
        y3,
        0.37 * px_per_s - 2,
        52,
        "提交与编码" if zh else "Audio Commit",
        "≈0.37 s",
        "blue_bg",
        "blue",
        dash=True,
    )
    s.box_label(
        x0 + 0.37 * px_per_s + 2,
        y3,
        0.35 * px_per_s - 2,
        52,
        "首音频增量" if zh else "Audio Delta",
        "≈0.35 s",
        "purple_bg",
        "purple",
        dash=True,
    )
    s.box_label(
        x0 + 0.72 * px_per_s + 2,
        y3,
        0.20 * px_per_s - 2,
        52,
        "播放" if zh else "Play",
        "0.2 s",
        "green_bg",
        "green",
        dash=True,
    )
    m3 = x0 + 0.92 * px_per_s + 2
    s.line(m3, y3 - 6, m3, y3 + 58, "fg", width=2.0)
    s.text(m3 + 10, y3 + 30, "有内容首音 0.87–0.96 s（实测端到端总耗时）" if zh else "Content first-audio 0.87–0.96 s (measured end-to-end)", 12, "fg", bold=True, halo=True)

    # Row 4: S2S Tool Turn (y=376)
    y4 = 376
    s.text(32, y4 + 20, "端到端 S2S" if zh else "End-to-End S2S", 14, bold=True)
    s.text(32, y4 + 38, "原生工具调用回合" if zh else "Native Tool Turn", 12, "mute")
    s.box_label(x0, y4, 0.37 * px_per_s - 2, 52, "提交与识别" if zh else "Commit+ASR", "≈0.37 s", "blue_bg", "blue")
    s.box_label(
        x0 + 0.37 * px_per_s + 2,
        y4,
        0.43 * px_per_s - 2,
        52,
        "产出函数调用" if zh else "Emit Tool Call",
        "累计 ≈0.80 s" if zh else "cum. ≈0.80 s",
        "purple_bg",
        "purple",
    )
    # 50ms tool execution slice
    tx = x0 + 0.80 * px_per_s + 2
    tw = 0.06 * px_per_s - 2
    s.rect(tx, y4, tw, 52, fill="soft", stroke="mute", rx=3)
    # Cue dashed marker at ~0.87s
    cue_x = x0 + 0.87 * px_per_s
    s.line(cue_x, y4 - 16, cue_x, y4 + 58, "mute", dash=True, width=2.0)
    s.text(
        cue_x + 8,
        y4 - 6,
        "有声音 ≈0.87 s：本地播报预合成提示音" if zh else "First sound ≈0.87 s: local pre-synthesized cue",
        12,
        "mute",
        halo=True,
    )
    # Post-tool regeneration
    rx = x0 + 0.86 * px_per_s + 2
    rw = 1.24 * px_per_s - 2
    s.box_label(
        rx,
        y4,
        rw,
        52,
        "回传结果 → 二次模型生成与语音合成" if zh else "Return Tool Output → Second S2S Generation Pass",
        "≈1.20 s（实测主要耗时瓶颈，可通过静默收口消除）" if zh else "≈1.20 s (measured bottleneck; eliminated by silent closure)",
        "purple_bg",
        "purple",
    )
    m4 = x0 + 2.10 * px_per_s + 2
    s.line(m4, y4 - 6, m4, y4 + 58, "fg", width=2.0)
    s.text(m4 + 8, y4 + 22, "有内容 ≈2.10 s" if zh else "Content ≈2.10 s", 12, "fg", bold=True, halo=True)
    s.text(m4 + 8, y4 + 40, "（实测）" if zh else "(measured)", 12, "mute", halo=True)

    # Bottom axis at y=446
    s.line(x0, 446, x0 + 2.5 * px_per_s, 446, "mute", width=1.5)
    for i in range(26):
        sec = i * 0.1
        gx = x0 + sec * px_per_s
        major = i % 5 == 0
        s.line(gx, 446, gx, 453 if major else 449, "mute", width=1.5)
        if major:
            lbl = ("0.0 s（松键）" if zh else "0.0 s (release)") if i == 0 else f"{sec:.1f} s"
            anc = "start" if i == 0 else "middle"
            s.text(gx, 469, lbl, 12, "mute", anc)

    s.text(
        32,
        502,
        "注：计时起点为物理按键松开时刻（上行 Opus 16 kHz）；开放麦场景需在此基础上叠加 300–800 ms 的本地或服务端端点判停等待。"
        if zh
        else "Note: Timed from physical button release (16 kHz Opus uplink). Hands-free open-mic deployments add 300–800 ms of endpointing delay.",
        12,
        "mute",
    )
    s.text(
        32,
        524,
        "级联未做流式预建连与短语切分时的朴素实现实测首音为 3.6 s；优化至 1.1–1.4 s 的各分段条件详见 02-architectures/cascade.md。"
        if zh
        else "Unoptimized turn-by-turn cascade measured 3.6 s on the same hardware; pipelining optimizations are detailed in 02-architectures/cascade.md.",
        12,
        "mute",
    )
    return s.render()


def handbook_map(c: dict[str, str], lang: str) -> str:
    """Accent colors used (2): blue (03 mechanisms core index & cross-links), green (3 reader entry paths)."""
    zh = lang == "zh"
    s = Svg(604, c, markers=("mute", "blue", "green"))
    s.text(
        32,
        52,
        "手册五层结构与双向交叉索引" if zh else "Five-Layer Repository Structure and Cross-Reference Index",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "核心机制层（03）与开源项目层（04）构成双向对照矩阵，其余三层提供术语基准、架构约束与选型决策"
        if zh
        else "Core Mechanisms (03) and Open-Source Audits (04) form a bidirectional matrix anchored by Foundations, Architectures, and Selection",
        14,
        "mute",
    )

    def draw_pills(y: float, items: list[str], stroke: str = "line", fill: str = "soft", start_x: float = 376.0) -> list[float]:
        x = start_x
        centers: list[float] = []
        for label in items:
            pw = max(48.0, est_width(label, 14) + 16.0)
            s.rect(x, y, pw, 30, fill=fill, stroke=stroke)
            s.text(x + pw / 2, y + 20, label, 14, "fg", "middle")
            centers.append(x + pw / 2)
            x += pw + 7.0
        assert x <= 1162, f"Pills overflow right border: x={x}"
        return centers

    # Layer 01
    s.rect(208, 108, 960, 58, fill="bg", stroke="line")
    s.text(224, 133, "01 基础概念" if zh else "01 Foundations", 14, bold=True)
    s.text(224, 152, "术语与度量基准" if zh else "Metrics & terminology", 12, "mute")
    draw_pills(
        122,
        ["音频基础", "流式 ASR", "流式 TTS", "VAD", "传输协议", "延迟预算", "预算计算器"]
        if zh
        else ["Audio", "ASR", "TTS", "VAD", "Transport", "Latency Budget", "Calculator"],
    )

    # Layer 02
    s.rect(208, 186, 960, 58, fill="bg", stroke="line")
    s.text(224, 211, "02 架构模式" if zh else "02 Architectures", 14, bold=True)
    s.text(224, 230, "链路拓扑与不变量" if zh else "Topologies & invariants", 12, "mute")
    draw_pills(
        200,
        ["级联", "半级联", "端到端 S2S", "全双工", "回合模型", "输出仲裁", "状态与上下文"]
        if zh
        else ["Cascade", "Half-Cascade", "S2S", "Full-Duplex", "Turn Model", "Floor Control", "State & Context"],
    )

    # Layer 03 (Primary Index)
    s.rect(208, 266, 960, 60, fill="blue_bg", stroke="blue")
    s.text(224, 291, "03 核心机制" if zh else "03 Mechanisms", 14, "blue", bold=True)
    s.text(224, 311, "按技术问题主索引" if zh else "Primary mechanism index", 12, "mute")
    m_centers = draw_pills(
        281,
        ["判停", "打断与截断", "首音优化", "工具回合", "会话恢复", "音频前处理", "评测方法"]
        if zh
        else ["Endpointing", "Interruption", "First Audio", "Tool Calls", "Recovery", "Audio Prep", "Evaluation"],
        stroke="blue",
        fill="bg",
    )

    # Layer 04 (28 Open-Source Projects)
    s.rect(208, 434, 960, 60, fill="bg", stroke="line")
    s.text(224, 459, "04 开源项目 (28)" if zh else "04 Projects (28)", 14, bold=True)
    s.text(224, 479, "精确至文件与函数" if zh else "File & function audits", 12, "mute")
    p_centers = draw_pills(
        449,
        ["框架 ×6", "全双工 ×2", "端到端 ×3", "ASR ×4", "TTS ×6", "判停/VAD ×2", "音频处理 ×3", "硬件端 ×2"]
        if zh
        else ["Frameworks ×6", "Duplex ×2", "E2E ×3", "ASR ×4", "TTS ×6", "Turn/VAD ×2", "Audio ×3", "Devices ×2"],
    )

    # Layer 05 (Comparison & Selection)
    s.rect(208, 514, 960, 58, fill="bg", stroke="line")
    s.text(224, 539, "05 对比与选型" if zh else "05 Comparison", 14, bold=True)
    s.text(224, 558, "差异矩阵与决策树" if zh else "Matrices & decision tree", 12, "mute")
    draw_pills(
        528,
        ["编排框架矩阵", "模型与商业许可矩阵", "架构选型决策指南"]
        if zh
        else ["Framework Matrix", "Model & License Matrix", "Architecture Decision Guide"],
    )

    # Bipartite cross-reference lines between Layer 03 (y=326) and Layer 04 (y=434)
    edges = [(0, 0), (0, 5), (1, 0), (1, 2), (1, 7), (2, 3), (2, 4), (3, 0), (3, 2), (4, 0), (4, 1), (5, 6), (5, 7), (6, 0), (6, 3)]
    for mi, pi in edges:
        s.line(m_centers[mi], 326, p_centers[pi], 434, "blue", width=1.2, opacity=0.65)
    for mx in m_centers:
        s.circle(mx, 326, 2.8, "blue")
    for px in p_centers:
        s.circle(px, 434, 2.8, "blue")

    s.text(
        214,
        373,
        "正向：机制页附 28 项目对照表"
        if zh
        else "Forward: 28-project table",
        12,
        "blue",
    )
    s.text(
        214,
        395,
        "反向：项目页核查 7 项核心机制"
        if zh
        else "Reverse: 7-mechanism audit",
        12,
        "blue",
    )

    # Reader entry cards on the left (x=32..176)
    s.text(32, 254, "检索切入路径" if zh else "Reader Entry Paths", 12, "mute", bold=True)
    entries = (
        [
            (271, "排查具体机制", "→ 03 核心机制"),
            (439, "调研特定仓库", "→ 04 开源项目"),
            (519, "新项目架构选型", "→ 05 选型指南"),
        ]
        if zh
        else [
            (271, "By Mechanism", "→ 03 Mechanisms"),
            (439, "By Codebase", "→ 04 Projects"),
            (519, "System Design", "→ 05 Decision Guide"),
        ]
    )
    for ey, t1, t2 in entries:
        s.rect(32, ey, 144, 50, fill="green_bg", stroke="green")
        s.text(44, ey + 21, t1, 14, "fg", bold=True)
        s.text(44, ey + 39, t2, 12, "green")
        s.line(176, ey + 25, 204, ey + 25, "green", arrow=True)

    return s.render()


def four_pipelines(c: dict[str, str], lang: str) -> str:
    """Accent colors used (2): blue (explicit text control layer), green (local deterministic endpointing)."""
    zh = lang == "zh"
    s = Svg(584, c, markers=("mute", "blue", "green"))
    s.text(
        32,
        52,
        "四类实时语音链路的拓扑结构与控制权边界" if zh else "Four Real-Time Voice Pipeline Topologies and Control Boundaries",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "核心架构分野：出声前是否存在可干预的显式文本层，以及端点判停控制权归属本地运行时还是上游模型"
        if zh
        else "Two architectural invariants: whether an explicit pre-speech text layer exists, and who owns turn endpointing",
        14,
        "mute",
    )

    cols = [
        {
            "x": 32,
            "title": "1. 级联链路" if zh else "1. Cascade",
            "tag": "STT → LLM → TTS",
            "t_layer": "ASR 之后全程显式文本" if zh else "Explicit text between stages",
            "t_note": "支持出声前审核、改写与模板直报" if zh else "Pre-speech filtering & templates",
            "ep_who": "本地运行时自控" if zh else "Local Runtime",
            "ep_color": "green",
            "ep_note": "VAD + 声学/语义判停 / PTT" if zh else "VAD + semantic EOT / PTT",
            "rep1": "pipecat · livekit-agents",
            "rep2": "xiaozhi-esp32-server",
        },
        {
            "x": 320,
            "title": "2. 半级联链路" if zh else "2. Half-Cascade",
            "tag": "Audio LLM → TTS",
            "t_layer": "理解模型直接输出文本流" if zh else "Audio LLM emits text stream",
            "t_note": "先于语音产出文本，音色统一可控" if zh else "Pre-speech text + unified voice",
            "ep_who": "本地运行时自控" if zh else "Local Runtime",
            "ep_color": "green",
            "ep_note": "省去 ASR 定稿等待，判停同级联" if zh else "No ASR wait; local endpointing",
            "rep1": "livekit-agents · pipecat",
            "rep2": "Ultravox · Step-Audio2",
        },
        {
            "x": 608,
            "title": "3. 端到端 S2S" if zh else "3. End-to-End S2S",
            "tag": "Audio In → Audio Out",
            "t_layer": "仅伴随输出转写（滞后或近同步）" if zh else "Co-emitted transcript (~tens of ms)",
            "t_note": "出声前无完整文本，护栏属事后截断" if zh else "No pre-speech full text gate",
            "ep_who": "多由上游服务端托管" if zh else "Upstream Server",
            "ep_color": "fg",
            "ep_note": "Server VAD（部分上游可手动关闭）" if zh else "Server VAD (optional manual commit)",
            "rep1": "OpenAI Realtime · Gemini Live",
            "rep2": "Qwen-Omni / Muse Realtime",
        },
        {
            "x": 896,
            "title": "4. 全双工链路" if zh else "4. Full-Duplex",
            "tag": "Simultaneous Listen & Speak",
            "t_layer": "原生：内心独白仅早于音频 80 ms" if zh else "Native: inner monologue +80 ms",
            "t_note": "组装式（unmute）：继承级联文本层" if zh else "Assembled (unmute): cascade text",
            "ep_who": "模型内隐式采样" if zh else "Implicit Inside Model",
            "ep_color": "fg",
            "ep_note": "每 80 ms 帧自主决定静默或发声" if zh else "80 ms frame-level speak/pad token",
            "rep1": "Moshi（原生全双工模型）" if zh else "Moshi (native full-duplex)",
            "rep2": "Unmute（流式级联组装）" if zh else "Unmute (streaming cascade)",
        },
    ]

    for idx, col in enumerate(cols):
        cx0 = col["x"]
        mid = cx0 + 136
        s.rect(cx0, 104, 272, 448, fill="soft", stroke="line")
        s.text(cx0 + 16, 130, col["title"], 14, bold=True)
        s.text(cx0 + 16, 148, col["tag"], 12, "mute")

        # Diagram zone: y=162..382
        if idx == 0:
            mx = cx0 + 118
            s.text(mx, 174, "上行用户音频" if zh else "User Audio", 12, "mute", "middle")
            s.line(mx, 180, mx, 196, "mute", arrow=True)
            s.box_label(mx - 74, 198, 148, 32, "流式 STT" if zh else "Streaming STT")
            s.line(mx, 230, mx, 250, "blue", arrow=True)
            s.text(mx + 10, 244, "文本" if zh else "text", 12, "blue")
            s.box_label(mx - 74, 252, 148, 32, "文本 LLM" if zh else "Text LLM")
            s.line(mx, 284, mx, 304, "blue", arrow=True)
            s.text(mx + 10, 298, "文本" if zh else "text", 12, "blue")
            s.box_label(mx - 74, 306, 148, 32, "流式 TTS" if zh else "Streaming TTS")
            s.line(mx, 338, mx, 356, "mute", arrow=True)
            s.text(mx, 372, "下行合成音频" if zh else "Agent Audio", 12, "mute", "middle")
        elif idx == 1:
            mx = cx0 + 118
            s.text(mx, 174, "上行用户音频" if zh else "User Audio", 12, "mute", "middle")
            s.line(mx, 180, mx, 198, "mute", arrow=True)
            s.box_label(
                mx - 82,
                200,
                164,
                52,
                "音频理解模型" if zh else "Audio LLM",
                "音频输入 → 文本流" if zh else "Audio in → Text out",
            )
            s.line(mx, 252, mx, 302, "blue", arrow=True)
            s.text(mx + 10, 281, "显式文本流" if zh else "text stream", 12, "blue")
            s.box_label(mx - 82, 304, 164, 34, "自有流式 TTS" if zh else "Dedicated TTS")
            s.line(mx, 338, mx, 356, "mute", arrow=True)
            s.text(mx, 372, "下行合成音频" if zh else "Agent Audio", 12, "mute", "middle")
        elif idx == 2:
            mx = cx0 + 98
            s.text(mx, 174, "上行用户音频" if zh else "User Audio", 12, "mute", "middle")
            s.line(mx, 180, mx, 206, "mute", arrow=True)
            s.rect(mx - 78, 208, 156, 98, fill="bg", stroke="line")
            s.text(mx, 234, "端到端实时模型" if zh else "Realtime S2S Model", 14, "fg", "middle", bold=True)
            s.text(mx, 254, "原生音频进、音频出" if zh else "Native audio-to-audio", 12, "mute", "middle")
            s.text(mx, 286, "伴随输出转写" if zh else "Co-emitted transcript", 12, "blue", "middle")
            # Tool call dashed sidecar
            s.line(mx + 78, 256, cx0 + 196, 256, "mute", arrow=True, arrow_start=True, dash=True)
            s.box_label(cx0 + 198, 236, 62, 40, "工具" if zh else "Tools", fill="bg", stroke="line", dash=True)
            s.line(mx, 306, mx, 356, "mute", arrow=True)
            s.text(mx, 372, "下行模型音频" if zh else "Agent Audio", 12, "mute", "middle")
        else:
            s.text(mid, 174, "双向持续音频流（80 ms 帧步进）" if zh else "Continuous Duplex Streams (80 ms)", 12, "mute", "middle")
            s.line(mid - 26, 182, mid - 26, 210, "mute", arrow=True)
            s.line(mid + 26, 210, mid + 26, 182, "mute", arrow=True)
            s.text(mid - 34, 200, "上行" if zh else "In", 12, "mute", "end")
            s.text(mid + 34, 200, "下行" if zh else "Out", 12, "mute", "start")
            s.box_label(
                cx0 + 24,
                212,
                224,
                68,
                "原生全双工模型" if zh else "Native Full-Duplex Model",
                "无显式回合 · 听说同步推进" if zh else "No turn events · Duplex I/O",
                bold_title=True,
            )
            s.rect(cx0 + 20, 296, 232, 74, fill="bg", stroke="line", dash=True)
            s.text(cx0 + 32, 318, "组装式近全双工（Unmute）" if zh else "Assembled Duplex (Unmute)", 12, "fg", bold=True)
            s.text(cx0 + 32, 338, "底层为流式级联，播报期持续识别" if zh else "Streaming cascade + STT pause head", 12, "mute")
            s.text(cx0 + 32, 356, "支持即时打断，仍为轮次交替发言" if zh else "Instant barge-in; turn-alternating", 12, "mute")

        # Divider 1
        s.line(cx0 + 16, 390, cx0 + 256, 390, "line")
        s.text(cx0 + 16, 412, "文本控制层" if zh else "Text Layer", 12, "mute")
        s.text(cx0 + 16, 430, col["t_layer"], 14, "fg")
        s.text(cx0 + 16, 448, col["t_note"], 12, "mute")

        s.text(cx0 + 16, 474, "判停控制权：" if zh else "Endpointing:", 12, "mute")
        s.text(cx0 + 92 if zh else cx0 + 96, 474, col["ep_who"], 14, col["ep_color"], bold=True)
        s.text(cx0 + 16, 492, col["ep_note"], 12, "mute")

        # Divider 2
        s.line(cx0 + 16, 506, cx0 + 256, 506, "line")
        s.text(cx0 + 16, 526, "代表" if zh else "Examples", 12, "mute")
        s.text(cx0 + 256, 526, col["rep1"], 12, "fg", "end")
        s.text(cx0 + 256, 543, col["rep2"], 12, "mute", "end")

    return s.render()


def s2s_tool_closure(c: dict[str, str], lang: str) -> str:
    """Accent colors used (3): purple (regeneration bottleneck), green (silent closure fast path), orange (barge-in closure)."""
    zh = lang == "zh"
    s = Svg(520, c, markers=("mute", "purple", "green", "orange"))
    s.text(
        32,
        52,
        "S2S 工具回合收口策略对比：回传再生成 vs 静默收口与本地直报"
        if zh
        else "S2S Tool-Turn Closure: Upstream Regeneration vs. Silent Closure & Local Playout",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "将能力外置给工具层时，采用静默收口配合本地模板或 TTS 直报可省去二次模型生成（约 0.8–1.2 s），且打断时必须补发收口回执"
        if zh
        else "Silent closure + local template/TTS eliminates the ~1.2 s second S2S pass; interrupted tool calls still require explicit closure",
        14,
        "mute",
    )

    # Path A: Standard Upstream Regeneration (y=108..224)
    s.rect(32, 108, 1136, 116, fill="soft", stroke="line")
    s.text(48, 134, "路线 A：标准回传再生成（实测有内容首音 ≈ 2.1 s）" if zh else "Route A: Standard Upstream Regeneration (Measured Content First-Audio ≈ 2.1 s)", 14, "purple", bold=True)
    s.box_label(48, 152, 196, 54, "1. S2S 首轮推理" if zh else "1. S2S Pass #1", "function_call (≈0.8 s)")
    s.line(244, 179, 278, 179, "mute", arrow=True)
    s.box_label(280, 152, 184, 54, "2. 本地执行工具" if zh else "2. Execute Tool", "业务校验与执行 (1–50 ms)" if zh else "Gates & handler (1–50 ms)")
    s.line(464, 179, 498, 179, "purple", arrow=True)
    s.box_label(
        500,
        152,
        252,
        54,
        "3. 回传结果 + response.create" if zh else "3. Output + response.create",
        "强制触发上游二次生成" if zh else "Triggers second S2S pass",
        fill="purple_bg",
        stroke="purple",
    )
    s.line(752, 179, 786, 179, "purple", arrow=True)
    s.box_label(
        788,
        152,
        360,
        54,
        "4. S2S 二次推理与合成（+1.2 s）" if zh else "4. S2S Pass #2 Synthesis (+1.2 s)",
        "耗时高，且数字与专名易被二次改写" if zh else "High latency; may paraphrase facts",
        fill="purple_bg",
        stroke="purple",
        bold_title=True,
    )

    # Path B: Silent Closure + Local Verbatim / TTS (y=244..360)
    s.rect(32, 244, 1136, 116, fill="green_bg", stroke="green")
    s.text(
        48,
        270,
        "路线 B：静默收口 + 本地模板 / 本地 TTS 直报（有内容首音 ≈ 1.15–1.30 s，节省 ≈ 0.85 s）"
        if zh
        else "Route B: Silent Closure + Local Verbatim / TTS Playout (Content First-Audio ≈ 1.15–1.30 s, Saves ≈ 0.85 s)",
        14,
        "green",
        bold=True,
    )
    s.box_label(48, 288, 196, 54, "1. S2S 首轮推理" if zh else "1. S2S Pass #1", "function_call (≈0.8 s)")
    s.line(244, 315, 278, 315, "mute", arrow=True)
    s.box_label(280, 288, 184, 54, "2. 前置校验与执行" if zh else "2. Gates & Execution", "幂等键去重 (1–50 ms)" if zh else "Idempotent run (1–50 ms)")
    s.line(464, 315, 498, 315, "green", arrow=True)
    s.box_label(
        500,
        288,
        276,
        54,
        "3. 静默收口（省略再生成）" if zh else "3. Silent Closure (Omit Create)",
        "仅回传 function_call_output 闭合" if zh else "Sends function_call_output only",
        fill="bg",
        stroke="green",
        bold_title=True,
    )
    s.line(776, 315, 810, 315, "green", arrow=True)
    s.box_label(
        812,
        288,
        336,
        54,
        "4. 仲裁器播报模板 / 本地 TTS" if zh else "4. Arbiter Plays Template / TTS",
        "措辞确定，按客户端播放回执记账" if zh else "Deterministic; tracked by play receipt",
        fill="bg",
        stroke="green",
        bold_title=True,
    )

    # Bottom Callout: Interruption Closure Invariant (y=380..488)
    s.rect(32, 380, 1136, 108, fill="orange_bg", stroke="orange")
    s.text(
        48,
        406,
        "打断收口不变量（实测 40 次播报中途打断对照）"
        if zh
        else "Barge-In Closure Invariant (Controlled 40-Trial Mid-Playback Interruption Benchmark)",
        14,
        "orange",
        bold=True,
    )
    s.box_label(
        48,
        420,
        530,
        54,
        "反例：打断后仅停播、遗留悬空调用状态" if zh else "Anti-Pattern: Cancel Playout Without Closure",
        "后续回合正常恢复出声率：15 / 20（易沉默）" if zh else "Next-turn speech recovery: 15 / 20 turns",
        fill="bg",
        stroke="line",
    )
    s.line(578, 447, 616, 447, "orange", arrow=True)
    s.box_label(
        618,
        420,
        530,
        54,
        '规范：打断时补发收口回执 {"interrupted": true}' if zh else 'Invariant: Emit Closure {"interrupted": true}',
        "后续回合正常恢复出声率：20 / 20（0 死锁）" if zh else "Next-turn recovery: 20 / 20 (0 deadlocks)",
        fill="bg",
        stroke="orange",
        bold_title=True,
    )
    return s.render()


def project_landscape(c: dict[str, str], lang: str) -> str:
    """Accent colors used (2): blue (orchestration frameworks & full servers), purple (E2E & full-duplex audio models)."""
    zh = lang == "zh"
    s = Svg(650, c, markers=("mute", "blue", "purple"))
    s.text(
        32,
        52,
        "28 个开源语音项目在实时链路中的职责分布" if zh else "Functional Placement of the 28 Audited Open-Source Projects",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "上层为跨组件编排框架与完整参考服务端；下层按音频信号从终端采集到合成播报的流向划分为六个模块域"
        if zh
        else "Top tier spans multi-component orchestration runtimes; bottom columns follow signal flow from device capture to TTS synthesis",
        14,
        "mute",
    )

    # Top orchestration bar
    s.rect(32, 102, 1136, 96, fill="blue_bg", stroke="blue")
    s.text(48, 127, "编排运行时与完整系统" if zh else "Orchestration Runtimes & Complete Servers", 14, "blue", bold=True)
    s.text(
        214 if zh else 356,
        127,
        "（虚线右侧的 unmute 与 xiaozhi-esp32-server 为绑定特定拓扑的端到端业务服务端）"
        if zh
        else "(Right of dashed divider: fixed-topology end-to-end reference servers)",
        12,
        "mute",
    )

    fw_boxes = [
        (48, 86, "pipecat"),
        (144, 116, "pipecat-flows"),
        (270, 124, "livekit-agents"),
        (404, 126, "TEN Framework"),
        (540, 188, "openai-realtime-agents"),
        (738, 146, "qwen-audio-agent"),
    ]
    for fx, fw, name in fw_boxes:
        s.box_label(fx, 144, fw, 38, name, fill="bg", stroke="blue")

    s.line(894, 138, 894, 186, "blue", dash=True)
    s.box_label(904, 144, 72, 38, "unmute", fill="bg", stroke="blue")
    s.box_label(984, 144, 168, 38, "xiaozhi-esp32-server", fill="bg", stroke="blue")

    # Six functional columns (y=220..588)
    columns = [
        (
            32,
            154,
            "设备与传输" if zh else "Device & Transport",
            [
                ("xiaozhi-esp32", "ESP32 语音固件" if zh else "ESP32 MCU firmware"),
                ("aiortc", "纯 Python WebRTC" if zh else "Pure Python WebRTC"),
            ],
            "line",
        ),
        (
            198,
            218,
            "音频前处理" if zh else "Audio Preprocessing",
            [
                ("rnnoise", "48 kHz 轻量降噪" if zh else "48 kHz neural NS"),
                ("webrtc-audio-processing", "端侧 AEC3 / NS / AGC2" if zh else "Client AEC3 / NS / AGC2"),
            ],
            "line",
        ),
        (
            428,
            156,
            "VAD 与判停" if zh else "VAD & Endpointing",
            [
                ("ten-vad", "16 kHz 帧级 VAD" if zh else "Frame-level VAD"),
                ("smart-turn", "8 s 声学语义判停" if zh else "Acoustic EOT model"),
            ],
            "line",
        ),
        (
            596,
            178,
            "语音识别 (ASR)" if zh else "ASR",
            [
                ("FunASR", "流式 + 离线 2pass" if zh else "Streaming 2-pass"),
                ("SenseVoice", "整句多任务识别" if zh else "Full-utterance ASR"),
                ("FireRedASR", "高准确率整句识别" if zh else "AED / LLM offline ASR"),
                ("sherpa-onnx", "多平台流式推理引擎" if zh else "Cross-platform ONNX"),
            ],
            "line",
        ),
        (
            786,
            184,
            "音频理解与全双工" if zh else "Audio LLM & Duplex",
            [
                ("Qwen3-Omni", "多模态理解与语音输出" if zh else "Thinker-Talker MoE"),
                ("Step-Audio2", "原生工具调用音频模型" if zh else "Native tool-call audio"),
                ("Ultravox", "音频直出文本流" if zh else "Audio-in, text-out"),
                ("Moshi", "80 ms 原生全双工" if zh else "80 ms native duplex"),
            ],
            "purple",
        ),
        (
            982,
            186,
            "语音合成 (TTS)" if zh else "TTS",
            [
                ("CosyVoice", "支持 bistream 文本流入" if zh else "Bistream text-in"),
                ("fish-speech", "Dual-AR 高表现力标签" if zh else "Dual-AR paralinguistic"),
                ("IndexTTS", "25 Hz 音色情感解耦" if zh else "25 Hz timbre/emotion"),
                ("Spark-TTS", "BiCodec + Triton 流式" if zh else "BiCodec + Triton"),
                ("FireRedTTS2", "80 ms 逐帧多码本流式" if zh else "80 ms frame streaming"),
                ("VoxCPM", "48 kHz 连续扩散流式" if zh else "48 kHz continuous VAE"),
            ],
            "line",
        ),
    ]

    for cx, cw, heading, cards, accent in columns:
        s.rect(cx, 220, cw, 370, fill="soft", stroke="line")
        s.text(cx + cw / 2, 246, heading, 14, "purple" if accent == "purple" else "mute", "middle", bold=True)
        for i, (name, desc) in enumerate(cards):
            cy = 262 + i * 53
            is_moshi = name == "Moshi"
            b_stroke = "purple" if accent == "purple" else "line"
            b_fill = "purple_bg" if is_moshi else "bg"
            s.box_label(cx + 10, cy, cw - 20, 44, name, desc, fill=b_fill, stroke=b_stroke, dash=is_moshi)

    s.text(32, 622, "端到端信号流向" if zh else "Signal Pipeline Direction", 12, "mute", bold=True)
    s.line(136 if zh else 188, 618, 1166, 618, "mute", arrow=True)
    return s.render()


def skydive_architecture(c: dict[str, str], lang: str) -> str:
    """Accent colors used (3): blue (WebRTC continuous AV stream), green (cursor & overlay output), orange (safety & override)."""
    zh = lang == "zh"
    s = Svg(588, c, markers=("mute", "blue", "green", "orange"))
    s.text(
        32,
        52,
        "OpenAI Skydive 架构演进：从离散截图轮询到全双工实时音视频桌面控制"
        if zh
        else "OpenAI Skydive Architecture: From Screenshot Polling to Duplex Audio-Visual Control",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "同一基座模型（GPT-6.1 Terra）下重构流式交互环路：OSWorld 2.1 平均耗时由约 11 分钟降至约 2 分钟，峰值达 300 次点击/分钟"
        if zh
        else "Same GPT-6.1 Terra backbone with continuous WebRTC AV streaming: OSWorld 2.1 drops from ~11 min to ~2 min (up to 300 clicks/min)",
        14,
        "mute",
    )

    # Top Baseline Strip: Legacy Screenshot-Action Polling Loop (y=104..204)
    s.rect(32, 104, 1136, 100, fill="soft", stroke="line", dash=True)
    s.text(
        48,
        128,
        "传统回合制截图轮询环路（约 10–12 次点击/分钟 · 单步周转 5–6 s · 执行期无法插话纠偏）"
        if zh
        else "Legacy Turn-Based Screenshot Polling Loop (~10–12 clicks/min · 5–6 s per step · no mid-action voice steering)",
        12,
        "mute",
        bold=True,
    )
    legacy_steps = (
        [
            (48, 240, "1. 定时静态截屏编码", "每步生成完整高分图像"),
            (318, 262, "2. HTTP 上传与全量 Prefill", "重复编码全屏视觉 token"),
            (610, 252, "3. 串行推理单步坐标", "等待完整思维链收敛"),
            (892, 256, "4. 注入点击并盲等刷新", "等待 UI 稳定后再截下一帧"),
        ]
        if zh
        else [
            (48, 240, "1. Static Screenshot", "Full-frame image encode"),
            (318, 262, "2. Upload & Full Prefill", "Re-prefills visual tokens"),
            (610, 252, "3. Sequential Inference", "Waits for full reasoning"),
            (892, 256, "4. Act & Blindly Wait", "Stalls until next snapshot"),
        ]
    )
    for idx, (lx, lw, t1, t2) in enumerate(legacy_steps):
        s.box_label(lx, 140, lw, 50, t1, t2, fill="bg", stroke="line")
        if idx < 3:
            nx = legacy_steps[idx + 1][0]
            s.line(lx + lw, 165, nx - 2, 165, "mute", arrow=True)

    # Lower Main Architecture: Skydive Continuous Duplex Loop (y=226..556)
    # Left Box: macOS Client (x=32..344)
    s.rect(32, 226, 312, 330, fill="soft", stroke="line")
    s.text(48, 254, "macOS 桌面客户端层" if zh else "macOS Desktop Client", 14, bold=True)
    s.text(48, 273, "采集、图层渲染与本地硬抢占" if zh else "Capture, overlay & local preemption", 12, "mute")

    s.box_label(
        48,
        290,
        280,
        54,
        "ScreenCaptureKit 连续采集" if zh else "ScreenCaptureKit H.264 Feed",
        "H.264 硬件编码实时桌面视频流" if zh else "Continuous hardware-encoded video",
        fill="blue_bg",
        stroke="blue",
        bold_title=True,
    )
    s.box_label(
        48,
        356,
        280,
        54,
        "全双工麦克风拾音 + 键盘输入" if zh else "Full-Duplex Mic & Text Input",
        "直传原生音频流，支持随时插话转向" if zh else "Raw audio stream for live steering",
        fill="blue_bg",
        stroke="blue",
    )
    s.box_label(
        48,
        422,
        280,
        54,
        "专属代理游标 + 屏幕透明批注层" if zh else "Agent Cursor & Screen Overlays",
        "Accessibility 注入点击 / 绘制高亮框" if zh else "Accessibility actions & UI annotations",
        fill="green_bg",
        stroke="green",
    )
    s.box_label(
        48,
        488,
        280,
        54,
        "物理外设最高抢占（本地硬熔断）" if zh else "Hardware Input Preemption",
        "移动物理鼠标或连按 Esc×2 立即接管" if zh else "Move mouse or press Esc×2 to halt",
        fill="orange_bg",
        stroke="orange",
        bold_title=True,
    )

    # Center Transport Bridge: WebRTC (x=344..524)
    s.rect(364, 300, 140, 176, fill="bg", stroke="blue")
    s.text(434, 330, "WebRTC", 14, "blue", "middle", bold=True)
    s.text(434, 350, "LiveKitWebRTC", 12, "mute", "middle")
    s.text(434, 368, "/realtime/sd", 12, "mute", "middle")
    s.line(378, 384, 490, 384, "line")
    s.text(434, 406, "UDP 低延迟音画同步" if zh else "Low-latency UDP AV", 12, "fg", "middle")
    s.text(434, 426, "无队头阻塞" if zh else "No HOL blocking", 12, "mute", "middle")
    s.text(434, 446, "内存态零持久化" if zh else "Ephemeral streams", 12, "mute", "middle")

    # Arrows Client <-> WebRTC <-> Cloud
    s.line(328, 326, 362, 326, "blue", arrow=True)
    s.line(328, 380, 362, 380, "blue", arrow=True)
    s.line(362, 444, 330, 444, "green", arrow=True)

    s.line(504, 344, 542, 344, "blue", arrow=True)
    s.line(542, 412, 506, 412, "green", arrow=True)
    s.line(542, 466, 506, 466, "orange", arrow=True, dash=True)

    # Right Box: Cloud Streaming Engine & Concurrent Safety Stack (x=544..1168)
    s.rect(544, 226, 624, 330, fill="bg", stroke="blue")
    s.text(
        564,
        254,
        "云端实时多模态推理与同步安全栈（GPT-6.1 Terra）"
        if zh
        else "Cloud Streaming Multimodal Engine & Safety Stack (GPT-6.1 Terra)",
        14,
        "blue",
        bold=True,
    )
    s.text(
        564,
        273,
        "Default 档响应提速 17× · Fastest 档响应提速 26×（消除单步重编码与截图往返等待）"
        if zh
        else "17x faster on Default tier · 26x faster on Fastest tier (eliminates per-step screenshot round-trips)",
        12,
        "mute",
    )

    s.box_label(
        564,
        290,
        282,
        74,
        "连续视觉-音频联合状态机" if zh else "Continuous Audio-Visual State",
        "增量视频帧跟踪 + 话未说完抢先寻路" if zh else "Incremental video + speculative nav",
        fill="blue_bg",
        stroke="blue",
        bold_title=True,
    )
    s.box_label(
        866,
        290,
        282,
        74,
        "实时转向冲刷（Live Steering）" if zh else "Live Steering Queue Flush",
        "新语音到达即清空待执行动作队列重规划" if zh else "Flushes action queue on voice barge-in",
        fill="blue_bg",
        stroke="blue",
        bold_title=True,
    )

    s.box_label(
        564,
        380,
        282,
        74,
        "高频动作流与屏幕导引输出" if zh else "High-Rate Action & Overlay Stream",
        "键鼠指令流 (≤300 CPM) + 屏幕视觉批注" if zh else "Cursor/key stream + visual annotations",
        fill="green_bg",
        stroke="green",
        bold_title=True,
    )
    s.box_label(
        866,
        380,
        282,
        74,
        "快慢双通道解耦（规划 vs 解说）" if zh else "Dual-Channel Planning & Speech",
        "静默动作规划流与自然语音解说并行推进" if zh else "Silent UI planning + live speech",
        fill="green_bg",
        stroke="green",
    )

    s.rect(564, 470, 584, 70, fill="orange_bg", stroke="orange")
    s.text(
        580,
        495,
        "同步多级安全防御栈（抵御屏幕视觉提示词注入与超高速误操作）"
        if zh
        else "Synchronous Multi-Tier Safety Stack (Visual Prompt-Injection & High-Speed Action Guard)",
        14,
        "orange",
        bold=True,
    )
    s.text(
        580,
        515,
        "1. 模型内部激活态探针（Activation Probes）：零额外往返在线监测异常偏移，联动次级拦截器"
        if zh
        else "1. Internal Activation Probes: monitor hidden states inline at 300 CPM without sequential LLM-judge latency",
        12,
        "fg",
    )
    s.text(
        580,
        532,
        "2. 高后果动作确定性门控（Review Gates）：删除文件、外发消息等不可逆操作自动暂停并要求人工确认"
        if zh
        else "2. Consequential Action Gates: auto-pause and require explicit human confirmation before delete/send actions",
        12,
        "mute",
    )

    return s.render()


DIAGRAMS = {
    "latency-timeline": latency_timeline,
    "handbook-map": handbook_map,
    "four-pipelines": four_pipelines,
    "s2s-tool-closure": s2s_tool_closure,
    "project-landscape": project_landscape,
    "skydive-architecture": skydive_architecture,
}


def main() -> None:
    count = 0
    for name, fn in DIAGRAMS.items():
        for theme in ("light", "dark"):
            # Default (zh) files keep existing canonical filenames for backward compatibility
            zh_path = OUT / f"{name}-{theme}.svg"
            zh_path.write_text(fn(PAL[theme], "zh"), encoding="utf-8")
            # English localized files for README.en.md
            en_path = OUT / f"{name}-en-{theme}.svg"
            en_path.write_text(fn(PAL[theme], "en"), encoding="utf-8")
            count += 2
    print(f"Generated {count} SVG files in {OUT}")


if __name__ == "__main__":
    main()
