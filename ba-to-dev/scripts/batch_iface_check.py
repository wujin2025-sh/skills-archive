#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
batch_iface_check.py — 本地接口知识库批量契约核对（fwzl-mcp 降级兜底专用）

用途
    fwzl-mcp（服务治理 MCP）不可用或未命中时，一条命令核完需求里出现的
    全部接口号，输出可直接粘进 ba-to-dev 文档的 Markdown 表格 + 三态建议，
    避免逐个接口号跑 4 次 interface_query.py。

数据源
    /Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/.interface_store.db
    interfaces（3257 条） / interface_fields（82421 条）

用法
    python3 batch_iface_check.py 124074 7390740 7490728
    python3 batch_iface_check.py 124074 --kw "融资|可冲抵|高流通|成本价"
    python3 batch_iface_check.py 124074 --json
    python3 batch_iface_check.py --search "高流通"        # 全库字段反查（定位字段来源）
    python3 batch_iface_check.py --search "保证金可用余额"

退出码
    0 全部命中 / 1 存在未命中项 / 11 本地库不可用（外置盘未挂载）
"""
import argparse
import json
import os
import re
import sqlite3
import sys

DB = "/Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/.interface_store.db"
DEFAULT_KW = r"融资|融券|可冲抵|高流通|成本价|数量|金额|负债|保证金"


def connect():
    if not os.path.exists(DB):
        print(f"[FATAL] 本地接口库不存在：{DB}\n"
              f"        外置盘 /Volumes/Macintosh HD_Data 未挂载？请挂载后重试。",
              file=sys.stderr)
        sys.exit(11)
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def fetch_iface(conn, code):
    return conn.execute(
        "SELECT * FROM interfaces WHERE code = ? LIMIT 1", (code,)
    ).fetchone()


def fetch_fields(conn, iid):
    ins, outs = [], []
    for r in conn.execute(
        "SELECT field_name, field_type, field_label, is_required, dict_code "
        "FROM interface_fields WHERE interface_id = ? ORDER BY id", (iid,)
    ):
        item = {
            "code": r["field_name"], "type": r["field_type"],
            "label": r["field_label"], "required": r["is_required"],
            "dict": r["dict_code"],
        }
        if _looks_input(r["field_name"]):
            ins.append(item)
        else:
            outs.append(item)
    return ins, outs


def _looks_input(code):
    """粗分入/出参（仅当 section 字段缺失时兜底）：出参多为 ->xxx 或全大写无前缀，
    入参多为小写无前缀。精确分节以 section 字段为准。"""
    if not code:
        return False
    return not code.startswith("->") and not code.isupper()


def split_by_section(conn, iid):
    """优先用 section 字段精确分节。"""
    ins, outs, other = [], [], []
    rows = list(conn.execute(
        "SELECT section, field_name, field_type, field_label, is_required, dict_code "
        "FROM interface_fields WHERE interface_id = ? ORDER BY id", (iid,)
    ))
    if rows and rows[0]["section"]:
        for r in rows:
            item = {"code": r["field_name"], "type": r["field_type"],
                    "label": r["field_label"], "required": r["is_required"],
                    "dict": r["dict_code"]}
            {"input": ins, "output": outs}.get((r["section"] or "").lower(), other).append(item)
        return ins, outs
    return fetch_fields(conn, iid)


def keyword_hits(fields, pattern):
    rx = re.compile(pattern, re.I)
    return [f for f in fields if rx.search(f"{f['code']} {f['label']}")]


def report(conn, codes, pattern):
    rows_out = []
    for code in codes:
        iface = fetch_iface(conn, code)
        if not iface:
            # 未精确命中 → 按名称模糊兜底提示
            like = conn.execute(
                "SELECT code, name FROM interfaces WHERE name LIKE ? LIMIT 5",
                (f"%{code}%",)
            ).fetchall()
            rows_out.append({"code": code, "found": False,
                             "hint": [f"{r['code']}|{r['name']}" for r in like]})
            continue
        ins, outs = split_by_section(conn, iface["id"])
        hits = keyword_hits(ins + outs, pattern)
        rows_out.append({
            "code": code, "found": True,
            "name": iface["name"], "system": iface["system_name"],
            "category": iface["category"], "type": iface["system_type"],
            "direction": iface["direction"], "version": iface["version"],
            "manager": iface["manager"], "paired": iface["paired_code"],
            "desc": iface["description"],
            "in": len(ins), "out": len(outs),
            "hits": [f"{h['code']}({h['label']})" for h in hits],
        })
    return rows_out


def print_md(rows, pattern):
    print("| 功能号 | 名称 | 系统·类型·版本 | 入/出参 | 口径相关字段命中 | 状态 |")
    print("| :--- | :--- | :--- | :-: | :--- | :-: |")
    for r in rows:
        if not r["found"]:
            hint = "；".join(r["hint"]) if r["hint"] else "无近似"
            print(f"| `{r['code']}` | — | — | — | 未精确命中，近似：{hint} | 🔴 |")
            continue
        hits = "、".join(r["hits"][:8]) if r["hits"] else "**0 命中**（该口径在接口层无字段来源）"
        print(f"| `{r['code']}` | {r['name']} | {r['system']}·{r['direction']}·v{r['version']} "
              f"| {r['in']} / {r['out']} | {hits} | {'🟢' if r['hits'] else '🟡'} |")
    print(f"\n> 关键词：`{pattern}` ｜ 数据源：本地接口知识库（**非** fwzl-mcp，"
          f"引用时须标注「本地库」并说明 fwzl 状态）")


def search_fields(conn, kw):
    rows = conn.execute(
        "SELECT i.code, i.name, i.system_name, f.field_name, f.field_label "
        "FROM interface_fields f JOIN interfaces i ON i.id = f.interface_id "
        "WHERE f.field_label LIKE ? OR f.field_name LIKE ? LIMIT 30",
        (f"%{kw}%", f"%{kw}%")
    ).fetchall()
    if not rows:
        print(f"「{kw}」本地库 82k 字段 **0 命中** → 接口层无字段来源，"
              f"须转表字段 / 内部计算口径确认")
        return 1
    print(f"「{kw}」命中 {len(rows)} 条（最多显示 30）：\n")
    print("| 功能号 | 接口名称 | 系统 | 字段 | 说明 |")
    print("| :--- | :--- | :--- | :--- | :--- |")
    for r in rows:
        print(f"| `{r['code']}` | {r['name']} | {r['system_name']} | `{r['field_name']}` | {r['field_label']} |")
    return 0


def main():
    ap = argparse.ArgumentParser(description="本地接口库批量契约核对（fwzl-mcp 降级兜底）")
    ap.add_argument("codes", nargs="*", help="一个或多个功能号/接口号")
    ap.add_argument("--kw", default=DEFAULT_KW, help=f"口径关键词正则（默认 {DEFAULT_KW}）")
    ap.add_argument("--search", metavar="KW", help="全库字段反查，定位某口径的字段来源")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    conn = connect()
    if args.search:
        sys.exit(search_fields(conn, args.search))
    if not args.codes:
        ap.error("至少给一个功能号，或用 --search")

    rows = report(conn, args.codes, args.kw)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print_md(rows, args.kw)
    sys.exit(0 if all(r["found"] for r in rows) else 1)


if __name__ == "__main__":
    main()
