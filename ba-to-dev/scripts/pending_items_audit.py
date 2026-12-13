#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ba-to-dev 待确认事项动态清理工具（P1#30）。

目的：第四/五章「待确认事项」表是动态清单，杜绝「已确认/已闭环/属外部需求」
条目长期挂账误导读者。本脚本按判定矩阵自动识别候选，默认 dry-run 只输出，
--apply 才写盘删除+重编号。

判定矩阵（状态列优先，事项列交叉验证）：
  DEL   状态含 🟢/已闭环/已复核/已确认/已实证/已解决；或占位符已填真名（全文无该占位标记）
  REVIEW 事项主体属外部需求（另提需求编号/对方需求待办）且本需求范围已收敛 → 人工裁决
  KEEP  状态含 🔴/🟡/待确认/待研发/待实点/待补 且无上述信号（真待确认，保留）

安全约束：
  - 默认 dry-run；--apply 才写盘；--apply --force 连 REVIEW 一并删（人工确认后）
  - 删除前 grep 全文「待确认第 N 项 / 见待确认 N」类引用，有引用则跳过该条并告警
  - KEEP 项（尤其影响本期口径的 🔴）绝不自动删
  - 删除后重编号 1..N，保持表格对齐；空表则删掉 **待确认事项** 标题段
  - 不触碰 R11 原文指纹区间（待确认表在三章之后）

用法:
    python3 pending_items_audit.py <file.md>                    # 预览候选
    python3 pending_items_audit.py <file.md> --apply            # 删除 DEL 并重编号
    python3 pending_items_audit.py <file.md> --apply --force    # 连 REVIEW 一并删
