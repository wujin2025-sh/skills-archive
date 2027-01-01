#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结构化 JSON → 1:1 证券宣介长图 HTML（可选一步导出 PNG）。

特点：
  - 直接从 templates/theme-v3-light.html / templates/theme-v2-dark.html 读取 <style>，
    保证 CSS 与模板单一数据源，零漂移。
  - 自动统计涉及改造系统套数、自动归并“低延时交易系统(xxx)”域变体。
  - 按语义名自动映射 SVG 图标（V3）或 emoji Chip（V2）。
  - 支持 --render 一步调用 render_poster.py 导出 2x Retina PNG 并执行合规 Lint。

用法：
  /Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \\
    /Users/wujin/.workbuddy/skills/gtht-notice-poster/scripts/build_poster.py \\
    spec.json [-o output.html] [--render] [--png output.png] [--strict]
"""

import argparse
import html
import json
import os
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
TEMPLATES_DIR = os.path.join(SKILL_DIR, "templates")

SVG_ICONS = {
    "chart": "M3 13h2v8H3zm4-8h2v16H7zm4-2h2v18h-2zm4 4h2v14h-2zm4-2h2v16h-2z",
    "warning": "M12 2L2 22h20L12 2zm0 3.5L18.5 20H5.5L12 5.5zM11 10v6h2v-6h-2zm0 8v2h2v-2h-2z",
    "shield": "M12 1L3 5v6c0 5.55 3.84 10.74 9 12 5.16-1.26 9-6.45 9-12V5l-9-4zm0 10.99h7c-.53 4.12-3.28 7.79-7 8.94V12H5V6.3l7-3.11v8.8z",
    "doc": "M14 2H6c-1.1 0-1.99.9-1.99 2L4 20c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8l-6-6zm2 16H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z",
    "plus": "M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-7 14h-2v-4H6v-2h4V7h2v4h4v2h-4v4z",
    "building": "M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-7 14H5V8h7v9zm7 0h-5v-5h5v5zm0-7H5V5h14v5z",
    "info": "M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-6h2v6zm0-8h-2V7h2v2z",
}

EMOJI_ICONS = {
    "chart": "📊",
    "warning": "❕",
    "shield": "🛡",
    "doc": "📄",
    "plus": "➕",
    "building": "🏢",
    "info": "ℹ️",
}

CN_NUMS = ["一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
           "十一", "十二", "十三", "十四", "十五"]

LOW_LATENCY_DOMAIN_RE = re.compile(r"低延时交易系统[（(][^）)]+[）)]")


def esc(text):
    return html.escape(str(text or ""), quote=True)


def render_inline(text):
    """支持轻量安全内联标记：**深蓝强调**、__黑粗短语__、!!红色强调!!，其余转义。"""
    s = esc(text)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"__(.+?)__", r"<b>\1</b>", s)
    s = re.sub(r"!!(.+?)!!", r'<span class="red">\1</span>', s)
    s = s.replace("\n", "<br>")
    return s


def normalize_system_name(name):
    return LOW_LATENCY_DOMAIN_RE.sub("低延时交易系统", str(name or "").strip())


def extract_template_style(theme):
    template_map = {
        "v3": "theme-v3-light.html",
        "v2": "theme-v2-dark.html",
        "onescreen": "theme-v3-onescreen.html",
    }
    fname = template_map[theme]
    path = os.path.join(TEMPLATES_DIR, fname)
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    m = re.search(r"<style>(.*?)</style>", content, re.S)
    if not m:
        raise ValueError(f"模板缺少 <style> 块：{path}")
    return m.group(1)


def render_dict_note(entries):
    if not entries:
        return ""
    rows = []
    for e in entries:
        if isinstance(e, dict):
            rows.append(f"<div><b>{esc(e.get('label', ''))}：</b>{render_inline(e.get('value', ''))}</div>")
        else:
            rows.append(f"<div>{render_inline(e)}</div>")
    return '<div class="dict-note">' + "".join(rows) + "</div>"


def render_vs_table(vs):
    if not vs:
        return ""
    old_h = esc(vs.get("oldHeader", "原规则"))
    new_h = esc(vs.get("newHeader", "新规则"))
    trs = [f'<tr><th class="col-old">{old_h}</th><th class="col-new">{new_h}</th></tr>']
    for row in vs.get("rows", []):
        if len(row) >= 2:
            trs.append(
                f'<tr><td class="col-old">{render_inline(row[0])}</td>'
                f'<td class="col-new">{render_inline(row[1])}</td></tr>'
            )
    return '<table class="vs-table">' + "".join(trs) + "</table>"


def render_notice_box(notice):
    if not notice:
        return ""
    if isinstance(notice, dict):
        label = esc(notice.get("label", "注意"))
        text = render_inline(notice.get("text", ""))
    else:
        label = "注意"
        text = render_inline(notice)
    return f'<div class="notice-box"><span class="notice-label">{label}：</span>{text}</div>'


def format_item_body(item):
    if isinstance(item, str):
        return render_inline(item)
    parts = []
    if item.get("lead"):
        lead = esc(item["lead"])
        sep = "" if lead.endswith(("：", ":")) else "："
        parts.append(f"<b>{lead}{sep}</b>")
    if item.get("text"):
        parts.append(render_inline(item["text"]))
    if item.get("red"):
        parts.append(f' <span class="red">{esc(item["red"])}</span>')
    return "".join(parts)


def render_systems_block(systems_cfg, theme):
    if not systems_cfg:
        return ""
    raw_list = systems_cfg.get("list") or []
    deduped = []
    seen = set()
    for s in raw_list:
        norm = normalize_system_name(s)
        if norm and norm not in seen:
            seen.add(norm)
            deduped.append(norm)
    count = systems_cfg.get("count") or len(deduped)
    prefix = esc(systems_cfg.get("prefix") or "本次改造共覆盖")
    sys_html = "、".join(f"<strong>{esc(s)}</strong>" for s in deduped)
    default_suffix = "等。" if count > len(deduped) else "。"
    suffix = esc(systems_cfg.get("suffix") if systems_cfg.get("suffix") is not None else default_suffix)
    footnote = esc(systems_cfg.get("footnote") or "* 以上为主要涉及改造系统，其余相关系统按分工推进实施。")

    if count and deduped:
        para = f"{prefix} <strong>{count} 套系统</strong>，主要包括：{sys_html}{suffix}"
    elif deduped:
        para = f"主要涉及改造系统：{sys_html}{suffix}"
    else:
        para = render_inline(systems_cfg.get("text", ""))

    if theme == "v3":
        return (
            '    <div class="card">\n'
            '      <div class="card-header centered">涉及改造系统</div>\n'
            '      <div class="card-body">\n'
            f'        <p class="para">{para}</p>\n'
            f'        <p class="footnote">{footnote}</p>\n'
            '      </div>\n'
            '    </div>\n'
        )
    return (
        '      <div class="section-banner">涉及改造系统</div>\n'
        '      <div class="card">\n'
        f'        <div class="paragraph-text">{para}</div>\n'
        f'        <div class="footnote">{footnote}</div>\n'
        '      </div>\n'
    )


def render_module_v3(mod, idx):
    title = esc(mod.get("title", ""))
    if title and not re.match(r"^[（(][一二三四五六七八九十]+[）)]", title) and mod.get("autoNumber", True):
        cn = CN_NUMS[idx] if idx < len(CN_NUMS) else str(idx + 1)
        title = f"（{cn}）{title}"
    icon_key = str(mod.get("icon", "doc")).lower()
    svg_path = SVG_ICONS.get(icon_key, SVG_ICONS["doc"])

    body_parts = []
    if mod.get("intro"):
        body_parts.append(f'<p class="para" style="margin-bottom:12px;">{render_inline(mod["intro"])}</p>')

    if mod.get("items"):
        lis = []
        for it in mod["items"]:
            inner = format_item_body(it)
            if isinstance(it, dict):
                if it.get("nested"):
                    sub = "".join(f"<li>{render_inline(x)}</li>" for x in it["nested"])
                    inner += f'<ul class="nested-list">{sub}</ul>'
                if it.get("dict"):
                    inner += render_dict_note(it["dict"])
            lis.append(f"<li>{inner}</li>")
        body_parts.append("<ol>" + "".join(lis) + "</ol>")

    for sb in mod.get("subBlocks", []):
        sb_lis = []
        for it in sb.get("items", []):
            inner = format_item_body(it)
            if isinstance(it, dict):
                if it.get("nested"):
                    sub = "".join(f"<li>{render_inline(x)}</li>" for x in it["nested"])
                    inner += f'<ul class="nested-list">{sub}</ul>'
                if it.get("dict"):
                    inner += render_dict_note(it["dict"])
            sb_lis.append(f"<li>{inner}</li>")
        body_parts.append(
            '<div class="sub-block">'
            f'<div class="sub-title-bar">{esc(sb.get("title", ""))}</div>'
            f'<ol class="sub-list">{"".join(sb_lis)}</ol>'
            "</div>"
        )

    if mod.get("dict"):
        body_parts.append(render_dict_note(mod["dict"]))
    if mod.get("vsTable"):
        body_parts.append(render_vs_table(mod["vsTable"]))
    if mod.get("notice"):
        body_parts.append(render_notice_box(mod["notice"]))

    return (
        '    <div class="card">\n'
        '      <div class="card-header">\n'
        f'        <div class="icon-box"><svg viewBox="0 0 24 24"><path d="{svg_path}"/></svg></div>\n'
        f'        {title}\n'
        '      </div>\n'
        f'      <div class="card-body">{"".join(body_parts)}</div>\n'
        '    </div>\n'
    )


def render_module_v2(mod, idx):
    title = esc(mod.get("title", ""))
    if title and not re.match(r"^[（(][一二三四五六七八九十]+[）)]", title) and mod.get("autoNumber", True):
        cn = CN_NUMS[idx] if idx < len(CN_NUMS) else str(idx + 1)
        title = f"（{cn}）{title}"
    icon_key = str(mod.get("icon", "doc")).lower()
    emoji = EMOJI_ICONS.get(icon_key, mod.get("icon") if len(str(mod.get("icon", ""))) <= 2 else "📄")

    body_parts = []
    if mod.get("intro"):
        body_parts.append(f'<div class="paragraph-text" style="margin-bottom:12px;">{render_inline(mod["intro"])}</div>')

    for i, it in enumerate(mod.get("items", []), 1):
        inner = format_item_body(it)
        body_parts.append(f'<div class="list-item"><span class="num">{i}.</span><span class="body">{inner}</span></div>')
        if isinstance(it, dict):
            for j, sub in enumerate(it.get("nested", []), 1):
                body_parts.append(
                    f'<div class="sub-item"><span class="num">({j})</span>'
                    f'<span class="body">{format_item_body(sub)}</span></div>'
                )
            if it.get("dict"):
                body_parts.append(render_dict_note(it["dict"]))

    for sb in mod.get("subBlocks", []):
        body_parts.append(
            f'<div class="paragraph-text" style="font-weight:800;color:#1450A0;margin:12px 0 6px;">'
            f'{esc(sb.get("title", ""))}</div>'
        )
        for j, it in enumerate(sb.get("items", []), 1):
            body_parts.append(
                f'<div class="sub-item"><span class="num">({j})</span>'
                f'<span class="body">{format_item_body(it)}</span></div>'
            )
            if isinstance(it, dict) and it.get("dict"):
                body_parts.append(render_dict_note(it["dict"]))

    if mod.get("dict"):
        body_parts.append(render_dict_note(mod["dict"]))
    if mod.get("vsTable"):
        body_parts.append(render_vs_table(mod["vsTable"]))
    if mod.get("notice"):
        body_parts.append(render_notice_box(mod["notice"]))

    return (
        '      <div class="subsection-card">\n'
        f'        <div class="subsection-header"><span class="icon-chip">{emoji}</span>{title}</div>\n'
        f'        <div class="subsection-body">{"".join(body_parts)}</div>\n'
        '      </div>\n'
    )


def render_module_onescreen(mod, idx, span_full=False):
    title = esc(mod.get("title", ""))
    if title and not re.match(r"^[（(][一二三四五六七八九十]+[）)]", title) and mod.get("autoNumber", True):
        cn = CN_NUMS[idx] if idx < len(CN_NUMS) else str(idx + 1)
        title = f"（{cn}）{title}"
    icon_key = str(mod.get("icon", "doc")).lower()
    svg_path = SVG_ICONS.get(icon_key, SVG_ICONS["doc"])

    body_parts = []
    if mod.get("intro"):
        body_parts.append(f'<div style="margin-bottom:6px;">{render_inline(mod["intro"])}</div>')

    if mod.get("items"):
        lis = []
        for it in mod["items"]:
            inner = format_item_body(it)
            if isinstance(it, dict) and it.get("dict"):
                inner += render_dict_note(it["dict"])
            lis.append(f"<li>{inner}</li>")
        body_parts.append("<ol>" + "".join(lis) + "</ol>")

    for sb in mod.get("subBlocks", []):
        sb_lis = "".join(f"<li>{format_item_body(it)}</li>" for it in sb.get("items", []))
        body_parts.append(
            '<div class="mini-sub">'
            f'<div class="mini-sub-title">{esc(sb.get("title", ""))}</div>'
            f'<ul>{sb_lis}</ul>'
            "</div>"
        )

    if mod.get("dict"):
        body_parts.append(render_dict_note(mod["dict"]))
    if mod.get("vsTable"):
        body_parts.append(render_vs_table(mod["vsTable"]))
    if mod.get("notice"):
        body_parts.append(render_notice_box(mod["notice"]))

    cls = "card span-2" if span_full else "card"
    return (
        f'      <div class="{cls}">\n'
        '        <div class="card-header">\n'
        f'          <div class="icon-box"><svg viewBox="0 0 24 24"><path d="{svg_path}"/></svg></div>\n'
        f'          {title}\n'
        '        </div>\n'
        f'        <div class="card-body">{"".join(body_parts)}</div>\n'
        '      </div>\n'
    )


def build_html(spec, theme_override=None):
    raw_theme = str(theme_override or spec.get("theme", "v3")).lower().strip()
    if raw_theme in ("onescreen", "one-screen", "v3-onescreen", "compact"):
        theme = "onescreen"
    elif raw_theme in ("v3", "v2"):
        theme = raw_theme
    else:
        raise ValueError(f"不支持的 theme：{raw_theme}（仅支持 v3 / v2 / onescreen）")

    style_css = extract_template_style(theme)
    dept = esc(spec.get("dept") or "技术研发部 · 交易结算业务创新组")
    title = render_inline(spec.get("title") or "证券业务技术调整要点")
    plain_title = esc(re.sub(r"\s+", " ", str(spec.get("title") or "宣介长图海报")).replace("\n", ""))
    sub_title = esc(spec.get("subTitle") or (
        "规则核心变化 · 涉及改造系统 · 核心改造要点" if theme in ("v3", "onescreen")
        else "市场交互变动 · 市场重点关注 · 技术实施建议"
    ))
    badge = spec.get("badge")
    if badge is None:
        badge = "一图速览" if theme == "onescreen" else ("新规要点" if theme == "v3" else "")

    ann = spec.get("announcement") or {}
    footer_lines = spec.get("footer") or (
        ["以上内容供内部参考，具体业务规则以交易所及公司正式制度文件为准。"]
        if theme in ("v2", "onescreen")
        else ["以上内容供内部参考，具体业务规则以交易所及公司正式制度文件为准。",
              "涉及多系统联动改造，请各相关系统按分工推进实施。"]
    )
    if isinstance(footer_lines, str):
        footer_lines = [footer_lines]
    if theme == "onescreen" and len(footer_lines) > 1:
        footer_lines = [footer_lines[0]]
    footer_html = "<br>\n    ".join(esc(line) for line in footer_lines)

    if theme == "onescreen":
        # 归并去重系统列表与套数
        sys_cfg = spec.get("systems") or {}
        deduped_sys, seen_sys = [], set()
        for s in sys_cfg.get("list") or []:
            norm = normalize_system_name(s)
            if norm and norm not in seen_sys:
                seen_sys.add(norm)
                deduped_sys.append(norm)
        sys_count = sys_cfg.get("count") or len(deduped_sys)

        ann_tag = esc(ann.get("label") or "重磅提醒")
        ann_date = esc(ann.get("date") or ann.get("title") or "")
        ann_note = render_inline(ann.get("note") or ann.get("action") or "")
        stat_html = (
            f'    <div class="announce-stat"><div class="num">{sys_count} 套</div>'
            '<div class="lbl">涉及系统</div></div>\n'
        ) if sys_count else ""

        top_cards = []
        if spec.get("coreChanges"):
            lis = "".join(f"<li>{format_item_body(x)}</li>" for x in spec["coreChanges"])
            top_cards.append(
                '      <div class="card">\n'
                '        <div class="card-header dark">规则核心变化</div>\n'
                f'        <div class="card-body"><ol>{lis}</ol></div>\n'
                '      </div>\n'
            )
        if deduped_sys:
            pills = "".join(f'<span class="sys-pill">{esc(s)}</span>' for s in deduped_sys)
            foot = esc(sys_cfg.get("footnote") or "* 以上为主要涉及系统，其余按分工推进。")
            top_cards.append(
                '      <div class="card">\n'
                '        <div class="card-header dark">涉及改造系统</div>\n'
                f'        <div class="card-body"><div class="sys-pills">{pills}</div>'
                f'<p class="sys-foot">{foot}</p></div>\n'
                '      </div>\n'
            )
        top_grid_cls = "top-grid" if len(top_cards) == 2 else "grid-2"
        if len(top_cards) == 1:
            top_cards[0] = top_cards[0].replace('class="card"', 'class="card span-2"', 1)
        top_grid_html = f'    <div class="{top_grid_cls}">\n{"".join(top_cards)}    </div>\n' if top_cards else ""

        all_mods = []
        for sec in spec.get("sections", []):
            all_mods.extend(sec.get("modules", []))

        # 计算哪些卡片跨两列（显式 fullWidth、或含 vsTable、或奇数末尾卡片）
        rendered_mods = []
        col_cursor = 0
        for idx, mod in enumerate(all_mods):
            is_last = (idx == len(all_mods) - 1)
            force_full = bool(mod.get("fullWidth")) or bool(mod.get("vsTable"))
            if force_full:
                span_full = True
                col_cursor = 0
            elif is_last and col_cursor == 0:
                span_full = True
            else:
                span_full = False
                col_cursor = (col_cursor + 1) % 2
            rendered_mods.append(render_module_onescreen(mod, idx, span_full=span_full))

        mods_html = f'    <div class="grid-2">\n{"".join(rendered_mods)}    </div>\n' if rendered_mods else ""
        global_notice = render_notice_box(spec.get("notice")) if spec.get("notice") else ""
        badge_html = f'    <div class="badge">{esc(badge)}</div>\n' if badge else ""
        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{plain_title}</title>
<style>{style_css}</style>
</head>
<body>
<div class="poster">
  <div class="top-banner">
    <div class="logo">
      <svg viewBox="0 0 120 60" width="62" height="31">
        <path d="M60 5 L40 5 L12 20 L12 40 L40 55 L60 55 L60 54 L36 42 L36 18 L60 6 Z" fill="#004e8c"/>
        <path d="M60 5 L80 5 L108 20 L108 40 L80 55 L60 55 L60 54 L84 42 L84 18 L60 6 Z" fill="#1e9de9"/>
        <path d="M60 6 L36 18 L36 42 L60 54 Z" fill="#ffffff"/>
        <path d="M60 6 L84 18 L84 42 L60 54 Z" fill="#9be5f5"/>
      </svg>
    </div>
    <div class="brand">
      <span class="cn">国泰海通证券</span>
      <span class="en">GUOTAI HAITONG SECURITIES</span>
    </div>
    <div class="divider"></div>
    <div class="dept">{dept}</div>
  </div>

  <div class="hero">
{badge_html}    <h1>{title}</h1>
    <div class="sub-title">{sub_title}</div>
  </div>

  <div class="announce-strip">
    <div class="announce-left">
      <div class="announce-tag">{ann_tag}</div>
      <div class="announce-main">
        <div class="announce-date">{ann_date}</div>
        {f'<div class="announce-note">{ann_note}</div>' if ann_note else ''}
      </div>
    </div>
{stat_html}  </div>

  <div class="container">
{top_grid_html}{mods_html}{global_notice}  </div>

  <div class="footer">
    {footer_html}
  </div>
</div>
</body>
</html>
"""

    body_chunks = []
    if theme == "v3":
        if ann:
            ann_parts = []
            if ann.get("label"):
                ann_parts.append(f'<div class="announce-label">{esc(ann["label"])}</div>')
            if ann.get("title"):
                ann_parts.append(f'<div class="announce-title">{render_inline(ann["title"])}</div>')
            if ann.get("date"):
                ann_parts.append(f'<div class="announce-date">{esc(ann["date"])}</div>')
            if ann.get("note"):
                ann_parts.append(f'<div class="announce-note">{render_inline(ann["note"])}</div>')
            body_chunks.append('    <div class="announcement">\n      ' + "\n      ".join(ann_parts) + "\n    </div>\n")

        if spec.get("coreChanges"):
            cc = spec["coreChanges"]
            if isinstance(cc, dict):
                parts = []
                if cc.get("intro"):
                    parts.append(f'<p class="para" style="margin-bottom:6px;">{render_inline(cc["intro"])}</p>')
                if cc.get("vsTable"):
                    parts.append(render_vs_table(cc["vsTable"]))
                if cc.get("items"):
                    lis = "".join(f"<li>{format_item_body(x)}</li>" for x in cc["items"])
                    parts.append(f"<ol>{lis}</ol>")
                if cc.get("notice"):
                    parts.append(render_notice_box(cc["notice"]))
                cc_body = "".join(parts)
            else:
                lis = "".join(f"<li>{format_item_body(x)}</li>" for x in cc)
                cc_body = f"<ol>{lis}</ol>"
            body_chunks.append(
                '    <div class="card">\n'
                '      <div class="card-header centered">规则核心变化</div>\n'
                f'      <div class="card-body">{cc_body}</div>\n'
                '    </div>\n'
            )

        ro = spec.get("regulatoryOverview")
        if ro:
            ro_parts = []
            if ro.get("intro"):
                ro_parts.append(f'<p class="para" style="margin-bottom:12px;">{render_inline(ro["intro"])}</p>')
            if ro.get("items"):
                ro_lis = "".join(f"<li>{format_item_body(x)}</li>" for x in ro["items"])
                ro_parts.append(f"<ol>{ro_lis}</ol>")
            if ro.get("notice"):
                ro_parts.append(render_notice_box(ro["notice"]))
            body_chunks.append(
                '    <div class="card">\n'
                f'      <div class="card-header centered">{esc(ro.get("title", "监管要求概览"))}</div>\n'
                f'      <div class="card-body">{"".join(ro_parts)}</div>\n'
                '    </div>\n'
            )

        body_chunks.append(render_systems_block(spec.get("systems"), "v3"))

        mod_idx = 0
        for sec in spec.get("sections", []):
            if sec.get("banner"):
                body_chunks.append(f'    <div class="section-label">{esc(sec["banner"])}</div>\n')
            for mod in sec.get("modules", []):
                body_chunks.append(render_module_v3(mod, mod_idx))
                mod_idx += 1

        badge_html = f'    <div class="badge">{esc(badge)}</div>\n' if badge else ""
        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{plain_title}</title>
