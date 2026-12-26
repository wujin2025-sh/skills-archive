# -*- coding: utf-8 -*-
"""本季度需求指标看板 · 一键实时生成（数据快照 + 落版 HTML 片段）。

把「本季度需求指标看板」页的全部指标从两个权威源实时拉取，输出：
  1) 数据快照 JSON（docs/kpi_live_<quarter>.json）
  2) 可直接贴进 PPT 的看板页 HTML 片段（q3kpi-wrap），供 --apply 替换

取数源（复用已有脚本，口径一致）：
  - 受理数：fetch_accepted_count.py（个人驾驶舱 MyCockpit / accepted-demands）
      · 本季受理 = quarter 受理数；全年受理 = 不带 quarter
  - 版本排期交付：fetch_release_distribution.py（需求集合大宽表 / Story 粒度）
      · 交付数 = 排除占位 + 全局去重；覆盖版本数 = 分组数

用法：
  python gen_kpi_live.py --quarter 2026Q4                 # 拉数 + 出快照 + 打印片段
  python gen_kpi_live.py --quarter 2026Q4 --out docs/     # 指定快照输出目录
  python gen_kpi_live.py --quarter 2026Q4 \
      --apply "/Volumes/.../2026年四季度个人工作总结_吴进.html"   # 直接替换看板页并出快照

落版锚点：目标 HTML 中看板页须含 <!-- KPI_LIVE:START --> ... <!-- KPI_LIVE:END --> 一对注释，
--apply 只替换锚点之间内容，不动其它页。未加锚点时 --apply 报错退出（不破坏文件）。

⚠️ 实时口径：宽表 storyPlanLineDate 动态可变，数字随时间推进变化；本脚本输出为【生成时刻实时值】，
   与历史拍板基线可能不同，属正常。脚本只读取数据、写快照与指定 HTML 片段，不自动改 quarter_config.json。
"""
import os
import re
import sys
import json
import argparse
import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from fetch_accepted_count import (load_token_staff, fetch_rows as fetch_accepted,
                                  stats as accepted_stats, SESSION)
from fetch_release_distribution import (quarter_range, compute as compute_release, is_placeholder)
from probe_quarter_metrics import fetch_rows as fetch_wide

BLUE = "#0C72BB"
SOFT = "#85B7EB"
GREY = "#B8C5D6"
DEEP = "#1F497D"
RED = "#D9232E"
GOLD = "#8a5a12"

MARK_START = "<!-- KPI_LIVE:START -->"
MARK_END = "<!-- KPI_LIVE:END -->"


def month_label(ym):
    return "%d月" % int(ym[5:7])


def collect(quarter):
    m = re.fullmatch(r"(\d{4})Q([1-4])", quarter.strip(), re.I)
    if not m:
        raise SystemExit("季度格式应为 YYYYQn，如 2026Q4")
    year, q = int(m.group(1)), int(m.group(2))
    lo, hi = quarter_range(year, q)

    # ---- 受理数（驾驶舱 API）----
    token, staff = load_token_staff()
    staff = staff or "125360"
    rows_q, _ = fetch_accepted(year, q, staff, token)
    rows_y, _ = fetch_accepted(year, 0, staff, token)
    st_q = accepted_stats(rows_q)   # count / by_month
    st_y = accepted_stats(rows_y)

    # 各季分布（用于全年卡小字，季度内接口）
    quarters = {}
    for qq in (1, 2, 3, 4):
        rq, _ = fetch_accepted(year, qq, staff, token)
        quarters["Q%d" % qq] = accepted_stats(rq)["count"]

    # ---- 版本排期交付（宽表）----
    wide = fetch_wide()
    rel = compute_release(wide, lo, hi, "吴进", False, False)          # 本人/排除占位
    rel_ph = compute_release(wide, lo, hi, "吴进", False, True)        # 本人/含占位
    qsum = sum(quarters.values())

    snap = {
        "quarter": "%dQ%d" % (year, q),
        "year": year,
        "range": [lo, hi],
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "wide_table_rows": len(wide),
        "staff": staff,
        "accept": {
            "count": st_q["count"],
            "by_month": st_q["by_month"],
            "by_month_label": [(month_label(k), v) for k, v in st_q["by_month"].items()],
        },
        "year_total": {
            "count": st_y["count"],
            "quarters": quarters,
            "check": "Q1+Q2+Q3+Q4=%d vs 全年=%d → %s" % (
                qsum, st_y["count"], "OK" if qsum == st_y["count"] else "不一致"),
        },
        "release": {
            "delivered": rel["unique_demands"],
            "group_sum": rel["group_sum"],
            "cross_dup": rel["cross_version_demands"],
            "version_count": len(rel["groups"]),
            "groups": rel["groups"],
        },
        "release_with_placeholder": {
            "delivered": rel_ph["unique_demands"],
            "version_count": len(rel_ph["groups"]),
        },
        "data_source": "个人驾驶舱 MyCockpit（accepted-demands）/ 需求集合大宽表（Story 粒度）",
        "caveat": "宽表 storyPlanLineDate 动态可变，本快照为生成时刻实时值；Q4 为进行时，季末终值以实际为准。",
    }
    return snap


