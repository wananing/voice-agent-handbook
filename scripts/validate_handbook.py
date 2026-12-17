#!/usr/bin/env python3
"""Validate handbook Markdown links, SVG light/dark pairs, and skill helper scripts."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "node_modules", ".vitepress", "public", "_templates"}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
ATTR_RE = re.compile(r'\b(?:src|srcset)="([^"]+)"')
FENCE_RE = re.compile(r"^```")


def should_skip(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in SKIP_DIRS or part.endswith("-workspace") for part in rel.parts):
        return True
    return False


def check_links() -> list[str]:
    errors: list[str] = []
    for md in sorted(ROOT.rglob("*.md")):
        if should_skip(md):
            continue
        in_fence = False
        for lineno, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            if FENCE_RE.match(line.strip()):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            # Strip inline code spans before scanning links
            cleaned = re.sub(r"`[^`]*`", "", line)
            targets = [m.group(1).strip() for m in LINK_RE.finditer(cleaned)]
            targets.extend(m.group(1).strip() for m in ATTR_RE.finditer(cleaned))
            for raw in targets:
                target = raw.split()[0]  # drop optional markdown link title
                if (
                    not target
                    or target.startswith(("#", "http://", "https://", "mailto:", "data:"))
                    or target.startswith("<")
                ):
                    continue
                rel_part = unquote(target.split("#", 1)[0].split("?", 1)[0])
                if not rel_part:
                    continue
                candidate = (md.parent / rel_part).resolve()
                # VitePress clean routes (e.g. /calculator -> 01-foundations/calculator.md)
                if not candidate.exists() and not Path(rel_part).suffix:
                    md_candidate = (md.parent / f"{rel_part}.md").resolve()
                    if md_candidate.exists():
                        continue
                if not candidate.exists():
                    errors.append(f"{md.relative_to(ROOT)}:{lineno}: broken link -> {raw}")
    return errors


def check_svg_pairs() -> list[str]:
    errors: list[str] = []
    assets = ROOT / "assets"
    lights = {p.name.removesuffix("-light.svg") for p in assets.glob("*-light.svg")}
    darks = {p.name.removesuffix("-dark.svg") for p in assets.glob("*-dark.svg")}
    for missing_dark in sorted(lights - darks):
        errors.append(f"assets/{missing_dark}-light.svg has no matching -dark.svg")
    for missing_light in sorted(darks - lights):
        errors.append(f"assets/{missing_light}-dark.svg has no matching -light.svg")
    return errors


def check_skill_scripts() -> list[str]:
    errors: list[str] = []
    scripts = ROOT / "skills" / "voice-agent-handbook" / "scripts"
    cmds = [
        [sys.executable, str(scripts / "latency_budget.py"), "--preset", "cascade-naive", "--preset", "s2s-button"],
        [sys.executable, str(scripts / "trace_check.py"), "--quiet", str(scripts / "trace_example.jsonl")],
    ]
    for cmd in cmds:
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            errors.append(f"command failed ({' '.join(cmd)}):\n{proc.stderr or proc.stdout}")
    return errors


def main() -> int:
    errors = [*check_links(), *check_svg_pairs(), *check_skill_scripts()]
    if errors:
        print(f"Handbook validation failed ({len(errors)} issue(s)):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("Handbook validation passed: all relative links, SVG pairs, and skill scripts OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
