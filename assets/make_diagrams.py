#!/usr/bin/env python3
"""Generate razor-sharp, high-density vector SVG diagrams and hero banners for voice-agent-handbook.

Design System:
- Midnight Cyan-Indigo-Violet Precision Architecture (no milky frosted glass, no raster blur).
- Dual-theme (`-light.svg` and `-dark.svg`) + bilingual (`zh` default and `-en-` localized) diagrams.
- Explicit geometric <polygon> arrowheads for 100% cross-renderer fidelity.
"""

from __future__ import annotations

import math
from pathlib import Path

OUT = Path(__file__).resolve().parent
FONT = "-apple-system, 'Segoe UI', 'PingFang SC', 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"

PAL = {
    "dark": {
        "bg": "#060913",
        "grid": "#0c1326",
        "card": "#0b1120",
        "inset": "#070b16",
        "elev": "#111a2e",
        "fg": "#f1f5f9",
        "sub": "#cbd5e1",
        "mute": "#7c8ba1",
        "line": "#1e293b",
        "line_hi": "#334155",
        "blue": "#38bdf8",
        "blue_bg": "#0b2239",
        "blue_line": "#0284c7",
        "indigo": "#818cf8",
        "indigo_bg": "#151b3d",
        "indigo_line": "#6366f1",
        "purple": "#c084fc",
        "purple_bg": "#22143a",
        "purple_line": "#9333ea",
        "green": "#34d399",
        "green_bg": "#092620",
        "green_line": "#059669",
        "orange": "#fbbf24",
        "orange_bg": "#291d09",
        "orange_line": "#d97706",
    },
    "light": {
        "bg": "#ffffff",
        "grid": "#f1f5f9",
        "card": "#f8fafc",
        "inset": "#ffffff",
        "elev": "#f1f5f9",
        "fg": "#0f172a",
        "sub": "#334155",
        "mute": "#64748b",
        "line": "#cbd5e1",
        "line_hi": "#94a3b8",
        "blue": "#0284c7",
        "blue_bg": "#e0f2fe",
        "blue_line": "#0284c7",
        "indigo": "#4f46e5",
        "indigo_bg": "#e0e7ff",
        "indigo_line": "#4f46e5",
        "purple": "#9333ea",
        "purple_bg": "#f3e8ff",
        "purple_line": "#9333ea",
        "green": "#059669",
        "green_bg": "#d1fae5",
        "green_line": "#059669",
        "orange": "#d97706",
        "orange_bg": "#fef3c7",
        "orange_line": "#d97706",
    },
}


def est_width(text: str, size: int, mono: bool = False) -> float:
    w = 0.0
    ascii_factor = 0.62 if mono else 0.56
    for ch in text:
        w += size * (1.02 if ord(ch) > 127 else ascii_factor)
    return w


def lerp_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    return f"#{round(r1 + (r2 - r1) * t):02x}{round(g1 + (g2 - g1) * t):02x}{round(b1 + (b2 - b1) * t):02x}"


def brand_grad(t: float) -> str:
    """Midnight cyan -> indigo -> violet -> magenta stop interpolation (100% pure solid hex)."""
    stops = [(0.0, "#38bdf8"), (0.46, "#818cf8"), (0.80, "#c084fc"), (1.0, "#e879f9")]
    t = max(0.0, min(1.0, t))
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            return lerp_hex(c0, c1, (t - t0) / max(1e-6, t1 - t0))
    return stops[-1][1]


def gradient_text_svg(x: float, y: float, text: str, size: int, letter_spacing: str = "-1.2", t_range: tuple[float, float] = (0.0, 1.0)) -> str:
    n = max(1, len(text) - 1)
    tspans = []
    for idx, ch in enumerate(text):
        u = t_range[0] + (t_range[1] - t_range[0]) * (idx / n if len(text) > 1 else 0.5)
        esc = "&amp;" if ch == "&" else ch
        tspans.append(f'<tspan fill="{brand_grad(u)}">{esc}</tspan>')
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="700" letter-spacing="{letter_spacing}">{"".join(tspans)}</text>'


class Svg:
    def __init__(self, height: int, palette: dict[str, str], width: int = 1280):
        self.w = width
        self.h = height
        self.c = palette
        self.defs: list[str] = []
        self.parts: list[str] = []

    def add_def(self, raw_def: str) -> None:
        self.defs.append(raw_def)

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str = "card",
        stroke: str | None = "line",
        dash: bool = False,
        rx: int = 6,
        sw: float = 1.2,
    ) -> None:
        fc = self.c.get(fill, fill)
        sc = f' stroke="{self.c.get(stroke, stroke)}" stroke-width="{sw}"' if stroke else ""
        d = ' stroke-dasharray="5 4"' if dash else ""
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fc}"{sc}{d}/>')

    def accent_card(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        accent: str = "blue",
        fill: str = "card",
        rx: int = 8,
    ) -> None:
        """Solid precision card with a crisp colored top accent bar (zero frosted glass)."""
        self.rect(x, y, w, h, fill=fill, stroke="line", rx=rx, sw=1.2)
        ac = self.c.get(f"{accent}_line", self.c.get(accent, accent))
        self.parts.append(f'<rect x="{x + 1:.1f}" y="{y + 1:.1f}" width="{w - 2:.1f}" height="3.2" rx="2" fill="{ac}"/>')

    def pill(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str,
        accent: str = "blue",
        size: int = 12,
        bold: bool = True,
        mono: bool = False,
    ) -> None:
        assert est_width(label, size, mono=mono) <= w - 8, f"Pill overflow: {label!r} ({est_width(label, size, mono=mono):.1f} > {w - 8:.1f})"
        self.rect(x, y, w, h, fill=f"{accent}_bg", stroke=f"{accent}_line", rx=int(h // 2), sw=1.2)
        self.text(x + w / 2, y + h / 2 + size * 0.36, label, size, accent, "middle", bold=bold, mono=mono)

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
        halo_fill: str = "bg",
        mono: bool = False,
    ) -> None:
        if halo:
            tw = est_width(s, size) + 10.0
            th = size + 5.0
            rx = x - 5.0 if anchor == "start" else (x - tw / 2.0 if anchor == "middle" else x - tw + 5.0)
            ry = y - size - 1.0
            self.parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{tw:.1f}" height="{th:.1f}" rx="3" fill="{self.c.get(halo_fill, halo_fill)}"/>'
            )
        b = ' font-weight="600"' if bold else ""
        fm = f' font-family="{MONO}"' if mono else ""
        col = self.c.get(color, color)
        esc = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{col}" text-anchor="{anchor}"{b}{fm}>{esc}</text>')

    def _arrow_head(self, x_tip: float, y_tip: float, ux: float, uy: float, col: str, size: float = 6.8) -> None:
        bx = x_tip - ux * size
        by = y_tip - uy * size
        px, py = -uy * (size * 0.48), ux * (size * 0.48)
        p1 = f"{x_tip:.1f},{y_tip:.1f}"
        p2 = f"{bx + px:.1f},{by + py:.1f}"
        p3 = f"{bx - px:.1f},{by - py:.1f}"
        self.parts.append(f'<polygon points="{p1} {p2} {p3}" fill="{col}"/>')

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
        col = self.c.get(color, color)
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy)
        sx1, sy1, sx2, sy2 = x1, y1, x2, y2
        if dist > 1e-3:
            ux, uy = dx / dist, dy / dist
            if arrow:
                sx2 -= ux * 5.0
                sy2 -= uy * 5.0
            if arrow_start:
                sx1 += ux * 5.0
                sy1 += uy * 5.0
        d = ' stroke-dasharray="5 4"' if dash else ""
        op = f' stroke-opacity="{opacity:.2f}"' if opacity is not None else ""
        self.parts.append(
            f'<line x1="{sx1:.1f}" y1="{sy1:.1f}" x2="{sx2:.1f}" y2="{sy2:.1f}" stroke="{col}" stroke-width="{width}"{d}{op}/>'
        )
        if dist > 1e-3:
            if arrow:
                self._arrow_head(x2, y2, dx / dist, dy / dist, col)
            if arrow_start:
                self._arrow_head(x1, y1, -dx / dist, -dy / dist, col)

    def circle(self, cx: float, cy: float, r: float = 3.0, fill: str = "blue", stroke: str | None = None, sw: float = 1.2) -> None:
        fc = self.c.get(fill, fill)
        sc = f' stroke="{self.c.get(stroke, stroke)}" stroke-width="{sw}"' if stroke else ""
        self.parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fc}"{sc}/>')

    def box_label(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        line1: str,
        line2: str | None = None,
        fill: str = "inset",
        stroke: str = "line",
        dash: bool = False,
        title_color: str = "fg",
        sub_color: str = "mute",
        bold_title: bool = False,
        rx: int = 6,
    ) -> None:
        self.rect(x, y, w, h, fill=fill, stroke=stroke, dash=dash, rx=rx)
        cx = x + w / 2
        if line2 is None:
            assert est_width(line1, 13) <= w - 8, f"Label overflow: {line1!r} ({est_width(line1, 13):.1f} > {w - 8:.1f})"
            self.text(cx, y + h / 2 + 4.5, line1, 13, title_color, "middle", bold=bold_title)
        else:
            assert est_width(line1, 13) <= w - 8, f"Line1 overflow: {line1!r} ({est_width(line1, 13):.1f} > {w - 8:.1f})"
            assert est_width(line2, 11) <= w - 8, f"Line2 overflow: {line2!r} ({est_width(line2, 11):.1f} > {w - 8:.1f})"
            mid = y + h / 2
            self.text(cx, mid - 3, line1, 13, title_color, "middle", bold=bold_title)
            self.text(cx, mid + 13.5, line2, 11, sub_color, "middle")

    def header(self, tag: str, title: str, subtitle: str, accent: str = "blue") -> None:
        tw = est_width(tag, 11, mono=True) + 28
        self.pill(32, 22, tw, 22, tag, accent=accent, size=11, bold=True, mono=True)
        self.text(32, 70, title, 21, "fg", bold=True)
        self.text(32, 94, subtitle, 13, "mute")

    def render(self) -> str:
        defs_block = f"<defs>{''.join(self.defs)}</defs>\n" if self.defs else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="100%" font-family="{FONT}">\n'
            f"{defs_block}"
            f'<rect x="0" y="0" width="{self.w}" height="{self.h}" rx="10" fill="{self.c["bg"]}"/>\n'
            f'<rect x="1" y="1" width="{self.w - 2}" height="{self.h - 2}" rx="10" fill="none" stroke="{self.c["line"]}" stroke-width="1.2"/>\n'
            + "\n".join(self.parts)
            + "\n</svg>\n"
        )


