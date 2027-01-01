#!/usr/bin/env python3
"""Export .drawio files to SVG via local Draw.io Desktop CLI and enforce quality gates.

Checks enforced after export:
  - Every <mxCell edge="1"> in the .drawio source includes `rounded=0`
  - Exported SVG viewBox ratio is within 1.20:1 ~ 1.85:1
  - Exported SVG viewBox height >= 340px

Usage:
  python3 export_drawio.py <file1.drawio> [<file2.drawio> ...] [--border 8]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

DRAWIO_BIN = "/Applications/draw.io.app/Contents/MacOS/draw.io"
MIN_RATIO = 1.20
MAX_RATIO = 1.85
MIN_HEIGHT = 340.0


def check_drawio_rounded(drawio_path: Path) -> int:
    xml = drawio_path.read_text(encoding="utf-8", errors="ignore")
    return sum(
        1
        for tag in re.findall(r"<mxCell\b[^>]*>", xml)
        if 'edge="1"' in tag and "rounded=0" not in tag
    )


def read_svg_size(svg_path: Path) -> tuple[float, float]:
    txt = svg_path.read_text(encoding="utf-8", errors="ignore")[:1200]
    m_vb = re.search(r'viewBox="([^"]+)"', txt)
    if m_vb:
        parts = m_vb.group(1).split()
        if len(parts) == 4:
            return float(parts[2]), float(parts[3])
    m_w = re.search(r'width="([\d.]+)(?:px)?"', txt)
    m_h = re.search(r'height="([\d.]+)(?:px)?"', txt)
    if m_w and m_h:
        return float(m_w.group(1)), float(m_h.group(1))
    return 0.0, 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description="Export .drawio to SVG with quality checks.")
    parser.add_argument("files", nargs="+", help="One or more .drawio files")
    parser.add_argument("--border", type=int, default=8, help="SVG export border pixels (default: 8)")
    parser.add_argument("--drawio-bin", default=DRAWIO_BIN, help="Path to draw.io executable")
    parser.add_argument(
        "--sandbox",
        action="store_true",
        help="Keep Electron sandbox enabled (default: pass --no-sandbox; required on this macOS host)",
    )
    args = parser.parse_args()

    if not Path(args.drawio_bin).is_file():
        print(f"ERROR: draw.io CLI not found: {args.drawio_bin}", file=sys.stderr)
        return 2

    failed = 0
    for f in args.files:
        src = Path(f).resolve()
        if not src.is_file() or src.suffix.lower() != ".drawio":
            print(f"ERROR: invalid .drawio file: {src}", file=sys.stderr)
            failed += 1
            continue
        dst = src.with_suffix(".svg")
        cmd = [
            args.drawio_bin,
            "--export",
            "--format",
            "svg",
            "--border",
            str(args.border),
            "--output",
            str(dst),
            str(src),
        ]
        if not args.sandbox:
            cmd.append("--no-sandbox")
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not dst.is_file():
            print(f"FAIL {src.name}: export failed (rc={res.returncode}) {res.stderr.strip()}")
            failed += 1
            continue

        w, h = read_svg_size(dst)
        ratio = (w / h) if h else 0.0
        non_r0 = check_drawio_rounded(src)
        issues = []
        if not (MIN_RATIO <= ratio <= MAX_RATIO):
            issues.append(f"ratio {ratio:.2f}:1 outside {MIN_RATIO:.2f}~{MAX_RATIO:.2f}")
        if h < MIN_HEIGHT:
            issues.append(f"height {int(h)} < {int(MIN_HEIGHT)}")
        if non_r0:
            issues.append(f"r0_miss={non_r0}")

        if issues:
            failed += 1
            print(f"WARN {dst.name} | {int(w)}x{int(h)} ({ratio:.2f}:1) | {'; '.join(issues)}")
        else:
            print(f"OK   {dst.name} | {int(w)}x{int(h)} ({ratio:.2f}:1) | r0_miss=0")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
