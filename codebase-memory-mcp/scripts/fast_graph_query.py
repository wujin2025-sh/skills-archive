#!/usr/bin/env python3
"""
亚 10ms 只读 SQLite 五库并行快查引擎（GTHT 证券核心代码库专用）
直接以 ?mode=ro 只读连接 ~/.cache/codebase-memory-mcp/*.db，绕开 CLI 2~10s 冷启动与慢 Cypher。

用法示例:
  python3 fast_graph_query.py search MarginAvailableChecker --repo all
  python3 fast_graph_query.py search creditmargin --repo jzjy --limit 15
  python3 fast_graph_query.py callers GetMarginRate --repo dys --depth 2
  python3 fast_graph_query.py callees CheckRisk --repo dys --depth 2
  python3 fast_graph_query.py file margin_trading_security_trader --repo dys
"""
import argparse
import concurrent.futures
import os
import re
import sqlite3
import sys
import time

CACHE_DIR = os.path.expanduser("~/.cache/codebase-memory-mcp")

REPOS = {
    "jzjy": ("Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc.db", "集中交易"),
    "jzqs": ("Volumes-Macintosh-HD_Data-Project-jzqs-src-src.db", "集中清算"),
    "dys": ("dys.db", "低延时"),
    "cszx": ("jygl_sys_cszx.db", "参数中心"),
    "grc": ("Volumes-Macintosh-HD_Data-Project-grc.db", "全局风控"),
}


def open_ro(repo_key):
    db_file, _ = REPOS[repo_key]
    db_path = os.path.join(CACHE_DIR, db_file)
    if not os.path.exists(db_path):
        return None
    uri = f"file:{db_path}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=3.0)
    conn.row_factory = sqlite3.Row
    return conn


def _search_one_repo(repo_key, query, label=None, limit=20):
    t0 = time.perf_counter()
    conn = open_ro(repo_key)
    if not conn:
        return repo_key, [], 0.0, "DB not found"
    try:
        rows = []
        # 1. 优先尝试 FTS5（极速 2~7ms）
        safe_q = re.sub(r"[^0-9A-Za-z_\u4e00-\u9fa5]+", " ", query).strip()
        if safe_q:
            fts_expr = " ".join(f'"{tok}"*' for tok in safe_q.split())
            sql = """
                SELECT n.id, n.label, n.name, n.qualified_name, n.file_path, n.start_line, n.end_line
                FROM nodes_fts f
                JOIN nodes n ON n.id = f.rowid
                WHERE nodes_fts MATCH ?
            """
            params = [fts_expr]
            if label:
                sql += " AND n.label = ?"
                params.append(label)
            sql += " ORDER BY bm25(nodes_fts) LIMIT ?"
            params.append(limit)
            try:
                rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
            except sqlite3.OperationalError:
                rows = []

        # 2. 若 FTS 无结果（如含特殊符号或子串匹配），降级索引/LIKE 兜底
        if not rows:
            sql = """
                SELECT id, label, name, qualified_name, file_path, start_line, end_line
                FROM nodes
                WHERE (name LIKE ? OR qualified_name LIKE ? OR file_path LIKE ?)
            """
            pat = f"%{query}%"
            params = [pat, pat, pat]
            if label:
                sql += " AND label = ?"
                params.append(label)
            sql += " LIMIT ?"
            params.append(limit)
            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

        ms = (time.perf_counter() - t0) * 1000
        return repo_key, rows, ms, None
    finally:
        conn.close()


def cmd_search(args):
    target_repos = list(REPOS.keys()) if args.repo == "all" else [args.repo]
    t_all = time.perf_counter()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(target_repos)) as ex:
        futs = [ex.submit(_search_one_repo, r, args.query, args.label, args.limit) for r in target_repos]
        for fut in concurrent.futures.as_completed(futs):
            results.append(fut.result())

    order = {k: i for i, k in enumerate(target_repos)}
    results.sort(key=lambda x: order[x[0]])
    total_hits = sum(len(r[1]) for r in results)
    total_ms = (time.perf_counter() - t_all) * 1000

    print(f"=== Cross-Repo Graph Search: '{args.query}' | hits={total_hits} | elapsed={total_ms:.1f}ms ===")
    for repo_key, rows, ms, err in results:
        cn = REPOS[repo_key][1]
        if err:
            print(f"\n[{repo_key} · {cn}] ERROR: {err}")
            continue
        if not rows and args.repo == "all":
            continue
        print(f"\n[{repo_key} · {cn}] {len(rows)} hits ({ms:.1f}ms):")
        for r in rows:
            loc = f"{r['file_path']}:{r['start_line']}" if r["file_path"] else "-"
            print(f"  - [{r['label']}] {r['qualified_name']}  ({loc})")


def _resolve_seed_nodes(conn, name_or_qname):
    rows = conn.execute(
        "SELECT id, label, name, qualified_name, file_path, start_line FROM nodes WHERE qualified_name = ? OR name = ? LIMIT 10",
        (name_or_qname, name_or_qname),
    ).fetchall()
    if not rows:
        pat = f"%{name_or_qname}%"
        rows = conn.execute(
            "SELECT id, label, name, qualified_name, file_path, start_line FROM nodes WHERE name LIKE ? OR qualified_name LIKE ? LIMIT 10",
            (pat, pat),
        ).fetchall()
    return [dict(r) for r in rows]