def hero_banner(lang: str = "zh") -> str:
    """Pure vector 1280x640 (exact 2:1) midnight cyan-violet hero banner with zero frosted glass and infinite sharpness."""
    zh = lang == "zh"
    c = PAL["dark"]
    s = Svg(640, c, width=1280)

    # Explicit subtle architectural coordinate grid lines (avoids <pattern> incompatibilities across SVG 1.1 renderers)
    for gx in range(64, 1280, 64):
        s.parts.append(f'<line x1="{gx}" y1="2" x2="{gx}" y2="638" stroke="#0b1122" stroke-width="0.8"/>')
    for gy in range(64, 640, 64):
        s.parts.append(f'<line x1="2" y1="{gy}" x2="1278" y2="{gy}" stroke="#0b1122" stroke-width="0.8"/>')

    # Top GitHub mark + repository slug
    s.parts.append(
        '<g transform="translate(56, 42)">'
        '<path fill="#f1f5f9" d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 '
        '0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795'
        '.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 '
        '0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405'
        'c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925'
        '.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0024 12c0-6.63-5.37-12-12-12z"/>'
        "</g>"
    )
    s.text(92, 59, "wananing /", 16, "mute", mono=True)
    s.text(196, 59, "voice-agent-handbook", 16, "fg", bold=True, mono=True)
    s.text(1224, 59, "CC BY 4.0 · Architecture & Source Audits", 13, "mute", "end", mono=True)

    # Right-side Precision Optical & Acoustic Harmonic Sphere
    cx, cy, r = 980.0, 276.0, 150.0
    # Subtle horizon trajectory curves
    s.parts.append(
        f'<path d="M 620 432 Q 800 410 {cx} 428 T 1260 418" fill="none" stroke="#1e293b" stroke-width="1.2"/>'
        f'<path d="M 670 448 Q 830 434 {cx} 442 T 1250 438" fill="none" stroke="#1d4ed8" stroke-width="1.1"/>'
    )
    # Outer precision reticle rings & sphere shell
    s.parts.append(
        f'<circle cx="{cx}" cy="{cy}" r="{r + 42}" fill="none" stroke="#0f1a33" stroke-width="1.0"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r + 22}" fill="none" stroke="#1e293b" stroke-width="1.0" stroke-dasharray="3 6"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#080e1f" stroke="#6366f1" stroke-width="1.8"/>'
        f'<path d="M {cx - r:.1f} {cy:.1f} A {r:.1f} {r:.1f} 0 0 1 {cx:.1f} {cy - r:.1f}" fill="none" stroke="#38bdf8" stroke-width="2.0"/>'
        f'<path d="M {cx:.1f} {cy - r:.1f} A {r:.1f} {r:.1f} 0 0 1 {cx + r:.1f} {cy:.1f}" fill="none" stroke="#c084fc" stroke-width="2.0"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r - 12}" fill="none" stroke="#17233d" stroke-width="0.9"/>'
    )
    # Meridians inside sphere
    s.parts.append(
        f'<ellipse cx="{cx}" cy="{cy}" rx="{r * 0.62:.1f}" ry="{r:.1f}" fill="none" stroke="#16213a" stroke-width="0.8" stroke-dasharray="4 4"/>'
        f'<line x1="{cx - r + 14:.1f}" y1="{cy:.1f}" x2="{cx + r - 14:.1f}" y2="{cy:.1f}" stroke="#16213a" stroke-width="1"/>'
    )
    # 37 modulated harmonic waveform bars inside the crystal sphere (cyan -> indigo -> violet) + reflection bars
    num_bars = 37
    span = 240.0
    start_bx = cx - span / 2
    step_bx = span / (num_bars - 1)
    for i in range(num_bars):
        t = i / (num_bars - 1)
        u = t * 2.0 - 1.0
        env = math.exp(-2.6 * u * u)
        harmonic = 0.55 + 0.45 * abs(math.sin(i * 0.72) * math.cos(i * 0.31))
        bh = max(6.0, 176.0 * env * harmonic)
        bx = start_bx + i * step_bx
        bcol = brand_grad(t)
        s.parts.append(
            f'<rect x="{bx - 1.4:.1f}" y="{cy - bh / 2:.1f}" width="2.8" height="{bh:.1f}" rx="1.4" fill="{bcol}"/>'
        )
        rh = bh * 0.20
        if rh > 3.0:
            rcol = lerp_hex("#060913", bcol, 0.30)
            s.parts.append(
                f'<rect x="{bx - 1.2:.1f}" y="442" width="2.4" height="{rh:.1f}" rx="1.2" fill="{rcol}"/>'
            )

    # Four technical callout labels around the sphere representing the 4 pipelines
    orb_tags = [
        (cx - r - 16, cy - 86, "end", "Cascade · 1.1–1.4s", "blue"),
        (cx - r - 24, cy + 88, "end", "Half-Cascade · ≤1.1s", "indigo"),
        (cx + r + 16, cy - 86, "start", "Native S2S · 0.87s", "purple"),
        (cx + r + 16, cy + 88, "start", "Full-Duplex · 80ms", "green"),
    ]
    for tx, ty, anc, tlabel, tcol in orb_tags:
        s.text(tx, ty, tlabel, 11, tcol, anc, mono=True)

    # Main Left Typography
    s.parts.append('<text x="56" y="198" font-size="74" font-weight="700" fill="#ffffff" letter-spacing="-1.5">Voice Agent</text>')
    s.parts.append(gradient_text_svg(56, 286, "Handbook", 76, letter_spacing="-1.5"))

    s.text(
        56,
        342,
        "实时语音 Agent 系统架构规范与开源实现源码级对照手册"
        if zh
        else "System Architecture Specifications & 28 Codebase Audits for Real-Time Voice Agents",
        20,
        "sub",
        bold=True,
    )
    s.text(
        56,
        372,
        "覆盖四类链路边界、七项核心运行时机制与 28 个开源项目锁定 commit 的代码路径审计"
        if zh
        else "Covering four pipeline topologies, seven core runtime mechanisms, and file-level commit-pinned audits",
        14,
        "mute",
    )

    # 5 Crisp Solid Colored-Border Topic Pills (NO frosted glass)
    pills = (
        [
            ("链路拓扑", "blue"),
            ("七大核心机制", "green"),
            ("28 项目源码拆解", "orange"),
            ("首音预算计算器", "purple"),
            ("选型决策树", "indigo"),
        ]
        if zh
        else [
            ("4 Topologies", "blue"),
            ("7 Core Mechanisms", "green"),
            ("28 Codebase Audits", "orange"),
            ("Latency Calculator", "purple"),
            ("Decision Guide", "indigo"),
        ]
    )
    px = 56.0
    for plabel, paccent in pills:
        pw = est_width(plabel, 13) + 28.0
        s.pill(px, 404, pw, 32, plabel, accent=paccent, size=13, bold=True)
        px += pw + 12.0

    # Clean Horizontal Hairline + 3-Column Bottom Specification Strip (NO frosted-glass container)
    s.line(56, 496, 1224, 496, "line", width=1.2)
    cols = (
        [
            (56, "4", (0.0, 0.25), "类主流链路形态", "级联 · 半级联 · 端到端 S2S · 原生全双工"),
            (464, "28", (0.38, 0.68), "个开源项目深度审计", "定位至源文件路径、类名/函数及基准 commit"),
            (896, "7", (0.82, 0.96), "项核心机制与选型矩阵", "判停 · 打断截断 · 首音 · 工具收口 · 会话恢复"),
        ]
        if zh
        else [
            (56, "4", (0.0, 0.25), "Pipeline Topologies", "Cascade · Half-Cascade · Native S2S · Full-Duplex"),
            (464, "28", (0.38, 0.68), "Open-Source Codebase Audits", "Pinned to exact file paths, functions & Git commits"),
            (896, "7", (0.82, 0.96), "Core Runtime Mechanisms", "Endpointing · Barge-In · TTFA · Tool Closure · Trace"),
        ]
    )
    for idx, (mx, num, trng, mtitle, msub) in enumerate(cols):
        if idx > 0:
            s.line(mx - 28, 518, mx - 28, 596, "line", width=1.2)
        s.parts.append(gradient_text_svg(mx, 574, num, 52, letter_spacing="-1.0", t_range=trng))
        num_w = len(num) * 32 + 14
        s.text(mx + num_w, 550, mtitle, 16, "fg", bold=True)
        s.text(mx + num_w, 576, msub, 13, "mute")

    return s.render()


