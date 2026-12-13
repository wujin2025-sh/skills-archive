# -*- coding: utf-8 -*-
"""版本排期交付分布统计：按季度从需求集合大宽表统计各版本排期的去重需求数。

数据源：交易结算核心系统需求集合大宽表（getSheetContent 实时全量行，Story 粒度）
口径（与 SKILL「版本排期交付分布」一致）：
  1. 受理人过滤：demandReceiver 含本人（默认吴进）；--all-owner 可取消
  2. 季度过滤：storyPlanLineDate 落在 [季度首日, 季度末日]
  3. 排除占位：去掉 2099-xx-xx 与年末 12-31（--with-placeholder 可保留）
  4. 分组：按 storyPlanLineName（版本排期名），每组按 demandId 去重
  5. 汇总：分组求和 / 跨版本重复需求数 / 全局去重总数（=交付需求数）

用法：
  python fetch_release_distribution.py --quarter 2026Q4
  python fetch_release_distribution.py --quarter 2026Q4 --all-owner
  python fetch_release_distribution.py --quarter 2026Q4 --with-placeholder
  python fetch_release_distribution.py --year 2026            # 全年 1/1~12/31
  python fetch_release_distribution.py --quarter 2026Q4 --out docs/

⚠️ 宽表为动态数据：storyPlanLineDate 会随排期调整变化，行数与分布随时间增长/迁移。
   本脚本输出【实时口径】，可能与 SKILL 中 2026-11-11 拍板的基线（Q4=54）不一致。
   差异属正常（快照时点不同 + 排期被移出季度）；**替换 PPT 基线前须与用户确认**，不得自动覆盖 quarter_config.json。
"""
import os
import re
import json
import argparse
import collections
import datetime

from probe_quarter_metrics import fetch_rows


def quarter_range(y, q):
    first, last = (q - 1) * 3 + 1, q * 3
    end = 31 if last in (1, 3, 5, 7, 8, 10, 12) else 30
    if last == 2:
        end = 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28
    return "%d-%02d-01" % (y, first), "%d-%02d-%02d" % (y, last, end)


def is_placeholder(d):
    return d.startswith("2099") or d.endswith("-12-31")


def compute(rows, lo, hi, owner, all_owner, with_placeholder):
    if not all_owner and owner:
        rows = [r for r in rows if owner in str(r.get("demandReceiver") or "")]
    byver = collections.defaultdict(set)
    did_vers = collections.defaultdict(set)
    for r in rows:
        d = str(r.get("storyPlanLineDate") or "")[:10]
        if not d or not (lo <= d <= hi):
            continue
        if not with_placeholder and is_placeholder(d):
            continue
        did = r.get("demandId")
        if not did:
            continue
        ver = str(r.get("storyPlanLineName") or "(空版本)")
        byver[ver].add(did)
        did_vers[did].add(ver)
    # 版本排期按日期升序（版本名内 6 位日期，如 20261204 / 20261123热补丁）；无日期的排末尾
    def _ver_key(item):
        m = re.search(r"(20\d{6})", item[0])
        return (m.group(1) if m else "99999999", item[0])
    groups = sorted(((v, ids) for v, ids in byver.items()), key=_ver_key)
    cross = {d: vs for d, vs in did_vers.items() if len(vs) > 1}
    return {
        "groups": [{"version": v, "demands": len(ids)} for v, ids in groups],
        "group_sum": sum(len(ids) for _, ids in groups),
        "cross_version_demands": len(cross),
        "unique_demands": len(did_vers),
        "cross_detail": {d: sorted(vs) for d, vs in list(cross.items())[:20]},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quarter", default=None, help="如 2026Q4；与 --year 互斥")
    ap.add_argument("--year", type=int, default=None, help="统计全年 1/1~12/31")
    ap.add_argument("--owner", default="吴进")
    ap.add_argument("--all-owner", action="store_true", help="不限定受理人（全量口径）")
    ap.add_argument("--with-placeholder", action="store_true", help="保留 2099 / 12-31 占位")
    ap.add_argument("--out", default=None, help="JSON 输出目录（可选）")
    args = ap.parse_args()

    if args.quarter:
        m = re.fullmatch(r"(\d{4})Q([1-4])", args.quarter.strip(), re.I)
        if not m:
            raise SystemExit("季度格式应为 YYYYQn，如 2026Q4")
        y, q = int(m.group(1)), int(m.group(2))
        lo, hi = quarter_range(y, q)
        label = "%dQ%d" % (y, q)
    elif args.year:
        y, q = args.year, 0
        lo, hi = "%d-01-01" % y, "%d-12-31" % y
        label = "%d 全年" % y
    else:
        raise SystemExit("须指定 --quarter 或 --year")

    rows = fetch_rows()
    res = compute(rows, lo, hi, args.owner, args.all_owner, args.with_placeholder)
    result = {
        "label": label, "range": [lo, hi], "owner": None if args.all_owner else args.owner,
        "placeholder_included": args.with_placeholder,
        "wide_table_rows": len(rows),
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        **res,
        "WARNING": "实时宽表口径；storyPlanLineDate 动态可变，与 SKILL 历史基线可能不一致。"
                   "替换 PPT 基线前须与用户确认，不得自动覆盖 quarter_config.json。",
    }
    print("=== 版本排期交付分布 · %s ===" % label)
    print("区间 %s ~ %s | 受理人 %s | 占位 %s | 宽表 %d 行" % (
        lo, hi, "全部" if args.all_owner else args.owner,
        "含" if args.with_placeholder else "排除", len(rows)))
    for g in res["groups"]:
        print("  %-24s %3d 项" % (g["version"], g["demands"]))
    print("分组求和=%d | 跨版本重复需求=%d | 全局去重(交付需求数)=%d" % (
        res["group_sum"], res["cross_version_demands"], res["unique_demands"]))

    if args.out:
        os.makedirs(args.out, exist_ok=True)
        p = os.path.join(args.out, "release_distribution_%s.json" % label.replace(" ", "_"))
        json.dump(result, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("已写出:", p)


if __name__ == "__main__":
    main()
