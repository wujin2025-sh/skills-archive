#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
代码知识图谱优先（Graph-First）毫秒级引擎 (_shared/graph_fast.py)
====================================================================
统一服务于 reverse-engineering-business-logic / biz-logic-query / ba-to-dev：
直接只读查询本地 CBM 知识图谱 SQLite（~/.cache/codebase-memory-mcp/*.db），
将原来 3~12s 的 CLI/grep 检索压缩到 ~40~80ms（提速 50x~200x），并内置 GBK/UTF-8 安全源码读取。

子命令:
  status                                              查看五系统图谱节点/边数与索引鲜度
  search <query> [--project p|all] [--path-filter f]  毫秒级图谱符号检索（nodes + nodes_fts）
  trace <func_or_qn> --project <p> [--direction ...]  毫秒级调用链追踪（edges 1~2 跳）
  snippet <file:start-end> [--project <p>]            自动 GBK/UTF-8 解码直读源码（带行号）
  coverage <project> <path1> [path2 ...]              毫秒级核查文件索引覆盖缺口（index_coverage）
  gbk-grep <keyword> --project <p>                    图谱 0 命中时的 GBK/UTF-8 安全兜底检索
"""
import argparse
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

CBM_CACHE_DIR = Path.home() / ".cache/codebase-memory-mcp"

# 2026-12-23 list_projects 实测真实注册名
PROJECTS = {
    "jzjy": "Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc",
    "dys": "dys",
    "jzqs": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src",
    "cszx": "jygl_sys_cszx",
    "grc": "Volumes-Macintosh-HD_Data-Project-grc",
}
REPO_ROOTS = {
    "jzjy": Path("/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc"),
    "dys": Path("/Volumes/Macintosh HD_Data/Project/dys/branches/master/tree"),
    "jzqs": Path("/Volumes/Macintosh HD_Data/Project/jzqs/src/src"),
    "cszx": Path("/Volumes/Macintosh HD_Data/Project/jygl/jygl_sys"),
    "grc": Path("/Volumes/Macintosh HD_Data/Project/grc"),
}
GBK_PROJECTS = {"jzjy", "cszx"}
DEFAULT_LABELS = ("Method", "Function", "Class", "Struct", "Interface")
CALL_EDGE_TYPES = ("CALLS", "HTTP_CALLS", "ASYNC_CALLS")


def _db_path(project: str):
    pname = PROJECTS.get(project, project)
    p = CBM_CACHE_DIR / f"{pname}.db"
    return p if p.is_file() else None


def _connect_ro(project: str):
    db = _db_path(project)
    if not db:
        return None
    return sqlite3.connect(f"file:{db}?mode=ro", uri=True)


def cmd_status(args):
    t0 = time.perf_counter()
    rows = []
    for short, full in PROJECTS.items():
        db = _db_path(short)
        if not db:
            rows.append((short, full, "MISSING", 0, 0, "-"))
            continue
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        nc = c.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
        ec = c.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        meta = c.execute("SELECT recorded_at, recording_status FROM index_coverage_meta LIMIT 1").fetchone()
        c.close()
        rec = f"{meta[0]} ({meta[1]})" if meta else "-"
        rows.append((short, full, "READY", nc, ec, rec))
    dt = (time.perf_counter() - t0) * 1000
    if args.json:
        print(json.dumps({"elapsed_ms": round(dt, 1), "projects": [
            dict(zip(("short", "project", "status", "nodes", "edges", "indexed_at"), r)) for r in rows
        ]}, ensure_ascii=False, indent=2))
        return
    print(f"| 简称 | 图谱项目名 | 状态 | 节点数 | 边数 | 索引时间 | ({dt:.1f}ms)")
    print("| :--- | :--- | :---: | ---: | ---: | :--- |")
    for r in rows:
        print(f"| {r[0]} | `{r[1]}` | {r[2]} | {r[3]:,} | {r[4]:,} | {r[5]} |")


def search_one(project: str, query: str, limit: int = 12, path_filter: str = None, labels=None):
    c = _connect_ro(project)
    if not c:
        return []
    lbls = tuple(labels) if labels else DEFAULT_LABELS
    ph = ",".join("?" * len(lbls))
    pf_sql = " AND file_path LIKE ?" if path_filter else ""
    pf_arg = (f"{path_filter}%",) if path_filter else ()
    cur = c.cursor()
    rows = cur.execute(
        f"SELECT label, name, file_path, start_line, end_line, qualified_name "
        f"FROM nodes WHERE label IN ({ph}) AND (name = ? OR name LIKE ?){pf_sql} "
        f"ORDER BY (name = ?) DESC, length(name) ASC LIMIT ?",
        (*lbls, query, f"%{query}%", *pf_arg, query, limit),
    ).fetchall()
    if not rows:
        fts_q = re.sub(r"[^A-Za-z0-9_\u4e00-\u9fff]+", " ", query).strip()
        if fts_q:
            try:
                rows = cur.execute(
                    f"SELECT n.label, n.name, n.file_path, n.start_line, n.end_line, n.qualified_name "
                    f"FROM nodes_fts f JOIN nodes n ON n.id = f.rowid "
                    f"WHERE nodes_fts MATCH ? AND n.label IN ({ph}){pf_sql} "
                    f"ORDER BY bm25(nodes_fts) LIMIT ?",
                    (fts_q, *lbls, *pf_arg, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = []
    if not rows and path_filter:
        rows = cur.execute(
            f"SELECT label, name, file_path, start_line, end_line, qualified_name "
            f"FROM nodes WHERE label IN ({ph}) AND name LIKE ? "
            f"ORDER BY length(name) ASC LIMIT ?",
            (*lbls, f"%{query}%", limit),
        ).fetchall()
    c.close()
    return [
        {"project": project, "label": r[0], "name": r[1], "file": r[2],
         "start_line": r[3], "end_line": r[4], "qn": r[5]}
        for r in rows
    ]


def cmd_search(args):
    t0 = time.perf_counter()
    targets = list(PROJECTS.keys()) if args.project == "all" else [p.strip() for p in args.project.split(",") if p.strip()]
    lbls = [x.strip() for x in args.label.split(",") if x.strip()] if args.label else None
    all_hits = []
    for pr in targets:
        all_hits.extend(search_one(pr, args.query, limit=args.limit, path_filter=args.path_filter, labels=lbls))
    dt = (time.perf_counter() - t0) * 1000
    if args.json:
        print(json.dumps({"elapsed_ms": round(dt, 1), "total": len(all_hits), "hits": all_hits}, ensure_ascii=False, indent=2))
        return
    if not all_hits:
        print(f"(图谱 0 命中: {args.query} @ {args.project}, {dt:.1f}ms) → 建议换英文符号或走 gbk-grep 兜底")
        return
    print(f"🔎 图谱命中 {len(all_hits)} 条 ({dt:.1f}ms):")
    for h in all_hits:
        span = f"{h['start_line']}-{h['end_line']}" if h["end_line"] and h["end_line"] >= (h["start_line"] or 0) else str(h["start_line"] or 1)
        print(f"  [{h['project']}] [{h['label']}] {h['name']} | {h['file']}:{span} | qn={h['qn']}")


def cmd_trace(args):
    t0 = time.perf_counter()
    c = _connect_ro(args.project)
    if not c:
        print(f"[ERR] 未找到项目图谱 DB: {args.project}", file=sys.stderr)
        sys.exit(2)
    cur = c.cursor()
    roots = cur.execute(
        "SELECT id, name, file_path, start_line, end_line, qualified_name "
        "FROM nodes WHERE (qualified_name = ? OR name = ?) AND label IN ('Method','Function') LIMIT 3",
        (args.target, args.target),
    ).fetchall()
    if not roots:
        c.close()
        print(f"(图谱未定位函数: {args.target} @ {args.project})")
        return

    edge_ph = ",".join("?" * len(CALL_EDGE_TYPES))
    def fetch_neighbors(nid, direction):
        if direction == "outbound":
            return cur.execute(
                f"SELECT DISTINCT n2.id, e.type, n2.name, n2.file_path, n2.start_line, n2.end_line "
                f"FROM edges e JOIN nodes n2 ON n2.id = e.target_id "
                f"WHERE e.source_id = ? AND e.type IN ({edge_ph}) LIMIT ?",
                (nid, *CALL_EDGE_TYPES, args.limit),
            ).fetchall()
        return cur.execute(
            f"SELECT DISTINCT n1.id, e.type, n1.name, n1.file_path, n1.start_line, n1.end_line "
            f"FROM edges e JOIN nodes n1 ON n1.id = e.source_id "
            f"WHERE e.target_id = ? AND e.type IN ({edge_ph}) LIMIT ?",
            (nid, *CALL_EDGE_TYPES, args.limit),
        ).fetchall()

    dirs = ("outbound", "inbound") if args.direction == "both" else (args.direction,)
    out = []
    for nid, name, fpath, sl, el, qn in roots:
        node_info = {"name": name, "file": f"{fpath}:{sl}-{el}", "qn": qn, "edges": {}}
        for d in dirs:
            hop1 = fetch_neighbors(nid, d)
            items = []
            for cid, etype, cname, cf, csl, cel in hop1:
                entry = {"hop": 1, "type": etype, "name": cname, "file": f"{cf}:{csl}-{cel}"}
                if args.depth >= 2:
                    hop2 = fetch_neighbors(cid, d)[:6]
                    entry["next"] = [{"name": x[2], "file": f"{x[3]}:{x[4]}"} for x in hop2]
                items.append(entry)
            node_info["edges"][d] = items
        out.append(node_info)
    c.close()
    dt = (time.perf_counter() - t0) * 1000
    if args.json:
        print(json.dumps({"elapsed_ms": round(dt, 1), "traces": out}, ensure_ascii=False, indent=2))
        return
    print(f"🧭 调用链追踪 ({args.project}, {args.direction}, depth={args.depth}, {dt:.1f}ms):")
    for node in out:
        print(f"\n● {node['name']}  ({node['file']})")
        print(f"  qn: {node['qn']}")
        for d, items in node["edges"].items():
            print(f"  [{d}: {len(items)}]")
            for it in items:
                print(f"    ├─ {it['name']} ({it['file']})")
                for nxt in it.get("next", []):
                    print(f"    │    └─ {nxt['name']} ({nxt['file']})")


def _decode_lines(path: Path, prefer_gbk=False):
    raw = path.read_bytes()
    for enc in (("gb18030", "utf-8") if prefer_gbk else ("utf-8", "gb18030")):
        try:
            return raw.decode(enc).splitlines(), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace").splitlines(), "utf-8(replace)"


def cmd_snippet(args):
    m = re.match(r"^(.+?):(\d+)(?:-(\d+))?$", args.spec.strip())
    if m:
        fpath, sl, el = m.group(1), int(m.group(2)), (int(m.group(3)) if m.group(3) else None)
    else:
        fpath, sl, el = args.spec.strip(), 1, 140
    p = Path(fpath)
    proj = args.project
    if not p.is_file():
        order = ([proj] if proj in REPO_ROOTS else []) + [k for k in REPO_ROOTS if k != proj]
        for k in order:
            cand = REPO_ROOTS[k] / fpath.lstrip("/")
            if cand.is_file():
                p, proj = cand, k
                break
    else:
        proj = next((k for k, r in REPO_ROOTS.items() if str(p).startswith(str(r))), proj)
    if not p.is_file():
        print(f"[ERR] 未找到源码文件: {fpath}", file=sys.stderr)
        sys.exit(2)
    lines, enc = _decode_lines(p, prefer_gbk=(proj in GBK_PROJECTS))
    total = len(lines)
    if el is None:
        s, e = max(1, sl - 10), min(total, sl + 60)
    else:
        s, e = max(1, sl), min(total, el)
    if e - s > args.max_lines:
        e = s + args.max_lines
    rel = str(p)
    if proj in REPO_ROOTS:
        try:
            rel = f"[{proj}] {p.relative_to(REPO_ROOTS[proj])}"
        except ValueError:
            pass
    print(f"// 源码：{rel}:{s}-{e}（总 {total} 行，编码={enc}）")
    for i in range(s, e + 1):
        print(f"{i:6d} | {lines[i - 1]}")


def cmd_coverage(args):
    t0 = time.perf_counter()
    c = _connect_ro(args.project)
    if not c:
        print(f"[ERR] 未找到项目图谱 DB: {args.project}", file=sys.stderr)
        sys.exit(2)
    cur = c.cursor()
    meta = cur.execute("SELECT recorded_at, recording_status, index_mode FROM index_coverage_meta LIMIT 1").fetchone()
    results = []
    for rp in args.paths:
        norm = rp.lstrip("/")
        gaps = cur.execute(
            "SELECT rel_path, kind, detail FROM index_coverage WHERE rel_path = ? OR rel_path LIKE ?",
            (norm, f"%{norm}"),
        ).fetchall()
        results.append({"path": norm, "status": "gap_recorded" if gaps else "no_recorded_gap",
                        "gaps": [{"rel_path": g[0], "kind": g[1], "detail": g[2]} for g in gaps]})
    c.close()
    dt = (time.perf_counter() - t0) * 1000
    print(f"🛡️ 索引覆盖核查 ({args.project}, indexed_at={meta[0] if meta else '-'}, {dt:.1f}ms):")
    for r in results:
        mark = "⚠️" if r["gaps"] else "✅"
        print(f"  {mark} {r['path']} → {r['status']}")
        for g in r["gaps"]:
            print(f"     - {g['kind']}: {g['detail']}")


def cmd_gbk_grep(args):
    root = REPO_ROOTS.get(args.project)
    if not root or not root.is_dir():
        print(f"[ERR] 代码仓不存在: {args.project}", file=sys.stderr)
        sys.exit(2)
    t0 = time.perf_counter()
    pat = args.keyword.encode("gb18030") if args.project in GBK_PROJECTS else args.keyword.encode("utf-8")
    target_dir = (root / args.subpath) if args.subpath and (root / args.subpath).is_dir() else root
    cmd = [
        "grep", "-rn", "-F", "--include=*.cpp", "--include=*.h", "--include=*.sql", "--include=*.xml",
        "--exclude-dir=.svn", "--exclude-dir=.git", "-m", "3",
    ]
    p = subprocess.run(
        [x.encode("utf-8") for x in cmd] + [pat, str(target_dir).encode("utf-8")],
        capture_output=True, timeout=20, env=dict(os.environ, LC_ALL="C"),
    )
    dt = (time.perf_counter() - t0) * 1000
    if not p.stdout:
        print(f"(0 命中: {args.keyword} @ {args.project}, {dt:.0f}ms)")
        return
    dec = "gb18030" if args.project in GBK_PROJECTS else "utf-8"
    lines = p.stdout.decode(dec, errors="replace").splitlines()[:args.limit]
    print(f"🔍 grep 命中 {len(lines)} 条 ({args.project}, {dt:.0f}ms):")
    for ln in lines:
        print("  " + ln.replace(str(root) + "/", ""))


def main():
    ap = argparse.ArgumentParser(description="代码知识图谱优先（Graph-First）毫秒级引擎")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status", help="五系统图谱状态与索引鲜度")
    p_st.add_argument("--json", action="store_true")
    p_st.set_defaults(func=cmd_status)

    p_s = sub.add_parser("search", help="毫秒级图谱符号检索")
    p_s.add_argument("query", help="英文函数/类/方法名或关键词")
    p_s.add_argument("--project", default="all", help="jzjy/dys/jzqs/cszx/grc/all 或逗号分隔")
    p_s.add_argument("--path-filter", default=None, help="路径前缀过滤，如 lbmdll/ 或 biz_impl/")
    p_s.add_argument("--label", default=None, help="节点类型过滤，如 Method,Function")
    p_s.add_argument("--limit", type=int, default=12)
    p_s.add_argument("--json", action="store_true")
    p_s.set_defaults(func=cmd_search)

    p_t = sub.add_parser("trace", help="毫秒级图谱调用链追踪")
    p_t.add_argument("target", help="函数名或完整 qualified_name")
    p_t.add_argument("--project", required=True, help="jzjy/dys/jzqs/cszx/grc")
    p_t.add_argument("--direction", choices=("outbound", "inbound", "both"), default="outbound")
    p_t.add_argument("--depth", type=int, choices=(1, 2), default=1)
    p_t.add_argument("--limit", type=int, default=15)
    p_t.add_argument("--json", action="store_true")
    p_t.set_defaults(func=cmd_trace)

    p_sn = sub.add_parser("snippet", help="自动 GBK/UTF-8 解码直读源码")
    p_sn.add_argument("spec", help="file:start-end 或 file:line")
    p_sn.add_argument("--project", default=None, help="jzjy/dys/jzqs/cszx/grc")
    p_sn.add_argument("--max-lines", type=int, default=180)
    p_sn.set_defaults(func=cmd_snippet)

    p_cov = sub.add_parser("coverage", help="毫秒级核查文件索引覆盖缺口")
    p_cov.add_argument("project", help="jzjy/dys/jzqs/cszx/grc")
    p_cov.add_argument("paths", nargs="+", help="相对路径列表")
    p_cov.set_defaults(func=cmd_coverage)

    p_g = sub.add_parser("gbk-grep", help="图谱 0 命中时的 GBK/UTF-8 安全兜底检索")
    p_g.add_argument("keyword", help="中文或英文检索词")
    p_g.add_argument("--project", default="jzjy", help="jzjy/dys/jzqs/cszx/grc")
    p_g.add_argument("--subpath", default=None, help="子目录限定，如 lbmdll/")
    p_g.add_argument("--limit", type=int, default=20)
    p_g.set_defaults(func=cmd_gbk_grep)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