def latency_timeline(c: dict[str, str], lang: str) -> str:
    zh = lang == "zh"
    s = Svg(580, c)
    s.header(
        "FIRST-AUDIO LATENCY WATERFALL",
        "单轮对话首音延迟分解（松键至首个有内容音频）" if zh else "Single-Turn First-Audio Latency Breakdown (Button Release to First Content Audio)",
        "按键说话（PTT）基准：实线框为实测分段耗时，虚线框为理论推算值或设计目标值" if zh else "Push-to-talk (PTT) baseline: solid stages are measured; dashed stages are calculated targets",
        accent="blue",
    )

    # Legend bar
    leg_y = 114
    legends = (
        [
            (220, "blue_bg", "blue_line", False, "判停与语音识别"),
            (366, "purple_bg", "purple_line", False, "模型推理与切句"),
            (512, "green_bg", "green_line", False, "语音合成与播放"),
            (664, "elev", "mute", False, "实测样本"),
            (762, "elev", "mute", True, "推算 / 目标"),
        ]
        if zh
        else [
            (220, "blue_bg", "blue_line", False, "Endpointing & ASR"),
            (384, "purple_bg", "purple_line", False, "Model Inference"),
            (532, "green_bg", "green_line", False, "TTS & Playout"),
            (672, "elev", "mute", False, "Measured"),
            (776, "elev", "mute", True, "Calculated / Target"),
        ]
    )
    for lx, bf, bs, dash, label in legends:
        s.rect(lx, leg_y, 14, 12, fill=bf, stroke=bs, dash=dash, rx=3)
        s.text(lx + 20, leg_y + 10.5, label, 12, "sub")

    s.line(914, leg_y - 1, 914, leg_y + 13, "fg", width=2.0)
    s.text(924, leg_y + 10.5, "有内容首音" if zh else "First content audio", 12, "fg", bold=True)
    s.line(1038 if zh else 1072, leg_y - 1, 1038 if zh else 1072, leg_y + 13, "orange", dash=True, width=2.0)
    s.text(1048 if zh else 1082, leg_y + 10.5, "有声音首音（提示音）" if zh else "First sound (cue)", 12, "orange")

    # Scale: x0=220 (0.0s) to x1=1220 (2.5s) -> 400 px/s
    x0 = 220.0
    px_per_s = 400.0
    for sec in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5):
        gx = x0 + sec * px_per_s
        s.line(gx, 140, gx, 466, "line", width=1.0)

    # Row 1: Cascade
    y1 = 150
    s.text(32, y1 + 20, "01 级联链路" if zh else "01 Cascade", 14, "blue", bold=True)
    s.text(32, y1 + 39, "流式 STT → LLM → TTS" if zh else "Streaming STT → LLM → TTS", 12, "mute")
    s.box_label(x0, y1, 0.37 * px_per_s - 2, 52, "STT 定稿" if zh else "STT Final", "≈ 0.37 s", "blue_bg", "blue_line", bold_title=True)
    s.box_label(
        x0 + 0.37 * px_per_s + 2,
        y1,
        0.55 * px_per_s - 2,
        52,
        "LLM 首 token + 首短语" if zh else "LLM TTFT + First Phrase",
        "≈ 0.55 s",
        "purple_bg",
        "purple_line",
        bold_title=True,
    )
    s.box_label(x0 + 0.92 * px_per_s + 2, y1, 0.28 * px_per_s - 2, 52, "TTS 首包" if zh else "TTS First", "≤ 0.28 s", "green_bg", "green_line", dash=True)
    s.box_label(x0 + 1.20 * px_per_s + 2, y1, 0.20 * px_per_s - 2, 52, "播放" if zh else "Play", "0.20 s", "green_bg", "green_line", dash=True)
    m1 = x0 + 1.40 * px_per_s + 2
    s.line(m1, y1 - 6, m1, y1 + 58, "fg", width=2.2)
    s.text(m1 + 10, y1 + 21, "有内容首音 1.40 s（P50 实测）" if zh else "Content first-audio 1.40 s (P50 measured)", 12, "fg", bold=True, halo=True)
    s.text(m1 + 10, y1 + 39, "工具回合同为 ≈ 1.4 s（前导正文并行生成）" if zh else "Tool turns also ≈ 1.4 s (parallel lead-in speech)", 12, "mute", halo=True)

    # Row 2: Half-Cascade
    y2 = 228
    s.text(32, y2 + 20, "02 半级联链路" if zh else "02 Half-Cascade", 14, "indigo", bold=True)
    s.text(32, y2 + 39, "音频理解 LLM → 自有 TTS" if zh else "Audio LLM → Dedicated TTS", 12, "mute")
    s.box_label(
        x0,
        y2,
        0.56 * px_per_s - 2,
        52,
        "音频 LLM 首 token + 切分" if zh else "Audio LLM TTFT + Phrase",
        "≈ 0.56 s",
        "purple_bg",
        "purple_line",
        dash=True,
        bold_title=True,
    )
    s.box_label(x0 + 0.56 * px_per_s + 2, y2, 0.34 * px_per_s - 2, 52, "TTS 首包" if zh else "TTS First Chunk", "≤ 0.34 s", "green_bg", "green_line", dash=True)
    s.box_label(x0 + 0.90 * px_per_s + 2, y2, 0.20 * px_per_s - 2, 52, "播放" if zh else "Play", "0.20 s", "green_bg", "green_line", dash=True)
    m2 = x0 + 1.10 * px_per_s + 2
    s.line(m2, y2 - 6, m2, y2 + 58, "fg", width=2.2)
    s.text(m2 + 10, y2 + 21, "设计目标 P50 ≤ 1.10 s" if zh else "Design target P50 ≤ 1.10 s", 12, "fg", bold=True, halo=True)
    s.text(m2 + 10, y2 + 39, "省去独立 ASR 定稿等待，保留出声前文本层" if zh else "Skips separate ASR finalization; retains pre-speech text", 12, "mute", halo=True)

    # Row 3: S2S Ordinary
    y3 = 306
    s.text(32, y3 + 20, "03 端到端 S2S" if zh else "03 Native S2S", 14, "purple", bold=True)
    s.text(32, y3 + 39, "常规对话回合" if zh else "Ordinary Turn", 12, "mute")
    s.box_label(x0, y3, 0.37 * px_per_s - 2, 52, "提交与编码" if zh else "Audio Commit", "≈ 0.37 s", "blue_bg", "blue_line", dash=True)
    s.box_label(x0 + 0.37 * px_per_s + 2, y3, 0.35 * px_per_s - 2, 52, "首音频增量" if zh else "Audio Delta", "≈ 0.35 s", "purple_bg", "purple_line", dash=True)
    s.box_label(x0 + 0.72 * px_per_s + 2, y3, 0.20 * px_per_s - 2, 52, "播放" if zh else "Play", "0.20 s", "green_bg", "green_line", dash=True)
    m3 = x0 + 0.92 * px_per_s + 2
    s.line(m3, y3 - 6, m3, y3 + 58, "fg", width=2.2)
    s.text(m3 + 10, y3 + 30, "有内容首音 0.87–0.96 s（实测端到端总耗时）" if zh else "Content first-audio 0.87–0.96 s (measured end-to-end)", 12, "fg", bold=True, halo=True)

    # Row 4: S2S Tool Turn
    y4 = 392
    s.text(32, y4 + 20, "04 端到端 S2S" if zh else "04 Native S2S", 14, "orange", bold=True)
    s.text(32, y4 + 39, "原生工具调用回合" if zh else "Native Tool Turn", 12, "mute")
    s.box_label(x0, y4, 0.37 * px_per_s - 2, 52, "提交与识别" if zh else "Commit+ASR", "≈ 0.37 s", "blue_bg", "blue_line")
    s.box_label(x0 + 0.37 * px_per_s + 2, y4, 0.43 * px_per_s - 2, 52, "产出函数调用" if zh else "Emit Tool Call", "累计 ≈ 0.80 s" if zh else "cum. ≈ 0.80 s", "purple_bg", "purple_line")
    tx = x0 + 0.80 * px_per_s + 2
    s.rect(tx, y4, 0.06 * px_per_s - 2, 52, fill="elev", stroke="line_hi", rx=3)
    cue_x = x0 + 0.87 * px_per_s
    s.line(cue_x, y4 - 16, cue_x, y4 + 58, "orange", dash=True, width=2.0)
    s.text(cue_x + 8, y4 - 6, "有声音 ≈ 0.87 s：本地播报预合成过渡音" if zh else "First sound ≈ 0.87 s: local pre-synthesized cue", 11, "orange", halo=True)

    rx = x0 + 0.86 * px_per_s + 2
    rw = 1.24 * px_per_s - 2
    s.box_label(
        rx,
        y4,
        rw,
        52,
        "回传结果 → 二次模型生成与音频合成" if zh else "Return Tool Output → Second S2S Generation Pass",
        "≈ 1.20 s（实测主要耗时瓶颈，可通过静默收口消除）" if zh else "≈ 1.20 s (measured bottleneck; eliminated by silent closure)",
        "purple_bg",
        "purple_line",
        bold_title=True,
    )
    m4 = x0 + 2.10 * px_per_s + 2
    s.line(m4, y4 - 6, m4, y4 + 58, "fg", width=2.2)
    s.text(m4 + 8, y4 + 22, "有内容 ≈ 2.10 s" if zh else "Content ≈ 2.10 s", 12, "fg", bold=True, halo=True)
    s.text(m4 + 8, y4 + 40, "（实测）" if zh else "(measured)", 12, "mute", halo=True)

    # Bottom axis
    s.line(x0, 466, x0 + 2.5 * px_per_s, 466, "line_hi", width=1.5)
    for i in range(26):
        sec = i * 0.1
        gx = x0 + sec * px_per_s
        major = i % 5 == 0
        s.line(gx, 466, gx, 474 if major else 470, "line_hi", width=1.5)
        if major:
            lbl = ("0.0 s（松键）" if zh else "0.0 s (release)") if i == 0 else f"{sec:.1f} s"
            s.text(gx, 490, lbl, 12, "mute", "start" if i == 0 else "middle", mono=True)

    s.text(
        32,
        524,
        "口径说明：计时起点为物理按键松开时刻（上行 Opus 16 kHz）；开放麦模式需在此基础上叠加 300–800 ms 的本地或服务端端点判停耗时。"
        if zh
        else "Methodology: Timed from physical button release (16 kHz Opus uplink). Open-mic deployments add 300–800 ms of endpointing delay.",
        12,
        "mute",
    )
    s.text(
        32,
        546,
        "未做流式预建连与短语切分时的朴素级联实测首音为 3.6 s；不换模型压降至 1.1–1.4 s 的流水线重叠条件详见 02-architectures/cascade.md。"
        if zh
        else "Unoptimized turn-by-turn cascade measured 3.6 s on the same hardware; pipelining optimizations are detailed in 02-architectures/cascade.md.",
        12,
        "mute",
    )
    return s.render()


