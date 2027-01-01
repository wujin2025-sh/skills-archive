#!/usr/bin/env python3
"""Measure the real rendered size of inline Mermaid flowcharts in ba-*.md files.

Renders every ```mermaid flowchart block with the local mermaid.min.js inside
headless Google Chrome (no puppeteer / mmdc / network required), then reports
each block's natural width x height and the effective display at a typical
Obsidian reading width.

Gate (inline flowcharts):
  - ratio (W/H) must be within [MIN_RATIO, MAX_RATIO]
  - effective font scale at READ_WIDTH must be >= MIN_SCALE
    (scale = min(1, READ_WIDTH / W); a very wide chart is shrunk -> tiny text)

Usage:
  python3 mermaid_measure.py --all [--vault VAULT] [--variants] [--json] [--only-bad]
  python3 mermaid_measure.py file1.md [file2.md ...]

--variants  also render the TD<->LR swapped version of each block and report it,
            so the caller can pick the direction that fits the reading band.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List

CHROME = os.environ.get(
    "CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
)
MERMAID_JS = os.environ.get(
    "MERMAID_JS",
    str(Path.home() / ".npm-global/lib/node_modules/@slidev/cli/node_modules/mermaid/dist/mermaid.min.js"),
)

READ_WIDTH = 760.0   # typical Obsidian reading pane width (px)
MIN_RATIO = 0.55     # narrower than this = tall skinny strip
MAX_RATIO = 2.60     # wider than this = flat strip
MIN_SCALE = 0.72     # text shrunk below 72% of natural size is hard to read

BLOCK_RE = re.compile(r"```mermaid\s*\n(.*?)```", re.S)
DIR_RE = re.compile(r"^(\s*flowchart\s+)(TD|TB|LR|RL|BT)\b", re.M)


def collect(files: List[Path]) -> List[Dict]:
    items = []
    for p in files:
        text = p.read_text(encoding="utf-8")
        for idx, m in enumerate(BLOCK_RE.finditer(text)):
            code = m.group(1)
            dm = DIR_RE.search(code)
            if not dm:
                continue  # only flowcharts
            line = text[: m.start()].count("\n") + 1
            items.append({"file": str(p), "line": line, "idx": idx, "dir": dm.group(2), "code": code})
    return items


def swap_dir(code: str) -> str:
    def rep(m):
        d = m.group(2)
        nd = "LR" if d in ("TD", "TB", "BT") else "TD"
        return m.group(1) + nd
    return DIR_RE.sub(rep, code, count=1)


def render_all(codes: List[str], keep_svg: bool = False) -> List[Dict]:
    with tempfile.TemporaryDirectory() as td:
        data_js = Path(td) / "data.js"
        data_js.write_text("window.__CODES__ = " + json.dumps(codes, ensure_ascii=False) + ";", encoding="utf-8")
        page = Path(td) / "page.html"
        page.write_text(
            f"""<!doctype html><html><head><meta charset="utf-8">
<style>body{{font-family:-apple-system,'PingFang SC',sans-serif;font-size:16px;width:4000px}}</style>
<script src="file://{html.escape(MERMAID_JS)}"></script>
<script src="file://{data_js}"></script></head><body><pre id="out">PENDING</pre>
<script>
(async () => {{
  const KEEP_SVG = {str(keep_svg).lower()};
  mermaid.initialize({{startOnLoad:false, securityLevel:'loose'}});
  const res = [];
  for (let i = 0; i < window.__CODES__.length; i++) {{
    try {{
      const {{svg}} = await mermaid.render('m' + i, window.__CODES__[i]);
      const holder = document.createElement('div');
      holder.innerHTML = svg;
      document.body.appendChild(holder);
      const el = holder.querySelector('svg');
      let w = 0, h = 0;
      const vb = el.getAttribute('viewBox');
      if (vb) {{ const p = vb.split(/\\s+/).map(Number); w = p[2]; h = p[3]; }}
      res.push(KEEP_SVG ? {{ok:true, w:w, h:h, svg:svg}} : {{ok:true, w:w, h:h}});
      holder.remove();
    }} catch (e) {{
      res.push({{ok:false, err:String(e).slice(0,160)}});
    }}
  }}
  document.getElementById('out').textContent = 'RESULT_JSON:' + JSON.stringify(res) + ':END';
}})();
</script></body></html>""",
            encoding="utf-8",
        )
        cmd = [
            CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
            "--allow-file-access-from-files", "--virtual-time-budget=180000",
            "--dump-dom", f"file://{page}",
        ]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=600).stdout
    m = re.search(r"RESULT_JSON:(.*?):END", out, re.S)
    if not m:
        raise RuntimeError("Chrome render produced no result (check CHROME_BIN / MERMAID_JS)")
    return json.loads(html.unescape(m.group(1)))


def screenshot(results: List[Dict], labels: List[str], out_dir: Path) -> None:
    """Rasterize rendered SVGs to PNG (at READ_WIDTH display size) for visual QA."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    for r, label in zip(results, labels):
        if not r.get("ok") or not r.get("svg"):
            continue
        w, h = r["w"], r["h"]
        scale = min(1.0, READ_WIDTH / w) if w else 1.0
        dw, dh = int(w * scale) + 16, int(h * scale) + 16
        page = out_dir / f"{label}.html"
        page.write_text(
            "<!doctype html><html><head><meta charset='utf-8'><style>body{margin:8px;background:#fff}"
            f"svg{{width:{int(w*scale)}px !important;height:{int(h*scale)}px !important;max-width:none !important}}</style>"
            f"</head><body>{r['svg']}</body></html>",
            encoding="utf-8",
        )
        png = out_dir / f"{label}.png"
        subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
             f"--window-size={dw},{dh}", f"--screenshot={png}", f"file://{page}"],
            capture_output=True, text=True, timeout=120,
        )
        page.unlink(missing_ok=True)