def render_fragment(snap):
    a = snap["accept"]
    y = snap["year_total"]
    r = snap["release"]
    date = snap["generated_at"][:10]

    # KPI 卡（平实口径，与定稿版式一致；卡片与脚注均不展示「含占位」参考口径）
    cards = [
        ("本季度受理需求", str(a["count"]), DEEP,
         "本人受理 · " + " + ".join("%s%d" % (lab, v) for lab, v in a["by_month_label"])),
        ("版本排期交付", str(r["delivered"]), RED,
         "按需求编号去重 · %d 版" % r["version_count"]),
        ("覆盖版本数", str(r["version_count"]), DEEP,
         "、".join(g["version"].replace("2026", "") for g in r["groups"][:4]) + " 等"),
        ("全年受理需求", str(y["count"]), GOLD,
         "2026 全年 · " + " + ".join("%s %d" % (k, v) for k, v in y["quarters"].items())),
    ]
    kpi_html = "".join(
        f'<div class="q3k-card"><div class="q3k-label">{lab}</div>'
        f'<div class="q3k-val" style="color:{color};">{val}</div>'
        f'<div class="q3k-note">{note}</div></div>'
        for lab, val, color, note in cards)

    # 版本分布柱状图：版本排期按日期升序全量展示（compute 已按版本名内日期排序）
    groups = r["groups"]
    bars_data = [(g["version"], g["demands"]) for g in groups]
    mx = max(v for _, v in bars_data) or 1
    def short_ver(v):
        # 版本标签去掉年份前缀防止窄柱标签换行（排序已在 compute 按原名完成，不受影响）
        return v.replace("2026", "") if v.startswith("2026") else v

    bars = "".join(
        f'<div class="q3bar-col"><div class="q3bar-num">{v}</div>'
        f'<div class="q3bar" style="height:{v / mx * 150:.0f}px;background:'
        f'{BLUE if i < 2 else (SOFT if i < 4 else GREY)};"></div>'
        f'<div class="q3bar-lab">{short_ver(lab)}</div></div>'
        for i, (lab, v) in enumerate(bars_data))

    # 左图：全年受理需求趋势（2026-12-12 减字增图规范：双图并排；Q4 进行时红色虚线框标示）
    quarters = y["quarters"]
    qmx = max(quarters.values()) or 1
    qbars_html = "".join(
        ('<div class="q3bar-col"><div class="q3bar-num" style="color:%s;">%d</div>'
         '<div class="q3bar" style="height:%.0fpx;background:linear-gradient(180deg,%s,#e57373);'
         'border:1.5px dashed #b71c1c;"></div><div class="q3bar-lab">Q4(进行时)</div></div>'
         % (RED, v, v / qmx * 150, RED)) if k == "Q4" else
        ('<div class="q3bar-col"><div class="q3bar-num">%d</div>'
         '<div class="q3bar" style="height:%.0fpx;background:%s;"></div>'
         '<div class="q3bar-lab">%d %s</div></div>'
         % (v, v / qmx * 150, SOFT if i == 0 else BLUE, snap["year"], k))
        for i, (k, v) in enumerate(quarters.items()))
    q4_label = " / ".join("%s%d" % (lab, v) for lab, v in a["by_month_label"])

    frag = f"""<div class="q3kpi-wrap">
  <div class="q3kpi-sub">吴进（125360） · 数据来源：个人驾驶舱 / 需求集合大宽表　|　本季 {snap['range'][0].replace('-', '.')[:7]} ~ {snap['range'][1].replace('-', '.')[:7]}、全年 {snap['year']}-01 ~ {snap['year']}-12　|　<b>数据截至 {date}，四季度为进行时（非终值）</b></div>
  <div class="q3kpi-grid">{kpi_html}</div>
  <div class="q3kpi-charts" style="grid-template-columns:1fr 1.4fr;gap:14px;">
    <div class="q3kpi-panel">
      <div class="q3p-title">全年受理需求趋势 <span>合计 {y['count']} · Q4 进行时（{q4_label}）</span></div>
      <div class="q3bar-chart">{qbars_html}</div>
    </div>
    <div class="q3kpi-panel">
      <div class="q3p-title">Q4 版本排期交付分布 <span>去重需求数 · {r['version_count']} 版合计 {r['delivered']}，跨版本重复 {r['cross_dup']}</span></div>
      <div class="q3bar-chart">{bars}</div>
    </div>
  </div>
  <div class="q3kpi-foot">口径：受理按 receive_time 统计（本人受理、不区分状态，{date} 实测本季 {a['count']} / 全年 {y['count']}）；版本交付按版本排期落 {snap['quarter']}、按需求编号去重、排除 2099-12-31 与年末 12-31 占位。来源：MyCockpit / 需求集合大宽表（Q4 进行时，终值待季末补录）。</div>
</div>"""
    return frag