def four_pipelines(c: dict[str, str], lang: str) -> str:
    """High-density, zero-blur 4-column architecture matrix + bottom 7-mechanism index bar."""
    zh = lang == "zh"
    s = Svg(696, c)
    s.header(
        "PIPELINE ARCHITECTURE TAXONOMY",
        "四类实时语音链路的拓扑结构、信号形态与控制权边界" if zh else "Four Real-Time Voice Pipeline Topologies, Signal Flows & Control Boundaries",
        "围绕“出声前显式文本控制层”与“端点判停控制权归属”界定工程适用边界；下方列出跨链路通用的七项核心运行时机制"
        if zh
        else "Architectural invariants across explicit pre-speech text layers and endpointing ownership, paired with seven cross-cutting mechanisms",
        accent="indigo",
    )

    # Legend top-right
    s.line(836, 33, 862, 33, "blue", arrow=True, width=1.8)
    s.text(868, 37, "显式文本流" if zh else "Explicit Text", 12, "blue", bold=True)
    s.line(962, 33, 988, 33, "mute", arrow=True, width=1.8)
    s.text(994, 37, "PCM/Opus 音频" if zh else "Audio Stream", 12, "sub")
    s.line(1108, 33, 1134, 33, "purple", arrow=True, dash=True, width=1.8)
    s.text(1140, 37, "工具/控制信令" if zh else "Tool / Control", 12, "purple")

    cols = [
        {
            "x": 32,
            "accent": "blue",
            "idx": "01",
            "title": "级联架构" if zh else "Cascade",
            "sub": "Streaming STT → LLM → TTS",
            "p50": "P50 ≈ 1.1–1.4 s",
            "text_val": "ASR 后全程显式文本流" if zh else "Explicit text between stages",
            "text_sub": "支持出声前审核、改写与模板直报" if zh else "Pre-speech guardrails & templates",
            "ep_val": "本地运行时完全自控" if zh else "Local Runtime Owned",
            "ep_col": "green",
            "ep_sub": "VAD + 声学判停 (smart-turn) / PTT" if zh else "VAD + acoustic EOT / PTT",
            "tr_val": "客户端播放回执词/毫秒级截断" if zh else "Word/ms receipt truncation",
            "rep": "pipecat · livekit-agents · vak",
        },
        {
            "x": 338,
            "accent": "indigo",
            "idx": "02",
            "title": "半级联架构" if zh else "Half-Cascade",
            "sub": "Audio LLM → Dedicated TTS",
            "p50": "Target ≤ 1.1 s",
            "text_val": "理解模型直接输出文本流" if zh else "Audio LLM emits text stream",
            "text_sub": "文本先于语音产出，音色统一可控" if zh else "Pre-speech text + unified TTS voice",
            "ep_val": "本地运行时完全自控" if zh else "Local Runtime Owned",
            "ep_col": "green",
            "ep_sub": "省去独立 ASR 定稿，保留副语言感知" if zh else "No ASR wait; retains paralinguistics",
            "tr_val": "同级联（自有 TTS 时间戳对齐）" if zh else "Aligned TTS word timestamps",
            "rep": "Ultravox · Step-Audio2 · vak",
        },
        {
            "x": 644,
            "accent": "purple",
            "idx": "03",
            "title": "端到端 S2S" if zh else "Native S2S",
            "sub": "Audio Tokens In → Audio Out",
            "p50": "0.87s / 工具2.1s" if zh else "0.87s / Tool 2.1s",
            "text_val": "仅伴随输出转写（无前置门控）" if zh else "Co-emitted transcript only",
            "text_sub": "无出声前完整文本，护栏属事后截断" if zh else "Post-hoc transcript moderation only",
            "ep_val": "多由上游服务端托管" if zh else "Upstream Server VAD",
            "ep_col": "orange",
            "ep_sub": "Server VAD（部分支持手动 commit）" if zh else "Server VAD (optional manual commit)",
            "tr_val": "依赖上游 truncate(audio_end_ms)" if zh else "Requires upstream item.truncate",
            "rep": "OpenAI / Gemini / Qwen Realtime",
        },
        {
            "x": 950,
            "accent": "green",
            "idx": "04",
            "title": "全双工架构" if zh else "Full-Duplex",
            "sub": "80 ms Frame-Synchronous I/O",
            "p50": "80 ms Frame Step",
            "text_val": "原生独白仅早于音频 80 ms" if zh else "Inner monologue +80 ms lead",
            "text_sub": "组装式 (Unmute) 仍继承级联文本层" if zh else "Assembled (Unmute) keeps cascade text",
            "ep_val": "模型内隐式逐帧采样" if zh else "Implicit Inside Model",
            "ep_col": "purple",
            "ep_sub": "每 80 ms 自主采样发声或静默 token" if zh else "Samples speak vs pad token @ 80 ms",
            "tr_val": "无显式回合截断（连续内部 KV 态）" if zh else "Continuous internal KV state",
            "rep": "Moshi (Native) · Unmute",
        },
    ]

    for idx, col in enumerate(cols):
        cx0 = col["x"]
        cw = 298.0
        mid = cx0 + cw / 2
        s.accent_card(cx0, 114, cw, 492, accent=col["accent"])
        s.pill(cx0 + 14, 128, 34, 20, col["idx"], accent=col["accent"], size=11, mono=True)
        s.text(cx0 + 56, 143, col["title"], 15, "fg", bold=True)
        pw = est_width(col["p50"], 11, mono=True) + 18
        s.pill(cx0 + cw - pw - 12, 128, pw, 20, col["p50"], accent=col["accent"], size=11, mono=True)
        s.text(cx0 + 14, 163, col["sub"], 11, "mute", mono=True)

        # Inset schematic well (y=174..394)
        s.rect(cx0 + 12, 174, cw - 24, 218, fill="inset", stroke="line", rx=6)
        if idx == 0:
            s.text(mid, 192, "16 kHz PCM / Opus 上行流" if zh else "16 kHz PCM / Opus Uplink", 11, "mute", "middle", mono=True)
            s.line(mid, 197, mid, 213, "mute", arrow=True)
            s.box_label(cx0 + 34, 214, cw - 68, 36, "流式 STT (Partial / Final)" if zh else "Streaming STT", "双向流预建连 · 融合判停" if zh else "Pre-opened bi-stream", fill="card", stroke="line_hi", bold_title=True)
            s.line(mid, 250, mid, 268, "blue", arrow=True)
            s.text(mid + 8, 263, "显式文本 + 门控" if zh else "text + gates", 11, "blue", bold=True)
            s.box_label(cx0 + 34, 269, cw - 68, 36, "非思考文本 LLM" if zh else "Non-Thinking Text LLM", "thinking=False · TTFT ~300 ms", fill="card", stroke="blue_line", bold_title=True)
            s.line(mid, 305, mid, 323, "blue", arrow=True)
            s.text(mid + 8, 318, "首短语 / token 流" if zh else "phrase / token", 11, "blue", bold=True)
            s.box_label(cx0 + 34, 324, cw - 68, 36, "双向流式 TTS" if zh else "Bi-Stream TTS", "句间预合成 · 词级时间戳" if zh else "Lookahead + word pts", fill="card", stroke="line_hi", bold_title=True)
            s.line(mid, 360, mid, 376, "mute", arrow=True)
            s.text(mid, 387, "24/48 kHz 下行播放 + 回执" if zh else "Paced Playout + Receipt", 11, "mute", "middle")
        elif idx == 1:
            s.text(mid, 192, "16 kHz 原生音频帧 + 语调" if zh else "16 kHz Raw Audio + Prosody", 11, "mute", "middle", mono=True)
            s.line(mid, 197, mid, 218, "mute", arrow=True)
            s.box_label(
                cx0 + 28,
                219,
                cw - 56,
                56,
                "多模态音频理解 LLM" if zh else "Audio-Understanding LLM",
                "原生消费音频编码 → 仅输出文本流" if zh else "Consumes audio → emits text only",
                fill="card",
                stroke="indigo_line",
                bold_title=True,
            )
            s.line(mid, 275, mid, 315, "blue", arrow=True)
            s.pill(mid - 66, 284, 132, 20, "出声前文本审核锚点" if zh else "Pre-Speech Text Gate", accent="blue", size=11)
            s.box_label(
                cx0 + 28,
                316,
                cw - 56,
                42,
                "自有可控流式 TTS" if zh else "Dedicated Streaming TTS",
                "克隆音色与工具直报 100% 统一" if zh else "Unified voice across model & cues",
                fill="card",
                stroke="line_hi",
                bold_title=True,
            )
            s.line(mid, 358, mid, 376, "mute", arrow=True)
            s.text(mid, 387, "24/48 kHz 下行播放 + 回执" if zh else "Paced Playout + Receipt", 11, "mute", "middle")
        elif idx == 2:
            mx = cx0 + 108
            s.text(mx, 192, "16/24 kHz 连续音频流" if zh else "16/24 kHz Audio Stream", 11, "mute", "middle")
            s.line(mx, 197, mx, 219, "mute", arrow=True)
            s.rect(cx0 + 24, 220, 168, 128, fill="card", stroke="purple_line", rx=6)
            s.text(mx, 244, "端到端 S2S 模型" if zh else "Realtime S2S Model", 13, "fg", "middle", bold=True)
            s.text(mx, 263, "原生音频进 · 原生音频出" if zh else "Audio-in · Audio-out", 11, "mute", "middle")
            s.line(cx0 + 38, 276, cx0 + 178, 276, "line")
            s.text(mx, 296, "副语言情感与超低延迟" if zh else "Rich prosody & low TTFA", 11, "purple", "middle")
            s.text(mx, 316, "异步输出伴随转写流" if zh else "Async output transcript", 11, "blue", "middle")
            s.text(mx, 335, "静默收口免二次生成" if zh else "Silent closure skips pass #2", 11, "green", "middle")
            # Tool sidecar
            s.line(cx0 + 192, 284, cx0 + 216, 284, "purple", arrow=True, arrow_start=True, dash=True)
            s.box_label(cx0 + 218, 254, 60, 60, "工具层" if zh else "Tools", "Gates", fill="purple_bg", stroke="purple_line", bold_title=True)
            s.line(mx, 348, mx, 376, "mute", arrow=True)
            s.text(mx, 387, "模型原生合成音轨" if zh else "Native Model Audio", 11, "mute", "middle")
        else:
            s.text(mid, 192, "双向 80 ms 帧级同步音频流" if zh else "80 ms Frame-Sync Duplex Audio", 11, "mute", "middle")
            s.line(mid - 32, 198, mid - 32, 222, "mute", arrow=True)
            s.line(mid + 32, 222, mid + 32, 198, "green", arrow=True)
            s.text(mid - 40, 214, "持续听" if zh else "Listen", 11, "mute", "end")
            s.text(mid + 40, 214, "同步说" if zh else "Speak", 11, "green", "start")
            s.box_label(
                cx0 + 24,
                224,
                cw - 48,
                64,
                "原生全双工模型 (Moshi)" if zh else "Native Full-Duplex (Moshi)",
                "双音频流 + 内心独白 · 无回合状态机" if zh else "Dual Mimi streams + inner monologue",
                fill="card",
                stroke="green_line",
                bold_title=True,
            )
            s.rect(cx0 + 24, 300, cw - 48, 82, fill="card", stroke="line_hi", dash=True, rx=6)
            s.text(cx0 + 36, 320, "组装式近全双工 (Unmute)" if zh else "Assembled Duplex (Unmute)", 12, "fg", bold=True)
            s.text(cx0 + 36, 339, "底层为流式 STT → LLM → 流式 TTS" if zh else "Streaming STT → LLM → TTS core", 11, "sub")
            s.text(cx0 + 36, 356, "利用 STT 停顿预测头持续监听插话" if zh else "Uses Kyutai STT pause prediction head", 11, "mute")
            s.text(cx0 + 36, 373, "支持即时打断，仍属轮次交替发言" if zh else "Instant barge-in; turn-alternating", 11, "mute")

        # 4 Structured Spec Rows (y=402..598)
        specs = [
            ("文本控制层" if zh else "Text Layer", col["text_val"], "fg", col["text_sub"]),
            ("判停控制权" if zh else "Endpointing", col["ep_val"], col["ep_col"], col["ep_sub"]),
            ("打断与截断" if zh else "Truncation", col["tr_val"], "sub", None),
            ("代表实现" if zh else "Ecosystem", col["rep"], "blue", None),
        ]
        sy = 408
        for idx_s, (sk, sv, scol, ssub) in enumerate(specs):
            if idx_s > 0:
                s.line(cx0 + 14, sy - 10, cx0 + cw - 14, sy - 10, "line")
            s.text(cx0 + 14, sy + 6, sk, 11, "mute")
            s.text(cx0 + cw - 14, sy + 6, sv, 12, scol, "end", bold=(idx_s < 2))
            if ssub:
                s.text(cx0 + cw - 14, sy + 23, ssub, 11, "mute", "end")
                sy += 44
            else:
                sy += 32

    # Bottom Full-Width 7 Cross-Cutting Mechanisms Bar (y=620..676)
    s.rect(32, 620, 1216, 56, fill="card", stroke="line_hi", rx=8)
    s.text(48, 653, "跨链路七大核心机制 →" if zh else "7 Core Mechanisms →", 13, "fg", bold=True)
    mechs = (
        [
            ("01 端点判停", "blue"),
            ("02 打断与实听截断", "orange"),
            ("03 首音重叠优化", "green"),
            ("04 工具静默收口", "purple"),
            ("05 权威会话重建", "indigo"),
            ("06 端侧 AEC/NS", "blue"),
            ("07 分段 Trace 评测", "green"),
        ]
        if zh
        else [
            ("01 Endpointing", "blue"),
            ("02 Barge-In Truncate", "orange"),
            ("03 First-Audio TTFA", "green"),
            ("04 Silent Closure", "purple"),
            ("05 Session Recovery", "indigo"),
            ("06 Client AEC/NS", "blue"),
            ("07 Trace & Eval", "green"),
        ]
    )
    mx = 212.0 if zh else 206.0
    for mlabel, maccent in mechs:
        mw = est_width(mlabel, 12) + 22.0
        s.pill(mx, 634, mw, 28, mlabel, accent=maccent, size=12, bold=True)
        mx += mw + 9.0

    return s.render()


