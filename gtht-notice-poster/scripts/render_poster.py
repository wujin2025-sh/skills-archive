#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Render securities notice poster HTML to high-resolution PNG using Playwright.

Usage:
  python3 render_poster.py <html> [output_png] [--width N] [--scale N]
                           [--selector CSS] [--strict] [--no-lint]

Notes:
  - Auto-detects the poster root: .poster-container (V2 dark) or .poster (V3 light / onescreen).
  - Screenshots the poster element directly when found (no stray body margins).
  - Built-in pre-render compliance lint checks for leaked internal IDs (R26.../PG...),
    staff IDs, unreplaced 【...】 placeholders, editor dirty attributes, and layout overflow.
  - On this machine use the bundled venv Python:
      /Users/wujin/.workbuddy/binaries/python/envs/default/bin/python render_poster.py <html>
"""

import argparse
import asyncio
import datetime
import json
import math
import os
import re
import sys

SELECTORS = (".poster-container", ".poster", ".poster-wrapper", "body > div")

CN_WEEKDAYS = ("一", "二", "三", "四", "五", "六", "日")

LINT_TEXT_RULES = [
    ("INTERNAL_REQ_ID", "疑似泄露内部需求/史诗编号",
     re.compile(r"\b(?:R\d{10}|PG\d{6}-\d{4}|E\d{10})\b")),
    ("STAFF_ID", "疑似泄露人员姓名与工号",
     re.compile(r"[\u4e00-\u9fa5]{2,4}-\d{5,6}")),
    ("LOW_LATENCY_DOMAIN", "低延时系统名未归并（含域信息）",
     re.compile(r"低延时交易系统[（(][^）)]+[）)]")),
    ("INTERNAL_DOMAIN_TAG", "疑似泄露内部部署域代号（95/96/98域或创新/信创域）",
     re.compile(r"(?:\b(?:95|96|98)\s*域|两融创新域|大集中创新域|信创域)")),
    ("INTERNAL_DB_FIELD", "疑似泄露内部数据库表名/参数字段名",
     re.compile(r"\b(?:t_credit_[a-z0-9_]+|node_[a-z0-9_]+|creditmargin(?:\.[a-z0-9_]+)?|marginrate[a-z0-9_]*|ext_amt\d+|paramcfg|custtargetmodel)\b", re.I)),
    ("INTERNAL_FILE_OR_API", "疑似泄露内部文件号或功能号",
     re.compile(r"(?<![A-Za-z0-9])(?:S0[1-9]|P30|Q31|124\d{3}|144\d{3}|400000\d{6})(?![A-Za-z0-9])")),
    ("PLACEHOLDER", "疑似残留未替换的模板占位符",
     re.compile(r"【[^】]{1,24}】")),
]

LINT_HTML_RULES = [
    ("DIRTY_ATTR", "源码残留网页编辑器脏属性",
     re.compile(r"\b(?:data-page-node-id|data-dm-[a-z-]+|data-pnid-[a-z-]+|__dm_[a-z0-9_-]+)\b")),
]


def strip_html_to_text(raw_html):
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", raw_html, flags=re.S | re.I)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return text


def check_weekday_consistency(visible_text):
    """校验正文中的 (YYYY年)?M月D日 星期X 是否与真实日历一致"""
    issues = []
    cur_year = datetime.date.today().year
    # 先尝试从全文提取出现最多的 4 位年份作为参考年
    years_in_text = [int(y) for y in re.findall(r"(202\d)年", visible_text)]
    ref_years = sorted(set(years_in_text)) if years_in_text else [cur_year - 1, cur_year, cur_year + 1]

    pat = re.compile(r"(?:(202\d)年)?(\d{1,2})月(\d{1,2})日\s*星期([一二三四五六日天])")
    for m in pat.finditer(visible_text):
        y_str, mo_str, d_str, wd_cn = m.groups()
        mo, d = int(mo_str), int(d_str)
        wd_norm = "日" if wd_cn == "天" else wd_cn
        cand_years = [int(y_str)] if y_str else ref_years
        matched = False
        actual_wds = []
        for y in cand_years:
            try:
                actual = CN_WEEKDAYS[datetime.date(y, mo, d).weekday()]
                actual_wds.append(f"{y}年=星期{actual}")
                if actual == wd_norm:
                    matched = True
                    break
            except ValueError:
                continue
        if not matched:
            issues.append((
                "WEEKDAY_MISMATCH",
                f"日期与星期不匹配：「{m.group(0)}」（日历校验：{', '.join(actual_wds) or '无效日期'}）"
            ))
    return issues


def run_static_lint(raw_html, exclude_terms=None):
    issues = []
    visible_text = strip_html_to_text(raw_html)
    for code, desc, pattern in LINT_TEXT_RULES:
        hits = sorted(set(pattern.findall(visible_text)))
        if hits:
            sample = "、".join(hits[:5]) + ("…" if len(hits) > 5 else "")
            issues.append((code, f"{desc}（{len(hits)} 处：{sample}）"))
    for code, desc, pattern in LINT_HTML_RULES:
        hits = sorted(set(pattern.findall(raw_html)))
        if hits:
            sample = "、".join(hits[:5]) + ("…" if len(hits) > 5 else "")
            issues.append((code, f"{desc}（{len(hits)} 类：{sample}）"))
    issues.extend(check_weekday_consistency(visible_text))
    if exclude_terms:
        revived = [t for t in exclude_terms if t and t in visible_text]
        if revived:
            issues.append((
                "EXCLUDED_POINT_REVIVED",
                f"已删除观点疑似复活（{len(revived)} 处：{'、'.join(revived[:5])}）"
            ))
    return issues


async def capture_poster(html_path, output_png_path=None, width_override=None,
                         scale=2, selector=None, strict=False, no_lint=False,
                         exclude_terms=None):
    if not os.path.exists(html_path):
        print(f"[ERROR] HTML 文件不存在：{html_path}", file=sys.stderr)
        sys.exit(1)

    with open(html_path, "r", encoding="utf-8") as f:
        raw_html = f.read()

    if not no_lint:
        issues = run_static_lint(raw_html, exclude_terms=exclude_terms)
        for code, msg in issues:
            level = "ERROR" if strict else "WARN"
            print(f"[LINT:{level}] [{code}] {msg}", file=sys.stderr)
        if issues and strict:
            print("[ABORT] --strict 模式下检测到合规/规范问题，已终止导出。", file=sys.stderr)
            sys.exit(3)

    if not output_png_path:
        base, _ = os.path.splitext(html_path)
        output_png_path = base + ".png"

    out_dir = os.path.dirname(os.path.abspath(output_png_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    abs_html_path = os.path.abspath(html_path)
    file_url = "file://" + abs_html_path

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("[ERROR] Playwright is not installed in this Python environment.", file=sys.stderr)
        print("        Use: /Users/wujin/.workbuddy/binaries/python/envs/default/bin/python "
              + os.path.basename(__file__) + " <html>", file=sys.stderr)
        sys.exit(1)

    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch(headless=True)
        except Exception:
            browser = await p.chromium.launch(headless=True, channel="chrome")
        context = await browser.new_context(
            device_scale_factor=scale,
            viewport={"width": width_override or 820, "height": 1200},
        )
        page = await context.new_page()
        await page.goto(file_url, wait_until="load")
        await page.evaluate("() => document.fonts.ready")
        await page.add_style_tag(
            content="*,*::before,*::after{animation:none!important;transition:none!important}"
        )

        candidates = ([selector] if selector else []) + list(SELECTORS)
        poster = None
        used_selector = None
        for css in candidates:
            try:
                handle = await page.query_selector(css)
            except Exception:
                continue
            if handle:
                poster, used_selector = handle, css
                break

        if width_override:
            width = width_override
        elif poster:
            box = await poster.bounding_box()
            width = max(1, math.ceil(box["width"])) if box else 820
        else:
            width = await page.evaluate(
                "() => Math.min(document.documentElement.scrollWidth, 820)"
            )

        await page.set_viewport_size({"width": width, "height": 1200})
        await page.evaluate("() => document.fonts.ready")

        height = 1200
        if poster:
            box = await poster.bounding_box()
            height = max(1, math.ceil(box["height"])) if box else 1200
            await page.set_viewport_size({"width": width, "height": height})
            box = await poster.bounding_box()
            if box:
                height = max(1, math.ceil(box["height"]))
                if height != await page.evaluate("() => window.innerHeight"):
                    await page.set_viewport_size({"width": width, "height": height})

        if not no_lint:
            overflow = await page.evaluate(
                "(w) => ({sw: document.documentElement.scrollWidth, cw: w})", width
            )
            if overflow["sw"] > overflow["cw"] + 2:
                print(
                    f"[LINT:WARN] [OVERFLOW] 海报存在横向溢出："
                    f"scrollWidth={overflow['sw']} > viewportWidth={overflow['cw']}",
                    file=sys.stderr,
                )

        if poster and not width_override:
            await poster.screenshot(path=output_png_path)
        else:
            await page.screenshot(path=output_png_path, full_page=True)

        final_size = await page.evaluate(
            "() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]"
        )
        viewport_height = await page.evaluate("() => window.innerHeight")
        await browser.close()

        pixel_height = height * scale
        aspect_ratio = round(height / max(width, 1), 2)

        # 若 PNG 体积偏大（>1.8MB），尝试使用 Pillow 无损压缩优化微信传输清晰度
        size_bytes = os.path.getsize(output_png_path)
        if size_bytes > 1_800_000:
            try:
                from PIL import Image
                with Image.open(output_png_path) as im:
                    im.save(output_png_path, format="PNG", optimize=True, compress_level=9)
                new_size = os.path.getsize(output_png_path)
                if new_size < size_bytes:
                    print(f"[INFO] PNG lossless optimized: {size_bytes/1024/1024:.2f}MB -> {new_size/1024/1024:.2f}MB")
                    size_bytes = new_size
            except Exception:
                pass

        size_mb = size_bytes / (1024 * 1024)
        is_onescreen = "onescreen" in os.path.basename(output_png_path).lower()

        if not no_lint:
            if height > 6000:
                print(
                    f"[LINT:WARN] [TALL_POSTER] 海报逻辑高度 {height}px（物理 {pixel_height}px），"
                    f"超过 6000px 在微信/企微转发时易被压缩变糊，建议精简文案或改用一屏竖版（onescreen）。",
                    file=sys.stderr,
                )
            if is_onescreen and (aspect_ratio > 2.3 or size_mb > 1.8):
                print(
                    f"[LINT:WARN] [WECHAT_COMPRESS_RISK] 一屏竖版高宽比 {aspect_ratio} 或体积 {size_mb:.2f}MB 偏高，"
                    f"建议控制在高宽比 ≤2.2、体积 ≤1.5MB 以保证微信群非原图预览清晰。",
                    file=sys.stderr,
                )
            elif not is_onescreen and (aspect_ratio > 3.5 or size_mb > 2.5):
                print(
                    f"[LINT:WARN] [WECHAT_COMPRESS_RISK] 长图高宽比 {aspect_ratio} / 体积 {size_mb:.2f}MB，"
                    f"微信群转发时建议勾选「原图」或同步生成一屏竖版（--dual）。",
                    file=sys.stderr,
                )

        print(f"[SUCCESS] Poster image saved to: {output_png_path}")
        print(f"[INFO] root={used_selector or 'body'} viewport={width}x{viewport_height} "
              f"document={final_size[0]}x{final_size[1]} scale={scale}x "
              f"ratio={aspect_ratio} size={size_mb:.2f}MB "
              f"mode={'element' if (poster and not width_override) else 'full_page'}")
        return output_png_path


def main():
    parser = argparse.ArgumentParser(description="Render a notice-poster HTML to PNG")
    parser.add_argument("html", help="path to poster HTML")
    parser.add_argument("output", nargs="?", help="output PNG path (default: same base name)")
    parser.add_argument("--width", type=int, help="override poster width in CSS pixels")
    parser.add_argument("--scale", type=int, default=2, help="device scale factor (default: 2)")
    parser.add_argument("--selector", help="custom CSS selector for the poster root")
    parser.add_argument("--strict", action="store_true", help="abort export if static lint finds issues")
    parser.add_argument("--no-lint", action="store_true", help="skip compliance and layout lint checks")
    parser.add_argument("--exclude-terms", help="comma-separated deleted points that must not reappear")
    args = parser.parse_args()

    exclude_terms = [t.strip() for t in args.exclude_terms.split(",") if t.strip()] if args.exclude_terms else None
    asyncio.run(capture_poster(
        args.html, args.output, args.width, args.scale,
        args.selector, args.strict, args.no_lint, exclude_terms
    ))


if __name__ == "__main__":
    main()
