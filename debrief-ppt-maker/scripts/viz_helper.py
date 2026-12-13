# -*- coding: utf-8 -*-
"""核心专项「少字多图」图示组件注入 / 正文替换工具（幂等）。

把 references/viz_components.css 的 5 类 CSS 组件注入述职 HTML，
并可把指定 SLIDE 的双栏长文字区（two-col flex-fill）替换为 viz-grid 图示块。

用法：
  # 只注入 CSS（不动画面内容）
  python viz_helper.py --html <述职.html> --css-only

  # 替换某一页正文（body-file 为仅含 <div class="viz-grid">…</div> 的片段）
  python viz_helper.py --html <述职.html> --slide 3 --body-file p03.html

  # 一次替换多页
  python viz_helper.py --html <述职.html> --slide 3 --body-file p03.html \
      --slide 4 --body-file p04.html

设计要点：
  - CSS 由 CSS_MARK 判定幂等，注入在第二个 </style> 前（与母版一致）。
  - 页定位用 <!-- ==== SLIDE n: ... ==== --> 注释切片，替换区间为
    two-col 起点 → 页脚条（background: #EEF4FB）前最近的独立 </div>。
  - 首次改动自动备份 <html>.bak.viz（备份只建一次）。
  - 新季度若页注释格式不同，先用 --dry-run 确认边界，不要盲目替换。
"""
import argparse
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CSS_FILE = os.path.join(HERE, os.pardir, "references", "viz_components.css")
CSS_MARK = "/* VIZ-COMPONENTS · 核心专项少字多图 */"


def ensure_backup(path, suffix=".bak.viz"):
    bak = path + suffix
    if not os.path.exists(bak):
        shutil.copy2(path, bak)
        return bak
    return None


def inject_css(html):
    with open(CSS_FILE, encoding="utf-8") as f:
        css = f.read().strip()
    if CSS_MARK in html:
        return html, False
    idx = html.rfind("</style>")
    if idx < 0:
        raise ValueError("未找到 </style>，无法注入 CSS")
    return html[:idx] + css + "\n" + html[idx:], True


def replace_slide_body(html, slide_no, body):
    """替换指定 SLIDE 的 two-col 正文区为 body（viz-grid 片段）。"""
    m = re.search(r"<!-- =+ SLIDE %d:.*?=+ -->" % slide_no, html)
    m2 = re.search(r"<!-- =+ SLIDE %d:.*?=+ -->" % (slide_no + 1), html)
    if not m or not m2:
        raise ValueError("SLIDE %d：未找到页边界注释" % slide_no)
    seg = html[m.end():m2.start()]
    s = seg.find('<div class="two-col flex-fill"')
    if s < 0:
        raise ValueError("SLIDE %d：未找到 two-col flex-fill 正文区" % slide_no)
    foot = seg.find('<div style="background: #EEF4FB;', s)
    if foot < 0:
        raise ValueError("SLIDE %d：未找到页脚条，无法确定替换终点" % slide_no)
    e = seg.rfind("</div>", s, foot) + len("</div>")
    newseg = seg[:s] + body.strip() + seg[e:]
    return html[:m.end()] + newseg + html[m2.start():]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", required=True, help="述职 HTML 绝对路径")
    ap.add_argument("--css-only", action="store_true", help="只注入 CSS")
    ap.add_argument("--slide", type=int, action="append", default=[], help="要替换的 SLIDE 页码（可多次）")
    ap.add_argument("--body-file", action="append", default=[], help="对应页的 viz-grid 片段文件（与 --slide 顺序一一对应）")
    ap.add_argument("--dry-run", action="store_true", help="只检查边界，不写回")
    args = ap.parse_args()

    if args.css_only and not args.slide:
        html = open(args.html, encoding="utf-8").read()
        out, changed = inject_css(html)
        print("CSS:", "已注入" if changed else "已存在，跳过")
        if changed and not args.dry_run:
            bak = ensure_backup(args.html)
            open(args.html, "w", encoding="utf-8").write(out)
            print("备份:", bak or "已存在")
        return

    if len(args.slide) != len(args.body_file):
        ap.error("--slide 与 --body-file 数量必须一致")

    html = open(args.html, encoding="utf-8").read()
    html, css_changed = inject_css(html)
    print("CSS:", "已注入" if css_changed else "已存在，跳过")

    for n, bf in zip(args.slide, args.body_file):
        body = open(bf, encoding="utf-8").read()
        try:
            html = replace_slide_body(html, n, body)
            print("SLIDE %d: 已替换（%d 字符）" % (n, len(body.strip())))
        except ValueError as ex:
            print("SLIDE %d: %s" % (n, ex), file=sys.stderr)

    if args.dry_run:
        print("dry-run：未写回")
        return
    bak = ensure_backup(args.html)
    open(args.html, "w", encoding="utf-8").write(html)
    print("写回完成；备份:", bak or "已存在")


if __name__ == "__main__":
    main()