def handbook_map(c: dict[str, str], lang: str) -> str:
    zh = lang == "zh"
    s = Svg(616, c)
    s.header(
        "REPOSITORY NAVIGATION MATRIX",
        "手册五层结构与机制-项目双向交叉索引" if zh else "Five-Layer Repository Architecture and Bidirectional Cross-Reference Matrix",
        "核心机制层（03）与 28 个开源项目层（04）构成双向源码对照矩阵；左侧为三类典型工程读者的检索切入路径"
        if zh
        else "Core Mechanisms (03) and 28 Codebase Audits (04) form a bidirectional audit matrix with three reader entry paths",
        accent="blue",
    )

    def draw_pills(y: float, items: list[str], accent: str | None = None, start_x: float = 396.0) -> list[float]:
        x = start_x
        centers: list[float] = []
        for label in items:
            pw = max(52.0, est_width(label, 13) + 18.0)
            if accent:
                s.pill(x, y, pw, 28, label, accent=accent, size=13, bold=True)
            else:
                s.rect(x, y, pw, 28, fill="elev", stroke="line_hi", rx=14)
                s.text(x + pw / 2, y + 18.5, label, 13, "sub", "middle")
            centers.append(x + pw / 2)
            x += pw + 8.0
        assert x <= 1236, f"Pills overflow: {x}"
        return centers

    # Layer 01
    s.rect(214, 118, 1034, 58, fill="card", stroke="line", rx=8)
    s.text(232, 143, "01 基础概念" if zh else "01 Foundations", 14, "fg", bold=True)
    s.text(232, 162, "术语口径与计算器" if zh else "Metrics & calculator", 12, "mute")
    draw_pills(133, ["音频基础", "流式 ASR", "流式 TTS", "VAD", "传输协议", "延迟预算", "首音计算器"] if zh else ["Audio", "ASR", "TTS", "VAD", "Transport", "Latency Budget", "Calculator"])

    # Layer 02
    s.rect(214, 194, 1034, 58, fill="card", stroke="line", rx=8)
    s.text(232, 219, "02 架构模式与专题" if zh else "02 Architectures", 14, "fg", bold=True)
    s.text(232, 238, "四类拓扑与四篇深度专题" if zh else "4 topologies & 4 essays", 12, "mute")
    draw_pills(209, ["级联", "半级联", "端到端 S2S", "全双工", "回合模型", "输出仲裁", "状态管理", "Skydive 专题"] if zh else ["Cascade", "Half-Cascade", "S2S", "Full-Duplex", "Turn Model", "Arbiter", "State", "Skydive Essay"])

    # Layer 03
    s.accent_card(214, 272, 1034, 62, accent="blue")
    s.text(232, 298, "03 七项核心机制" if zh else "03 Core Mechanisms", 14, "blue", bold=True)
    s.text(232, 318, "按工程问题主索引" if zh else "Primary mechanism index", 12, "mute")
    m_centers = draw_pills(
        289,
        ["端点判停", "打断与截断", "首音优化", "工具回合", "会话恢复", "音频前处理", "系统评测"]
        if zh
        else ["Endpointing", "Interruption", "First Audio", "Tool Calls", "Recovery", "Audio Prep", "Evaluation"],
        accent="blue",
    )

    # Layer 04
    s.accent_card(214, 442, 1034, 62, accent="indigo")
    s.text(232, 468, "04 开源项目 (28)" if zh else "04 Projects (28)", 14, "indigo", bold=True)
    s.text(232, 488, "锁定 commit 源码级拆解" if zh else "Commit-pinned code audits", 12, "mute")
    p_centers = draw_pills(
        459,
        ["编排框架 ×6", "全双工 ×2", "端到端 ×3", "ASR ×4", "TTS ×6", "判停/VAD ×2", "音频处理 ×3", "硬件端 ×2"]
        if zh
        else ["Frameworks ×6", "Duplex ×2", "E2E ×3", "ASR ×4", "TTS ×6", "Turn/VAD ×2", "Audio ×3", "Devices ×2"],
        accent="indigo",
    )

    # Layer 05
    s.rect(214, 522, 1034, 58, fill="card", stroke="line", rx=8)
    s.text(232, 547, "05 横向对比与选型" if zh else "05 Comparison", 14, "fg", bold=True)
    s.text(232, 566, "差异矩阵与决策树" if zh else "Matrices & decision tree", 12, "mute")
    draw_pills(537, ["编排框架对比矩阵", "开源模型与商用许可矩阵", "八问架构选型决策指南"] if zh else ["Framework Matrix", "Model & Commercial License Matrix", "8-Question Decision Guide"])

    edges = [(0, 0), (0, 5), (1, 0), (1, 2), (1, 7), (2, 3), (2, 4), (3, 0), (3, 2), (4, 0), (4, 1), (5, 6), (5, 7), (6, 0), (6, 3)]
    for mi, pi in edges:
        s.line(m_centers[mi], 334, p_centers[pi], 442, "blue", width=1.2, opacity=0.55)
    for mx in m_centers:
        s.circle(mx, 334, 3.0, "blue")
    for px in p_centers:
        s.circle(px, 442, 3.0, "indigo")

    s.text(232, 378, "正向：机制页附 28 项目对照表" if zh else "Forward: 28-project table", 12, "blue", bold=True)
    s.text(232, 400, "反向：项目页逐项核查 7 大机制" if zh else "Reverse: 7-mechanism audit", 12, "indigo", bold=True)

    # Left entry cards
    s.text(32, 260, "读者切入路径" if zh else "Reader Entry Paths", 12, "mute", bold=True)
    entries = (
        [
            (277, "排查特定技术问题", "→ 03 核心机制", "blue"),
            (447, "调研特定开源仓库", "→ 04 项目源码", "indigo"),
            (525, "新项目架构评估", "→ 05 选型指南", "green"),
        ]
        if zh
        else [
            (277, "By Mechanism", "→ 03 Mechanisms", "blue"),
            (447, "By Codebase", "→ 04 Projects", "indigo"),
            (525, "System Design", "→ 05 Decision Guide", "green"),
        ]
    )
    for ey, t1, t2, eacc in entries:
        s.accent_card(32, ey, 152, 52, accent=eacc)
        s.text(44, ey + 23, t1, 13, "fg", bold=True)
        s.text(44, ey + 41, t2, 12, eacc, bold=True)
        s.line(184, ey + 26, 212, ey + 26, eacc, arrow=True)

    return s.render()