<style>{style_css}</style>
</head>
<body>
<div class="poster">
  <div class="top-banner">
    <div class="logo">
      <svg viewBox="0 0 120 60" width="76" height="38">
        <path d="M60 5 L40 5 L12 20 L12 40 L40 55 L60 55 L60 54 L36 42 L36 18 L60 6 Z" fill="#004e8c"/>
        <path d="M60 5 L80 5 L108 20 L108 40 L80 55 L60 55 L60 54 L84 42 L84 18 L60 6 Z" fill="#1e9de9"/>
        <path d="M60 6 L36 18 L36 42 L60 54 Z" fill="#ffffff"/>
        <path d="M60 6 L84 18 L84 42 L60 54 Z" fill="#9be5f5"/>
      </svg>
    </div>
    <div class="brand">
      <span class="cn">国泰海通证券</span>
      <span class="en">GUOTAI HAITONG SECURITIES</span>
    </div>
    <div class="divider"></div>
    <div class="dept">{dept}</div>
  </div>

  <div class="header">
{badge_html}    <h1>{title}</h1>
    <div class="sub-title">{sub_title}</div>
  </div>

  <div class="container">
{"".join(body_chunks)}  </div>

  <div class="footer">
    {footer_html}
  </div>
</div>
</body>
</html>
"""

    # Theme V2
    if ann:
        ann_parts = []
        if ann.get("label"):
            ann_parts.append(f'<div class="alert-title">{esc(ann["label"])}</div>')
        if ann.get("title"):
            ann_parts.append(f'<div class="alert-sub">{render_inline(ann["title"])}</div>')
        if ann.get("action"):
            ann_parts.append(f'<div class="alert-action">{esc(ann["action"])}</div>')
        if ann.get("date"):
            ann_parts.append(f'<div class="alert-date">{esc(ann["date"])}</div>')
        body_chunks.append('      <div class="card alert-card">\n        ' + "\n        ".join(ann_parts) + "\n      </div>\n")

    if spec.get("coreChanges"):
        items_html = "".join(
            f'<div class="list-item"><span class="num">{i}.</span><span class="body">{format_item_body(x)}</span></div>'
            for i, x in enumerate(spec["coreChanges"], 1)
        )
        body_chunks.append(
            '      <div class="section-banner">规则核心变化</div>\n'
            f'      <div class="card">{items_html}</div>\n'
        )

    body_chunks.append(render_systems_block(spec.get("systems"), "v2"))

    mod_idx = 0
    for sec in spec.get("sections", []):
        if sec.get("banner"):
            body_chunks.append(f'      <div class="section-banner">{esc(sec["banner"])}</div>\n')
        for mod in sec.get("modules", []):
            body_chunks.append(render_module_v2(mod, mod_idx))
            mod_idx += 1

    badge_html = f'      <div class="tag-highlight">{esc(badge)}</div>\n' if badge else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=800, initial-scale=1.0">
  <title>{plain_title}</title>
  <style>{style_css}</style>
</head>
<body>
  <div class="poster-container">
    <div class="top-logo-bar">
      <div class="logo-left">
        <svg width="34" height="24" viewBox="0 0 90 60" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M45 0L85 30L45 60L5 30L45 0Z" fill="#0052CC"/>
          <path d="M45 0L45 60L5 30L45 0Z" fill="#003399"/>
          <path d="M45 0L65 30L45 60L45 0Z" fill="#52B2FF"/>
        </svg>
        <div class="logo-text-group">
          <div class="zh-title">国泰海通证券</div>
          <div class="en-title">GUOTAI HAITONG SECURITIES</div>
        </div>
        <div class="divider-line"></div>
        <div class="dept-title">{dept}</div>
      </div>
    </div>

    <div class="header-section">
{badge_html}      <h1 class="main-title">{title}</h1>
      <p class="sub-title">{sub_title}</p>
    </div>

    <div class="content-padding">
{"".join(body_chunks)}    </div>
    <div class="footer-bar">{footer_html}</div>
  </div>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description="根据 JSON 规范构建 1:1 证券宣介海报 HTML/PNG（支持 --dual 单 JSON 一键双出）")
    parser.add_argument("spec", help="海报内容 JSON 文件路径")
    parser.add_argument("-o", "--output", help="输出 HTML 路径（默认与 JSON 同名 .html）")
    parser.add_argument("--theme", choices=["v3", "v2", "onescreen"], help="覆盖 JSON 中的 theme（v3 / v2 / onescreen）")
    parser.add_argument("--dual", action="store_true", help="单份 JSON 同步产出长图版（v3）与群分享一屏竖版（onescreen）")
    parser.add_argument("--render", action="store_true", help="生成 HTML 后立即调用 render_poster.py 导出 PNG")
    parser.add_argument("--png", help="指定导出 PNG 路径（配合 --render，非 --dual 模式）")
    parser.add_argument("--scale", type=int, default=2, help="PNG 导出倍率（默认 2）")
    parser.add_argument("--strict", action="store_true", help="透传给 render_poster.py：Lint 检出违规时阻断导出")
    parser.add_argument("--no-lint", action="store_true", help="透传给 render_poster.py：跳过合规 Lint")
    args = parser.parse_args()

    if not os.path.exists(args.spec):
        sys.exit(f"[ERROR] JSON 文件不存在：{args.spec}")

    with open(args.spec, "r", encoding="utf-8") as f:
        spec = json.load(f)

    base_html = args.output or (os.path.splitext(args.spec)[0] + ".html")
    base_no_ext, _ = os.path.splitext(base_html)
    out_dir = os.path.dirname(os.path.abspath(base_html))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    excluded = (spec.get("_meta") or {}).get("excludedPoints") or []
    exclude_arg = ",".join(str(x).strip() for x in excluded if str(x).strip())

    # 决定要构建的 (theme, html_path, png_path, effective_spec) 列表
    targets = []
    if args.dual:
        long_theme = args.theme if args.theme in ("v3", "v2") else spec.get("theme", "v3")
        if long_theme == "onescreen":
            long_theme = "v3"
        targets.append((long_theme, base_html, base_no_ext + ".png", spec))
        os_spec = dict(spec)
        if isinstance(spec.get("onescreenOverrides"), dict):
            os_spec.update(spec["onescreenOverrides"])
        targets.append(("onescreen", base_no_ext + "-onescreen.html", base_no_ext + "-onescreen.png", os_spec))
    else:
        targets.append((args.theme, base_html, args.png, spec))

    rc = 0
    for theme_name, html_out, png_out, eff_spec in targets:
        rendered = build_html(eff_spec, theme_override=theme_name)
        with open(html_out, "w", encoding="utf-8") as f:
            f.write(rendered)
        print(f"[SUCCESS] Poster HTML generated: {html_out}")

        if args.render:
            cmd = [sys.executable, os.path.join(SCRIPT_DIR, "render_poster.py"), html_out]
            if png_out:
                cmd.append(png_out)
            cmd += ["--scale", str(args.scale)]
            if args.strict:
                cmd.append("--strict")
            if args.no_lint:
                cmd.append("--no-lint")
            if exclude_arg:
                cmd += ["--exclude-terms", exclude_arg]
            res = subprocess.run(cmd)
            if res.returncode != 0:
                rc = res.returncode

    sys.exit(rc)


if __name__ == "__main__":
    main()