def judge(w: float, h: float) -> Dict:
    ratio = w / h if h else 0.0
    scale = min(1.0, READ_WIDTH / w) if w else 0.0
    disp_w, disp_h = w * scale, h * scale
    issues = []
    if ratio < MIN_RATIO:
        issues.append("TALL")
    if ratio > MAX_RATIO:
        issues.append("FLAT")
    if scale < MIN_SCALE:
        issues.append("TINY")
    return {"ratio": round(ratio, 2), "scale": round(scale, 2),
            "disp": f"{int(disp_w)}x{int(disp_h)}", "issues": issues}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--vault", default="/Volumes/Macintosh HD_Data/obsidian")
    ap.add_argument("--variants", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--only-bad", action="store_true")
    ap.add_argument("--shot", help="Directory to write PNG screenshots (display size @ READ_WIDTH) for visual QA")
    a = ap.parse_args()

    files = sorted((Path(a.vault) / "200_Knowledge").rglob("ba-*.md")) if a.all else [Path(f) for f in a.files]
    if not files:
        ap.print_help()
        return 2
    items = collect(files)
    codes = [it["code"] for it in items]
    if a.variants:
        codes += [swap_dir(it["code"]) for it in items]
    results = render_all(codes, keep_svg=bool(a.shot))
    n = len(items)
    if a.shot:
        labels = [f"{Path(it['file']).stem}-L{it['line']}" for it in items]
        screenshot(results[:n], labels, Path(a.shot))
    bad = 0
    for i, it in enumerate(items):
        r = results[i]
        it.pop("code")
        if not r.get("ok"):
            it.update({"render_error": r.get("err")})
            bad += 1
            continue
        it.update({"w": int(r["w"]), "h": int(r["h"])}, **judge(r["w"], r["h"]))
        if a.variants:
            rv = results[n + i]
            if rv.get("ok"):
                it["alt"] = {"w": int(rv["w"]), "h": int(rv["h"]), **judge(rv["w"], rv["h"])}
        if it["issues"]:
            bad += 1

    if a.json:
        print(json.dumps(items, ensure_ascii=False, indent=1))
    else:
        for it in items:
            if a.only_bad and not it.get("issues") and not it.get("render_error"):
                continue
            rel = Path(it["file"]).name
            if it.get("render_error"):
                print(f"ERR  {rel} L{it['line']} {it['render_error']}")
                continue
            tag = ",".join(it["issues"]) or "OK"
            alt = ""
            if "alt" in it:
                alt = f" | alt {it['alt']['w']}x{it['alt']['h']} r={it['alt']['ratio']} s={it['alt']['scale']} {','.join(it['alt']['issues']) or 'OK'}"
            print(f"{tag:10s} {rel} L{it['line']} {it['dir']} {it['w']}x{it['h']} r={it['ratio']} s={it['scale']} disp={it['disp']}{alt}")
    print(f"\nSummary: {n} flowchart(s) | {n - bad} OK | {bad} out of reading band "
          f"(ratio {MIN_RATIO}~{MAX_RATIO}, scale>={MIN_SCALE} @ {int(READ_WIDTH)}px)",
          file=sys.stderr if a.json else sys.stdout)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