def s2s_tool_closure(c: dict[str, str], lang: str) -> str:
    zh = lang == "zh"
    s = Svg(540, c)
    s.header(
        "S2S TOOL-CALL CLOSURE & LATENCY",
        "S2S 工具回合收口策略对比：回传再生成 vs 静默收口与本地直报"
        if zh
        else "S2S Tool-Turn Closure: Upstream Regeneration vs. Silent Closure & Local Playout",
        "消除回传后二次模型音频生成（≈ 1.2 s），并在播报中途打断时强制补发收口回执以保障后续回合 20/20 正常出声"
        if zh
        else "Silent closure + local template/TTS eliminates the ~1.2 s second S2S pass; interrupted calls still require explicit closure",
        accent="purple",
    )

    # Route A
    s.accent_card(32, 118, 1216, 120, accent="purple")
    s.text(50, 145, "路线 A：标准回传再生成（实测有内容首音 ≈ 2.10 s）" if zh else "Route A: Standard Upstream Regeneration (Measured Content First-Audio ≈ 2.10 s)", 14, "purple", bold=True)
    s.box_label(50, 162, 212, 58, "1. S2S 首轮推理" if zh else "1. S2S Pass #1", "function_call (≈ 0.80 s)", fill="inset", stroke="line_hi", bold_title=True)
    s.line(262, 191, 298, 191, "mute", arrow=True)
    s.box_label(300, 162, 204, 58, "2. 本地执行工具" if zh else "2. Execute Tool", "业务校验与执行 (1–50 ms)" if zh else "Gates & handler (1–50 ms)", fill="inset", stroke="line_hi")
    s.line(504, 191, 540, 191, "purple", arrow=True)
    s.box_label(542, 162, 276, 58, "3. 回传结果 + response.create" if zh else "3. Output + response.create", "强制触发上游二次模型推理" if zh else "Triggers second S2S pass", fill="purple_bg", stroke="purple_line", bold_title=True)
    s.line(818, 191, 854, 191, "purple", arrow=True)
    s.box_label(856, 162, 372, 58, "4. S2S 二次推理与合成（+1.20 s）" if zh else "4. S2S Pass #2 Synthesis (+1.20 s)", "耗时占全回合 57%，且数字与专名易被二次改写" if zh else "57% of turn latency; risk of paraphrasing facts", fill="purple_bg", stroke="purple_line", bold_title=True)

    # Route B
    s.accent_card(32, 256, 1216, 120, accent="green")
    s.text(50, 283, "路线 B：静默收口 + 本地模板 / 本地 TTS 直报（有内容首音 ≈ 1.15–1.30 s，净省 ≈ 0.85 s）" if zh else "Route B: Silent Closure + Local Verbatim / TTS Playout (Content First-Audio ≈ 1.15–1.30 s, Saves ≈ 0.85 s)", 14, "green", bold=True)
    s.box_label(50, 300, 212, 58, "1. S2S 首轮推理" if zh else "1. S2S Pass #1", "function_call (≈ 0.80 s)", fill="inset", stroke="line_hi", bold_title=True)
    s.line(262, 329, 298, 329, "mute", arrow=True)
    s.box_label(300, 300, 204, 58, "2. 前置门控与执行" if zh else "2. Gates & Execution", "幂等键去重 (1–50 ms)" if zh else "Idempotent run (1–50 ms)", fill="inset", stroke="line_hi")
    s.line(504, 329, 540, 329, "green", arrow=True)
    s.box_label(542, 300, 292, 58, "3. 静默收口（省略 response.create）" if zh else "3. Silent Closure (Omit Create)", "仅回传 function_call_output 闭合调用" if zh else "Sends function_call_output only", fill="green_bg", stroke="green_line", bold_title=True)
    s.line(834, 329, 870, 329, "green", arrow=True)
    s.box_label(872, 300, 356, 58, "4. 输出仲裁器播报模板 / 本地 TTS" if zh else "4. Arbiter Plays Template / TTS", "措辞 100% 确定，按客户端播放回执写入历史" if zh else "Deterministic wording; tracked by play receipt", fill="green_bg", stroke="green_line", bold_title=True)

    # Barge-in Closure Invariant
    s.accent_card(32, 394, 1216, 118, accent="orange")
    s.text(50, 421, "播报中途打断收口不变量（实测 40 次工具回合打断对照实验）" if zh else "Mid-Playback Barge-In Closure Invariant (Controlled 40-Trial Interruption Benchmark)", 14, "orange", bold=True)
    s.box_label(
        50,
        436,
        560,
        58,
        "反例：打断后仅取消播放、遗留悬空未闭合调用" if zh else "Anti-Pattern: Cancel Playout Without Closing Tool State",
        "后续回合正常恢复出声率：15 / 20（模型易沉默或重复调用）" if zh else "Next-turn speech recovery: 15 / 20 turns (risk of silent stalls)",
        fill="inset",
        stroke="line_hi",
    )
    s.line(610, 465, 658, 465, "orange", arrow=True)
    s.box_label(
        660,
        436,
        568,
        58,
        '规范：打断时强制补发最小收口回执 {"interrupted": true}' if zh else 'Invariant: Emit Minimal Closure {"interrupted": true}',
        "后续回合正常恢复出声率：20 / 20（0 死锁 · 0 重复执行）" if zh else "Next-turn recovery: 20 / 20 turns (0 deadlocks, 0 duplicates)",
        fill="orange_bg",
        stroke="orange_line",
        bold_title=True,
    )
    return s.render()