"""
import argparse
import os
import re
import sys

# 判定关键词
DEL_STATUS_KW = ["🟢", "已闭环", "已复核", "已确认", "已实证", "已解决", "已复核闭环"]
KEEP_STATUS_KW = ["🔴", "🟡", "待确认", "待研发", "待实点", "待补", "待定", "待人工", "待业务"]
REVIEW_KW = ["另提需求", "另提的需求", "对方需求", "他组需求", "外部需求", "另提"]
PLACEHOLDER_PAT = re.compile(r"占位\s*[`']?(×××|xxx|XXX|XX|待补)")
REF_TMPL = r"(?:待确认(?:事项)?\s*第?\s*{n}|见待确认\s*{n}|待确认\s*第\s*{n}\s*项)"

HEAD_RE = re.compile(r"^\*\*待确认事项\*\*\s*[:：]?\s*$")
TABLE_SEP_RE = re.compile(r"^\|[\s:|-]+\|\s*$")


def split_row(line):
    """把 | a | b | c | 拆成 ['a','b','c']（去首尾空列）。"""
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    return cells


def find_table(lines):
    """定位待确认事项表，返回 (head_idx, header_idx, data_start, data_end) 或 None。"""
    for i, line in enumerate(lines):
        if HEAD_RE.match(line.strip()):
            # 向下找表头（第一个 | 开头行）与分隔行
            j = i + 1
            while j < len(lines) and not lines[j].lstrip().startswith("|"):
                j += 1
            if j >= len(lines):
                return None
            header = j
            k = j + 1
            if k < len(lines) and TABLE_SEP_RE.match(lines[k].strip()):
                k += 1
            # 数据行：连续的 | 开头行
            data_start = k
            while k < len(lines) and lines[k].lstrip().startswith("|"):
                k += 1
            return i, header, data_start, k
    return None


def classify(item, status, full_text):
    """返回 (判定, 理由)。"""
    # 1) 状态列已闭环信号（最高优先）
    for kw in DEL_STATUS_KW:
        if kw in status:
            return "DEL", f"状态含「{kw}」→ 已闭环"
    # 2) 占位符已填真名（全文无该占位标记）
    m = PLACEHOLDER_PAT.search(item)
    if m and m.group(1) not in full_text.replace(item, ""):
        return "DEL", f"占位符「{m.group(1)}」全文已消除 → 已修正"
    # 3) 外部需求主体（语义，交人工）
    for kw in REVIEW_KW:
        if kw in item:
            return "REVIEW", f"事项主体含「{kw}」→ 疑属外部需求，需人工确认"
    # 4) 真待确认
    for kw in KEEP_STATUS_KW:
        if kw in status:
            return "KEEP", f"状态含「{kw}」→ 真待确认"
    return "KEEP", "无闭环信号，保守保留"


def has_reference(full_text, num):
    """检查全文是否引用了第 num 项（排除待确认表自身所在行由调用方处理）。"""
    return bool(re.search(REF_TMPL.format(n=str(num)), full_text))


def main():
    ap = argparse.ArgumentParser(description="ba-to-dev 待确认事项动态清理（P1#30）")
    ap.add_argument("file", help="待检查/清理的 .md 文件")
    ap.add_argument("--apply", action="store_true", help="写盘删除 DEL 条目并重编号（默认仅预览）")
    ap.add_argument("--force", action="store_true", help="配合 --apply：连 REVIEW 条目一并删除")
    args = ap.parse_args()

    path = os.path.abspath(args.file)
    if not os.path.isfile(path):
        print(f"[ERROR] 文件不存在: {path}", file=sys.stderr)
        return 2

    with open(path, encoding="utf-8") as f:
        original = f.read()
    lines = original.splitlines(keepends=True)
    loc = find_table(lines)
    if not loc:
        print(f"[SKIP] {os.path.basename(path)}: 未找到「**待确认事项**」表")
        return 0

    head_idx, header_idx, data_start, data_end = loc
    full_text = original

    rows = []
    for idx in range(data_start, data_end):
        cells = split_row(lines[idx])
        if len(cells) < 3:
            continue
        num_raw = cells[0]
        num = re.sub(r"\D", "", num_raw) or str(idx - data_start + 1)
        item = cells[1]
        status = cells[2]
        verdict, reason = classify(item, status, full_text)
        # 引用检查（仅对拟删除项）
        if verdict == "DEL" and has_reference(full_text, num):
            verdict = "REVIEW"
            reason = f"检测到正文引用「待确认第 {num} 项」→ 拦截删除，转人工裁决（{reason}）"
        rows.append({"idx": idx, "num": num, "item": item, "status": status,
                     "verdict": verdict, "reason": reason, "line": lines[idx]})

    print(f"== {os.path.basename(path)} 待确认事项审计（共 {len(rows)} 条）==")
    print(f"{'编号':<5} {'判定':<8} {'事项（截断）':<40} 理由")
    for r in rows:
        item_short = r["item"][:38] + ("…" if len(r["item"]) > 38 else "")
        print(f"{r['num']:<5} {r['verdict']:<8} {item_short:<40} {r['reason']}")

    to_del = [r for r in rows if r["verdict"] == "DEL"]
    to_review = [r for r in rows if r["verdict"] == "REVIEW"]
    print(f"\n汇总: DEL={len(to_del)} REVIEW={len(to_review)} KEEP={len(rows)-len(to_del)-len(to_review)}")

    if not args.apply:
        print("\n[dry-run] 未写盘。加 --apply 执行删除+重编号；--apply --force 连 REVIEW 一并删。")
        return 0

    # 执行删除
    drop = {r["idx"] for r in to_del}
    if args.force:
        drop |= {r["idx"] for r in to_review}
    if not drop:
        print("\n[apply] 无可删条目，未写盘。")
        return 0

    kept = [r for r in rows if r["idx"] not in drop]
    # 重建表格数据行：保留其余行（表头/分隔/非表行），数据行按新编号重排
    new_lines = []
    kept_idx = 0
    for i, line in enumerate(lines):
        if data_start <= i < data_end:
            r = next((x for x in rows if x["idx"] == i), None)
            if r is None or i in drop:
                continue
            # 用新编号替换第一列，保留原行其余内容
            cells = split_row(line)
            cells[0] = str(kept_idx + 1)
            kept_idx += 1
            # 保留原行的列对齐风格：以原始行首 '|' 与各单元格宽度近似重建
            new_lines.append("| " + " | ".join(cells) + " |\n")
        else:
            new_lines.append(line)

    # 空表则删标题段（连同空行）
    if not kept:
        out = []
        skip = set(range(head_idx, data_end))
        for i, line in enumerate(new_lines):
            if i in skip:
                continue
            out.append(line)
        new_lines = out

    new_text = "".join(new_lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(new_text)
    print(f"\n[apply] 已删除 {len(drop)} 条，保留 {len(kept)} 条并重编号，写盘完成。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
