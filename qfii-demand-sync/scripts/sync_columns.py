#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""腾讯文档需求跟踪表 J/K/L 三列批量同步工具。

数据源：金融科技平台大宽表（交易结算核心系统需求集合）。
流程：fresh 拉取大宽表 -> 读在线表格 D 列 demandId -> 匹配低延时主系统
      -> 生成 J/K/L 三列 -> 批量写回 -> 回读验证。

三列口径（已与用户确认，务必保持）：
  J 列(计划排期, col9)  = 大宽表 planProdLineDate，纯 YYYYMMDD；有值覆盖、无值保留原值
  K 列(需求状态, col10) = 大宽表 storyStatusName（只取「低延时交易系统」主记录）
  L 列(版本排期, col11) = 大宽表 storyPlanLineName（严格口径，为空则清空）
多系统需求只取「低延时交易系统」那条主记录。
"""
import argparse
import json
import os
import re
import subprocess
import sys

# ---------------- 环境常量 ----------------
PY = "/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python"
WT_DIR = "/Users/wujin/.workbuddy/skills/wide-table-query"
WT_SCRIPT = os.path.join(WT_DIR, "scripts/wide_table_query.py")
WT_CACHE = os.path.join(WT_DIR, "scripts/downloads/.sheet_cache.json")
TDOC_DIR = "/Users/wujin/.workbuddy/skills/tencent-docs"

PROXY = "http://172.16.0.11:3128"
PROXY_ENV = {
    "NODE_USE_ENV_PROXY": "1",
    "HTTP_PROXY": PROXY,
    "HTTPS_PROXY": PROXY,
    "http_proxy": PROXY,
    "https_proxy": PROXY,
}

DEFAULT_FILE_ID = "KhApNaUjIurl"
DEFAULT_SHEET_ID = "BB08J2"
REFRESH_KEYWORD = "R2603250045"  # 仅用于触发全量拉取，缓存与关键字无关

# 列索引（0-based）
COL_LINK = 3   # D 需求链接
COL_J = 9      # 计划排期
COL_K = 10     # 需求状态
COL_L = 11     # 版本排期


def log(msg):
    print(msg, flush=True)


def mcporter(tool, args_obj):
    """通过 mcporter + 企业代理调用腾讯文档 MCP 工具，返回解析后的 JSON。"""
    env = os.environ.copy()
    env.update(PROXY_ENV)
    cmd = ["mcporter", "call", "tencent-docs", tool,
           "--args", json.dumps(args_obj, ensure_ascii=False)]
    r = subprocess.run(cmd, cwd=TDOC_DIR, env=env,
                       capture_output=True, text=True, timeout=180)
    out = r.stdout.strip()
    idx = out.find("{")
    if idx < 0:
        raise RuntimeError(
            "mcporter %s 无 JSON 输出\nstdout=%s\nstderr=%s"
            % (tool, out[:600], r.stderr[-600:]))
    try:
        data = json.loads(out[idx:])
    except json.JSONDecodeError as e:
        raise RuntimeError("mcporter %s JSON 解析失败: %s\n%s" % (tool, e, out[:800]))
    if data.get("error"):
        raise RuntimeError("mcporter %s 报错: %s" % (tool, data["error"]))
    return data


def cell_value(c):
    """按 value_type 取值。空单元格为 value_type=''/string_value=''/number_value=0，必须视为空。"""
    vt = c.get("value_type", "")
    if vt in ("STRING", "RICH_STRING"):
        return str(c.get("string_value", "")).strip()
    if vt == "NUMBER":
        return str(c.get("number_value", "")).strip()
    return ""  # value_type 为空 => 空单元格，不要回退取 number_value=0


def read_cells(file_id, sheet_id, r0, r1, c0, c1):
    """精确坐标读取单元格（return_csv:false），返回 {row: {col: value}}。"""
    args = {"file_id": file_id, "sheet_id": sheet_id,
            "start_row": r0, "end_row": r1,
            "start_col": c0, "end_col": c1, "return_csv": False}
    data = mcporter("sheet.get_cell_data", args)
    cells = data.get("cells", data.get("data", {}).get("cells", []))
    grid = {}
    for c in cells:
        grid.setdefault(c["row"], {})[c["col"]] = cell_value(c)
    return grid


def refresh_wide_table():
    """强制拉取最新大宽表数据（fintech 直连，不注入代理），返回缓存路径。"""
    log("[1/5] 拉取最新大宽表数据（--fresh，约 45s）...")
    env = os.environ.copy()  # 不注入 PROXY：fintech.gtht.com.cn 在代理例外列表，走直连
    cmd = [PY, WT_SCRIPT, REFRESH_KEYWORD, "--fresh", "-o", "/tmp/wt_sync_result.md"]
    r = subprocess.run(cmd, cwd=WT_DIR, env=env,
                       capture_output=True, text=True, timeout=240)
    if r.returncode != 0:
        raise RuntimeError("大宽表拉取失败:\n" + (r.stdout + r.stderr)[-1000:])
    if not os.path.exists(WT_CACHE):
        raise RuntimeError("大宽表缓存未生成: " + WT_CACHE)
    log("      完成，缓存: %s" % WT_CACHE)
    return WT_CACHE


def extract_demand_ids(grid):
    """从 D 列链接中提取 {row: demandId}。"""
    ids = {}
    for row, cols in grid.items():
        link = cols.get(COL_LINK, "")
        m = re.search(r"demandId=([A-Z0-9]+)", link)
        if m:
            ids[row] = m.group(1)
    return ids


def to_ymd(v):
    """规范化为纯 YYYYMMDD 字符串。"""
    v = str(v).strip()
    if not v or v.lower() in ("none", "nan"):
        return ""
    d = re.sub(r"[^0-9]", "", v)
    return d[:8] if len(d) >= 8 else ""


def build_values(cache, ids, grid):
    """读取缓存，按需求匹配低延时主系统，生成 J/K/L 写入值与对账清单。

    grid 为写入前读到的表格快照，用于记录 J 列原值（无排期时保留）。
    """
    rows = json.load(open(cache, encoding="utf-8"))["data"]["data"]
    by = {}
    for r in rows:
        by.setdefault(str(r.get("demandId", "")), []).append(r)

    def pick(g):
        for r in g:
            if "低延时交易系统" in str(r.get("storySystemName", "")):
                return r
        for r in g:
            if "低延时" in str(r.get("storySystemName", "")):
                return r
        return g[0] if g else None

    values, plan = [], []
    for row, did in sorted(ids.items()):
        g = by.get(did, [])
        r = pick(g) if g else None
        pd = to_ymd(r.get("planProdLineDate", "")) if r else ""
        st = str(r.get("storyStatusName", "")).strip() if r else ""
        vn = to_ymd(r.get("storyPlanLineName", "")) if r else ""

        # K 状态、L 版本排期：全量写（无值写空串以清空）
        values.append({"row": row, "col": COL_K, "value_type": "STRING", "string_value": st})
        values.append({"row": row, "col": COL_L, "value_type": "STRING", "string_value": vn})
        # J 计划排期：有值才覆盖，无值保留原值（如人工填写的「待定」）
        j_orig = grid.get(row, {}).get(COL_J, "")  # 写入前原值
        if pd:
            values.append({"row": row, "col": COL_J, "value_type": "STRING", "string_value": pd})
        plan.append({"row": row, "demandId": did, "J": pd, "K": st, "L": vn,
                     "J_expected": pd if pd else j_orig})
    return values, plan


def write_values(file_id, sheet_id, values):
    args = {"file_id": file_id, "sheet_id": sheet_id, "values": values}
    return mcporter("sheet.set_range_value", args)


def verify(file_id, sheet_id, plan):
    """回读 J/K/L，逐行核对写入结果。"""
    rows = [p["row"] for p in plan]
    grid = read_cells(file_id, sheet_id, min(rows), max(rows), COL_LINK, COL_L)

    def gv(row, col):
        return grid.get(row, {}).get(col, "")

    ok = True
    log("\n%-4s %-16s %-12s %-14s %-12s %s" %
        ("row", "demandId", "J计划排期", "K需求状态", "L版本排期", "校验"))
    log("-" * 78)
    for p in plan:
        row = p["row"]
        actual = (gv(row, COL_J), gv(row, COL_K), gv(row, COL_L))
        exp = (p.get("J_expected", p["J"]), p["K"], p["L"])
        match = actual == exp
        ok = ok and match
        log("%-4d %-16s %-12s %-14s %-12s %s" %
            (row, p["demandId"], actual[0] or "(空)", actual[1] or "(空)",
             actual[2] or "(空)", "OK" if match else "✗ 期望%s" % (exp,)))
    log("\n结果：" + ("全部一致 ✓" if ok else "存在差异 ✗"))
    return ok


def main():
    ap = argparse.ArgumentParser(description="腾讯文档需求跟踪表 J/K/L 三列批量同步")
    ap.add_argument("--file-id", default=DEFAULT_FILE_ID, help="腾讯文档 file_id")
    ap.add_argument("--sheet-id", default=DEFAULT_SHEET_ID, help="子表 sheet_id")
    ap.add_argument("--no-fresh", action="store_true", help="跳过拉取，直接用现有缓存")
    ap.add_argument("--dry-run", action="store_true", help="只生成清单，不写入")
    args = ap.parse_args()

    log("=" * 60)
    log("腾讯文档 J/K/L 三列同步  file=%s sheet=%s" % (args.file_id, args.sheet_id))
    log("=" * 60)

    # 1. 拉取最新大宽表
    cache = WT_CACHE if args.no_fresh else refresh_wide_table()

    # 2. 读 D 列需求编号 + J 列原值快照
    log("[2/5] 读取在线表格 D 列需求编号...")
    grid = read_cells(args.file_id, args.sheet_id, 0, 400, COL_LINK, COL_J)
    ids = extract_demand_ids(grid)
    if not ids:
        raise RuntimeError("D 列未找到任何 demandId，请检查 file_id/sheet_id 或表格结构")
    log("      找到 %d 个需求" % len(ids))

    # 3. 生成 J/K/L 值
    log("[3/5] 匹配低延时主系统，生成 J/K/L...")
    values, plan = build_values(cache, ids, grid)
    n_k = sum(1 for p in plan if p["K"])
    n_j = sum(1 for p in plan if p["J"])
    n_l = sum(1 for p in plan if p["L"])
    log("      待写入单元格 %d 个（J:%d K:%d L:%d）" % (len(values), n_j, n_k, n_l))

    if args.dry_run:
        log("\n[DRY-RUN] 以下为写入清单，未实际写入：")
        log(json.dumps(plan, ensure_ascii=False, indent=2))
        return

    # 4. 批量写回
    log("[4/5] 批量写回 J/K/L...")
    write_values(args.file_id, args.sheet_id, values)
    log("      写入完成")

    # 5. 回读验证
    log("[5/5] 回读验证...")
    ok = verify(args.file_id, args.sheet_id, plan)
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()