def project_landscape(c: dict[str, str], lang: str) -> str:
    zh = lang == "zh"
    s = Svg(664, c)
    s.header(
        "28 OPEN-SOURCE CODEBASE LANDSCAPE",
        "28 个开源语音项目在实时链路中的职责分布" if zh else "Functional Placement of the 28 Audited Open-Source Projects",
        "上层为跨组件编排框架与完整参考服务端；下层按音频信号从硬件采集到语音合成的端到端流向划分为六个模块域"
        if zh
        else "Top tier spans multi-component orchestration runtimes; bottom columns follow signal flow from device capture to TTS synthesis",
        accent="blue",
    )

    s.accent_card(32, 114, 1216, 98, accent="blue")
    s.text(50, 141, "编排运行时与完整系统 (8)" if zh else "Orchestration Runtimes & Complete Servers (8)", 14, "blue", bold=True)
    s.text(
        244 if zh else 390,
        141,
        "虚线右侧的 unmute 与 xiaozhi-esp32-server 为绑定固定链路拓扑的业务服务端"
        if zh
        else "Right of dashed divider: fixed-topology end-to-end reference servers",
        12,
        "mute",
    )

    fw_boxes = [
        (50, 96, "pipecat"),
        (158, 126, "pipecat-flows"),
        (296, 134, "livekit-agents"),
        (442, 136, "TEN Framework"),
        (590, 200, "openai-realtime-agents"),
        (802, 156, "qwen-audio-agent"),
    ]
    for fx, fw, name in fw_boxes:
        s.box_label(fx, 156, fw, 38, name, fill="inset", stroke="blue_line", bold_title=True)

    s.line(972, 150, 972, 198, "blue", dash=True)
    s.box_label(986, 156, 80, 38, "unmute", fill="inset", stroke="indigo_line", bold_title=True)
    s.box_label(1076, 156, 156, 38, "xiaozhi-esp32-server", fill="inset", stroke="indigo_line", bold_title=True)

    columns = [
        (
            32,
            172,
            "设备与传输 (2)" if zh else "Device & Transport",
            "orange",
            [
                ("xiaozhi-esp32", "ESP32 语音固件" if zh else "ESP32 MCU firmware"),
                ("aiortc", "纯 Python WebRTC" if zh else "Pure Python WebRTC"),
            ],
        ),
        (
            218,
            224,
            "音频前处理 (2)" if zh else "Audio Prep",
            "blue",
            [
                ("rnnoise", "48 kHz 轻量神经网络降噪" if zh else "48 kHz neural NS"),
                ("webrtc-audio-processing", "端侧 AEC3 / NS / AGC2" if zh else "Client AEC3 / NS / AGC2"),
            ],
        ),
        (
            456,
            174,
            "VAD 与判停 (2)" if zh else "VAD & Turn EOT",
            "green",
            [
                ("ten-vad", "16 kHz 低延迟帧级 VAD" if zh else "Frame-level VAD"),
                ("smart-turn", "8 s 声学原生语义判停" if zh else "Acoustic EOT model"),
            ],
        ),
        (
            644,
            190,
            "语音识别 ASR (4)" if zh else "ASR (4)",
            "blue",
            [
                ("FunASR", "流式 + 离线 2pass" if zh else "Streaming 2-pass"),
                ("SenseVoice", "整句多任务语音理解" if zh else "Full-utterance ASR"),
                ("FireRedASR", "高准确率整句识别" if zh else "AED / LLM offline ASR"),
                ("sherpa-onnx", "跨平台流式 ONNX 运行时" if zh else "Cross-platform ONNX"),
            ],
        ),
        (
            848,
            194,
            "音频模型与全双工 (4)" if zh else "Audio LLM & Duplex",
            "purple",
            [
                ("Qwen3-Omni", "Thinker-Talker MoE" if zh else "Thinker-Talker MoE"),
                ("Step-Audio2", "原生工具调用音频模型" if zh else "Native tool-call audio"),
                ("Ultravox", "音频直出文本流" if zh else "Audio-in, text-out"),
                ("Moshi", "80 ms 原生全双工" if zh else "80 ms native duplex"),
            ],
        ),
        (
            1056,
            192,
            "语音合成 TTS (6)" if zh else "TTS (6)",
            "indigo",
            [
                ("CosyVoice", "支持 bistream 文本流入" if zh else "Bistream text-in"),
                ("fish-speech", "Dual-AR 自由表现力标签" if zh else "Dual-AR paralinguistic"),
                ("IndexTTS", "25 Hz 音色情感解耦" if zh else "25 Hz timbre/emotion"),
                ("Spark-TTS", "BiCodec + Triton 流式" if zh else "BiCodec + Triton"),
                ("FireRedTTS2", "80 ms 逐帧多码本流式" if zh else "80 ms frame streaming"),
                ("VoxCPM", "48 kHz 连续扩散流式" if zh else "48 kHz continuous VAE"),
            ],
        ),
    ]

    for cx, cw, heading, acc, cards in columns:
        s.accent_card(cx, 230, cw, 376, accent=acc)
        s.text(cx + cw / 2, 257, heading, 13, acc, "middle", bold=True)
        for i, (name, desc) in enumerate(cards):
            cy = 272 + i * 53
            is_moshi = name == "Moshi"
            s.box_label(
                cx + 10,
                cy,
                cw - 20,
                44,
                name,
                desc,
                fill="purple_bg" if is_moshi else "inset",
                stroke=f"{acc}_line" if is_moshi else "line_hi",
                dash=is_moshi,
                bold_title=True,
            )

    s.text(32, 636, "端到端信号流向" if zh else "End-to-End Signal Direction", 12, "mute", bold=True)
    s.line(136 if zh else 212, 632, 1244, 632, "blue", arrow=True, width=1.6)
    return s.render()


