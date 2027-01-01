#!/usr/bin/env python3
"""
GTHT 五大证券代码库图谱新鲜度与异常大表一键体检脚本（严格只读）
检查项：
  1. 对比本地源码目录最新源码文件 mtime vs ~/.cache/codebase-memory-mcp/*.db 的 mtime
  2. 统计各库 nodes / edges / DB 体积
  3. 识别单表异常膨胀（如 lsp_surface > 500MB 且占比 > 70%）并给出 .cbmignore 治理建议
"""
import datetime
import os
import sqlite3

CACHE_DIR = os.path.expanduser("~/.cache/codebase-memory-mcp")

REPOS = [
    ("jzjy", "集中交易", "Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc.db", "/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc"),
    ("jzqs", "集中清算", "Volumes-Macintosh-HD_Data-Project-jzqs-src-src.db", "/Volumes/Macintosh HD_Data/Project/jzqs/src/src"),
    ("dys",  "低延时",   "dys.db",                                          "/Volumes/Macintosh HD_Data/Project/dys/branches/master/tree"),
    ("cszx", "参数中心", "jygl_sys_cszx.db",                                "/Volumes/Macintosh HD_Data/Project/jygl/jygl_sys"),
    ("grc",  "全局风控", "Volumes-Macintosh-HD_Data-Project-grc.db",        "/Volumes/Macintosh HD_Data/Project/grc"),
]

SRC_EXTS = (".cpp", ".cc", ".c", ".h", ".hpp", ".pc", ".java", ".py", ".go", ".sql", ".xml", ".ts", ".js")
SKIP_DIRS = {".git", ".svn", "build", "dist", "node_modules", "__pycache__", ".venv", ".code-review-graph"}


def latest_source_mtime(root_dir):
    if not os.path.isdir(root_dir):
        return None, None
    max_t = 0.0
    max_f = None
    for r, dirs, files in os.walk(root_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if not f.endswith(SRC_EXTS):
                continue
            p = os.path.join(r, f)
            try:
                mt = os.path.getmtime(p)
                if mt > max_t:
                    max_t = mt
                    max_f = os.path.relpath(p, root_dir)
            except OSError:
                continue
    return (max_t if max_t > 0 else None), max_f


def inspect_db(db_path):
    size_mb = os.path.getsize(db_path) / (1024 * 1024)
    db_mtime = os.path.getmtime(db_path)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=3.0)
    try:
        nodes = conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
        edges = conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        top_tbl, top_mb = None, 0.0
        try:
            row = conn.execute(
                "SELECT name, SUM(pgsize)/1024.0/1024.0 AS mb FROM dbstat GROUP BY name ORDER BY mb DESC LIMIT 1"
            ).fetchone()
            if row:
                top_tbl, top_mb = row[0], float(row[1])
        except sqlite3.OperationalError:
            pass
        return size_mb, db_mtime, nodes, edges, top_tbl, top_mb
    finally:
        conn.close()


def fmt_ts(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else "-"


def main():
    print("=== GTHT 五大代码库图谱新鲜度与健康体检 ===")
    print(f"{'库':<6} {'系统':<8} {'状态':<16} {'DB时间':<17} {'源码最新':<17} {'节点/边':<16} {'体积':<8} {'诊断备注'}")
    print("-" * 112)
    for key, cn, db_file, src_dir in REPOS:
        db_path = os.path.join(CACHE_DIR, db_file)
        if not os.path.exists(db_path):
            print(f"{key:<6} {cn:<8} {'🔴 MISSING':<16} {'-':<17} {'-':<17} {'-':<16} {'-':<8} 缺失 DB，请执行 index_repository")
            continue

        size_mb, db_mtime, nodes, edges, top_tbl, top_mb = inspect_db(db_path)
        src_mtime, src_file = latest_source_mtime(src_dir)

        notes = []
        if src_mtime is None:
            status = "🟡 NO_SRC_DIR"
            notes.append("本地源码目录不可达")
        elif src_mtime > db_mtime + 60:
            lag_days = (src_mtime - db_mtime) / 86400.0
            status = f"🟡 STALE(+{lag_days:.1f}d)"
            notes.append(f"源码更新于 {src_file}，建议刷新索引")
        else:
            status = "🟢 FRESH"

        if top_tbl and top_mb > 500 and (top_mb / max(size_mb, 1)) > 0.7:
            notes.append(f"⚠️ 表 {top_tbl} 占 {top_mb:.0f}MB({top_mb/size_mb*100:.0f}%)，建议加 .cbmignore 排噪")

        ne_str = f"{nodes//1000}K/{edges//1000}K"
        print(f"{key:<6} {cn:<8} {status:<16} {fmt_ts(db_mtime):<17} {fmt_ts(src_mtime):<17} {ne_str:<16} {size_mb:>6.0f}M  {'; '.join(notes)}")


if __name__ == "__main__":
    main()