def cmd_trace(args, direction):
    t0 = time.perf_counter()
    conn = open_ro(args.repo)
    if not conn:
        sys.exit(f"[ERROR] DB not found for repo: {args.repo}")
    try:
        seeds = _resolve_seed_nodes(conn, args.symbol)
        if not seeds:
            print(f"未在 [{args.repo}] 中找到符号: {args.symbol}")
            return

        print(f"=== {direction.upper()} Trace [{args.repo} · {REPOS[args.repo][1]}] | symbol='{args.symbol}' | depth={args.depth} ===")
        visited = set(s["id"] for s in seeds)
        frontier = [(s["id"], s["qualified_name"], 0) for s in seeds]

        for s in seeds:
            print(f"[SEED] ({s['label']}) {s['qualified_name']}  ({s['file_path']}:{s['start_line']})")

        hop_results = []
        for d in range(1, args.depth + 1):
            next_frontier = []
            if not frontier:
                break
            ids = [x[0] for x in frontier]
            placeholders = ",".join("?" for _ in ids)
            if direction == "callers":
                sql = f"""
                    SELECT e.target_id AS from_id, e.type, n.id, n.label, n.qualified_name, n.file_path, n.start_line
                    FROM edges e JOIN nodes n ON n.id = e.source_id
                    WHERE e.target_id IN ({placeholders}) AND e.type IN ('CALLS', 'HTTP_CALLS', 'ASYNC_CALLS', 'OVERRIDES')
                    LIMIT ?
                """
            else:
                sql = f"""
                    SELECT e.source_id AS from_id, e.type, n.id, n.label, n.qualified_name, n.file_path, n.start_line
                    FROM edges e JOIN nodes n ON n.id = e.target_id
                    WHERE e.source_id IN ({placeholders}) AND e.type IN ('CALLS', 'HTTP_CALLS', 'ASYNC_CALLS', 'OVERRIDES')
                    LIMIT ?
                """
            rows = conn.execute(sql, ids + [args.limit]).fetchall()
            for r in rows:
                hop_results.append((d, dict(r)))
                if r["id"] not in visited:
                    visited.add(r["id"])
                    next_frontier.append((r["id"], r["qualified_name"], d))
            frontier = next_frontier

        ms = (time.perf_counter() - t0) * 1000
        if not hop_results:
            print(f"  (无 {direction} 边记录，耗时 {ms:.1f}ms)")
            return
        for d, r in hop_results[:args.limit]:
            indent = "  " * d
            arrow = "⬅" if direction == "callers" else "➔"
            print(f"{indent}{arrow} [hop {d} · {r['type']}] {r['qualified_name']}  ({r['file_path']}:{r['start_line']})")
        print(f"--- total edges shown={min(len(hop_results), args.limit)} | elapsed={ms:.1f}ms ---")
    finally:
        conn.close()


def cmd_file(args):
    target_repos = list(REPOS.keys()) if args.repo == "all" else [args.repo]
    t0 = time.perf_counter()
    for repo_key in target_repos:
        conn = open_ro(repo_key)
        if not conn:
            continue
        try:
            rows = conn.execute(
                """SELECT label, qualified_name, file_path, start_line, end_line
                   FROM nodes WHERE file_path LIKE ? ORDER BY file_path, start_line LIMIT ?""",
                (f"%{args.path}%", args.limit),
            ).fetchall()
            if rows:
                print(f"\n[{repo_key} · {REPOS[repo_key][1]}] {len(rows)} symbols:")
                for r in rows:
                    print(f"  - L{r['start_line']}-{r['end_line']} [{r['label']}] {r['qualified_name']}  ({r['file_path']})")
        finally:
            conn.close()
    print(f"\n--- elapsed={(time.perf_counter() - t0) * 1000:.1f}ms ---")


def main():
    parser = argparse.ArgumentParser(description="GTHT 五大证券代码库亚 10ms 只读 SQLite 图谱快查工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_s = sub.add_parser("search", help="FTS5 跨库符号/文件极速检索")
    p_s.add_argument("query", help="函数名、类名、表名或关键词")
    p_s.add_argument("--repo", default="all", choices=["all"] + list(REPOS.keys()))
    p_s.add_argument("--label", help="可选过滤：Function / Method / Class / File")
    p_s.add_argument("--limit", type=int, default=15)
    p_s.set_defaults(func=cmd_search)

    p_in = sub.add_parser("callers", help="查上游调用方（爆炸半径）")
    p_in.add_argument("symbol", help="函数名或 qualified_name")
    p_in.add_argument("--repo", required=True, choices=list(REPOS.keys()))
    p_in.add_argument("--depth", type=int, default=2)
    p_in.add_argument("--limit", type=int, default=30)
    p_in.set_defaults(func=lambda a: cmd_trace(a, "callers"))

    p_out = sub.add_parser("callees", help="查下游被调用方（动作链）")
    p_out.add_argument("symbol", help="函数名或 qualified_name")
    p_out.add_argument("--repo", required=True, choices=list(REPOS.keys()))
    p_out.add_argument("--depth", type=int, default=2)
    p_out.add_argument("--limit", type=int, default=30)
    p_out.set_defaults(func=lambda a: cmd_trace(a, "callees"))

    p_f = sub.add_parser("file", help="按文件路径列出全部符号与行号")
    p_f.add_argument("path", help="文件名或路径子串")
    p_f.add_argument("--repo", default="all", choices=["all"] + list(REPOS.keys()))
    p_f.add_argument("--limit", type=int, default=40)
    p_f.set_defaults(func=cmd_file)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