def skydive_architecture(c: dict[str, str], lang: str) -> str:
    zh = lang == "zh"
    s = Svg(616, c)
    s.header(
        "OPENAI SKYDIVE · DUPLEX COMPUTER-USE ARCHITECTURE",
        "OpenAI Skydive 架构演进：从离散截图轮询到全双工实时音视频桌面控制"
        if zh
        else "OpenAI Skydive Architecture: From Screenshot Polling to Duplex Audio-Visual Control",
        "同一基座模型（GPT-6.1 Terra）下重构流式交互闭环：OSWorld 2.1 平均耗时由约 11 分钟降至约 2 分钟，峰值达 300 次点击/分钟"
        if zh
        else "Same GPT-6.1 Terra backbone over continuous WebRTC AV streams: OSWorld 2.1 drops from ~11 min to ~2 min (up to 300 clicks/min)",
        accent="blue",
    )

    # Top Legacy Baseline Strip
    s.rect(32, 114, 1216, 100, fill="card", stroke="line_hi", dash=True, rx=8)
    s.text(
        50,
        138,
        "传统回合制截图轮询环路（约 10–12 次点击/分钟 · 单步周转 5–6 s · 执行期无法语音插话纠偏）"
        if zh
        else "Legacy Turn-Based Screenshot Polling Loop (~10–12 clicks/min · 5–6 s per step · no mid-action voice steering)",
        12,
        "mute",
        bold=True,
    )
    legacy_steps = (
        [
            (50, 262, "1. 定时静态截屏编码", "每步生成完整高分辨率图像"),
            (344, 280, "2. HTTP 上传与全量 Prefill", "重复编码全屏视觉 Token"),
            (656, 272, "3. 串行推理单步坐标", "等待完整思维链收敛后输出"),
            (960, 270, "4. 注入点击并盲等刷新", "休眠等待 UI 稳定再截下一帧"),
        ]
        if zh
        else [
            (50, 262, "1. Static Screenshot", "Full-frame PNG/JPEG encode"),
            (344, 280, "2. Upload & Full Prefill", "Re-prefills visual tokens"),
            (656, 272, "3. Sequential Inference", "Waits for full reasoning"),
            (960, 270, "4. Act & Blindly Wait", "Stalls until next snapshot"),
        ]
    )
    for idx, (lx, lw, t1, t2) in enumerate(legacy_steps):
        s.box_label(lx, 150, lw, 50, t1, t2, fill="inset", stroke="line_hi")
        if idx < 3:
            s.line(lx + lw, 175, legacy_steps[idx + 1][0] - 2, 175, "mute", arrow=True)

    # Lower Skydive Main Architecture (y=234..584)
    # Left Client Column (x=32..366)
    s.accent_card(32, 234, 334, 350, accent="blue")
    s.text(50, 262, "macOS 桌面客户端层 (macOS 26+)" if zh else "macOS Desktop Client (macOS 26+)", 14, "fg", bold=True)
    s.text(50, 281, "原生连续流采集、双模图层与物理抢占" if zh else "Continuous capture, overlays & local preemption", 12, "mute")

    s.box_label(50, 298, 298, 58, "ScreenCaptureKit 连续视频流" if zh else "ScreenCaptureKit H.264 Feed", "H.264 硬件帧间编码（P-frame 残差）" if zh else "Hardware H.264 inter-frame encoding", fill="blue_bg", stroke="blue_line", bold_title=True)
    s.box_label(50, 368, 298, 58, "全双工麦克风拾音 + 键盘输入" if zh else "Full-Duplex Mic & Text Input", "免前置 ASR 直传原生音频流，随时插话" if zh else "Raw audio tokens; live mid-task steering", fill="blue_bg", stroke="blue_line")
    s.box_label(50, 438, 298, 58, "专属代理游标 + 顶层透明批注层" if zh else "Agent Cursor & Screen Overlays", "Accessibility 注入动作 / 绘制高亮导引框" if zh else "Accessibility actions & visual annotations", fill="green_bg", stroke="green_line", bold_title=True)
    s.box_label(50, 508, 298, 58, "物理外设无条件最高抢占（硬熔断）" if zh else "Hardware Input Preemption", "物理移动鼠标或连按 Esc×2 单周期接管" if zh else "Physical mouse move or Esc×2 halts agent", fill="orange_bg", stroke="orange_line", bold_title=True)

    # Center WebRTC Transport Bridge (x=392..552)
    s.accent_card(392, 306, 160, 198, accent="indigo", fill="inset")
    s.text(472, 336, "WebRTC 双工栈" if zh else "WebRTC Stack", 14, "indigo", "middle", bold=True)
    s.pill(408, 348, 128, 20, "LiveKitWebRTC", accent="indigo", size=11, mono=True)
    s.text(472, 386, "/realtime/sd", 12, "blue", "middle", mono=True)
    s.line(408, 398, 536, 398, "line")
    s.text(472, 420, "UDP 免队头阻塞" if zh else "UDP no HOL block", 12, "fg", "middle", bold=True)
    s.text(472, 442, "RTP 音画时钟对齐" if zh else "RTP AV clock sync", 11, "sub", "middle")
    s.text(472, 462, "DataChannel 控制" if zh else "DataChannel events", 11, "mute", "middle")
    s.text(472, 482, "内存态零持久化留存" if zh else "Ephemeral memory", 11, "green", "middle")

    s.line(348, 332, 390, 332, "blue", arrow=True)
    s.line(348, 396, 390, 396, "blue", arrow=True)
    s.line(390, 466, 350, 466, "green", arrow=True)

    s.line(552, 352, 594, 352, "blue", arrow=True)
    s.line(594, 426, 554, 426, "green", arrow=True)
    s.line(594, 484, 554, 484, "orange", arrow=True, dash=True)

    # Right Cloud Engine & Concurrent Safety Stack (x=596..1248)
    s.accent_card(596, 234, 652, 350, accent="purple")
    s.text(616, 262, "云端流式多模态推理与同步安全栈（GPT-6.1 Terra）" if zh else "Cloud Streaming Multimodal Engine & Safety Stack (GPT-6.1 Terra)", 14, "purple", bold=True)
    s.text(616, 281, "Default 档提速 17× · Fastest 档提速 26×（峰值 300–322 次点击/分钟）" if zh else "17x faster on Default tier · 26x faster on Fastest tier (300–322 clicks/min peak)", 12, "mute")

    s.box_label(616, 298, 296, 76, "连续音视频联合状态感知" if zh else "Continuous Audio-Visual State", "增量视频跟踪 + 话未说完抢先寻路导航" if zh else "Incremental video + speculative UI nav", fill="blue_bg", stroke="blue_line", bold_title=True)
    s.box_label(932, 298, 296, 76, "实时转向冲刷（Live Steering）" if zh else "Live Steering Queue Flush", "新语音到达即冲刷在途动作队列重规划" if zh else "Flushes action queue on voice barge-in", fill="indigo_bg", stroke="indigo_line", bold_title=True)

    s.box_label(616, 388, 296, 76, "高频动作流与视觉批注输出" if zh else "High-Rate Action & Overlay Stream", "200 ms 级键鼠控制流 + 屏幕教学高亮框" if zh else "~200 ms cursor/key stream + UI overlays", fill="green_bg", stroke="green_line", bold_title=True)
    s.box_label(932, 388, 296, 76, "规划流与解说流速率解耦" if zh else "Decoupled Planning & Narration", "高频静默 UI 规划与自然语速解说并行" if zh else "~5 Hz UI actions + natural-pace speech", fill="purple_bg", stroke="purple_line", bold_title=True)

    s.rect(616, 478, 612, 88, fill="orange_bg", stroke="orange_line", rx=6)
    s.text(632, 502, "三层同步安全防御栈（抵御屏幕间接视觉提示词注入与超高速误操作）" if zh else "Synchronous Safety Stack (Defending Against Visual Prompt Injection at 300 CPM)", 13, "orange", bold=True)
    s.text(632, 524, "1. 模型内部激活态探针（Activation Probes）：前向推理内联零往返监测异常意图偏移，联动次级拦截器" if zh else "1. Internal Activation Probes: inline zero-RTT hidden-state monitoring feeding secondary action blockers", 12, "fg")
    s.text(632, 546, "2. 高后果动作确定性门控（Review Gates）：删除文件、外发消息等不可逆操作自动暂停并要求人工确认" if zh else "2. Consequential Action Gates: automatic pause requiring explicit human approval before delete/send actions", 12, "sub")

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
            (OUT / f"{name}-{theme}.svg").write_text(fn(PAL[theme], "zh"), encoding="utf-8")
            (OUT / f"{name}-en-{theme}.svg").write_text(fn(PAL[theme], "en"), encoding="utf-8")
            count += 2
    print(f"Generated {count} vector SVG files in {OUT}")


if __name__ == "__main__":
    main()