def apply_to_html(html_path, frag):
    with open(html_path, encoding="utf-8") as f:
        html = f.read()
    if MARK_START not in html or MARK_END not in html:
        raise SystemExit("目标 HTML 缺少 %s / %s 锚点，未做改动" % (MARK_START, MARK_END))
    s = html.index(MARK_START) + len(MARK_START)
    e = html.index(MARK_END)
    new = html[:s] + "\n" + frag + "\n  " + html[e:]
    bak = html_path + ".bak.kpilive"
    with open(bak, "w", encoding="utf-8") as f:
        f.write(html)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(new)
    return bak


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quarter", required=True, help="如 2026Q4")
    ap.add_argument("--out", default=None, help="快照 JSON 输出目录")
    ap.add_argument("--apply", default=None, help="把看板页片段替换进该 HTML 文件（须含 KPI_LIVE 锚点）")
    args = ap.parse_args()

    snap = collect(args.quarter)
    frag = render_fragment(snap)

    print("=== 本季度需求指标看板 · %s 实时快照 ===" % snap["quarter"])
    print("生成时间:", snap["generated_at"], "| 宽表 %d 行" % snap["wide_table_rows"])
    print("本季受理: %d（%s）" % (snap["accept"]["count"], snap["accept"]["by_month"]))
    print("全年受理: %d | %s" % (snap["year_total"]["count"], snap["year_total"]["check"]))
    print("版本排期交付: %d（含占位 %d） | 覆盖版本 %d 个 | 分组求和 %d / 跨版本重复 %d" % (
        snap["release"]["delivered"], snap["release_with_placeholder"]["delivered"],
        snap["release"]["version_count"], snap["release"]["group_sum"], snap["release"]["cross_dup"]))
    for g in snap["release"]["groups"]:
        print("   %-24s %3d 项" % (g["version"], g["demands"]))

    if args.out:
        os.makedirs(args.out, exist_ok=True)
        p = os.path.join(args.out, "kpi_live_%s.json" % snap["quarter"])
        json.dump(snap, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("已写出快照:", p)
        fp = os.path.join(args.out, "kpi_live_%s.html" % snap["quarter"])
        open(fp, "w", encoding="utf-8").write(frag)
        print("已写出片段:", fp)

    if args.apply:
        bak = apply_to_html(args.apply, frag)
        print("已替换看板页:", args.apply)
        print("原文件备份:", bak)


if __name__ == "__main__":
    main()
