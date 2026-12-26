#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ba-to-dev 10x 提速并发预研引擎 (fast_prefetch.py)。

将 Step 1（本地检索 / 平台骨架）与 Step 2 第 1 波次（常青库 / 需求依赖 /
接口契约 / 菜单反查 / 订阅矩阵 / OpenViking / 本地代码 rg 初筛）
合并为单命令并发执行，消除 6~10 轮 LLM 工具往返。

2026-12-23 提速修订：CBM 代码知识图谱升为第一波首查（英文符号精准查询实测
3~5.4s，旧结论「30~120s」仅适用于中文盲搜）；项目名以 list_projects 实测为准
（dys 注册名即 `dys`）。无 rg 时不再静默跳过代码初筛，改由 CBM 承载。

用法:
    python3 fast_prefetch.py R2612110102
    python3 fast_prefetch.py R2612110102 --force --kw "追加,平仓" --sym "CheckMargin,t_order"
    python3 fast_prefetch.py R2612110102 --out /tmp/ba_prefetch_R2612110102.md
"""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
OBSIDIAN_ROOT = Path("/Volumes/Macintosh HD_Data/obsidian")
DEMAND_DIR = OBSIDIAN_ROOT / "100_Projects" / "需求分析"
WIKI_DIR = OBSIDIAN_ROOT / "200_Knowledge"
OPENVIKING_SCRIPT = Path.home() / ".workbuddy/skills/openviking-query/openviking_mcp.py"
SUB_MATRIX_SCRIPT = Path.home() / ".workbuddy/skills/biz-logic-query/scripts/subscription_matrix.py"

CODE_REPOS = [
    ("jzjy", Path("/Volumes/Macintosh HD_Data/Project/jzjy")),
    ("dys", Path("/Volumes/Macintosh HD_Data/Project/dys")),
    ("jzqs", Path("/Volumes/Macintosh HD_Data/Project/jzqs")),
    ("grc", Path("/Volumes/Macintosh HD_Data/Project/grc")),
    ("cszx", Path("/Volumes/Macintosh HD_Data/Project/jygl/jygl_sys")),
]

# CBM 图谱真实注册名（2026-12-23 list_projects 实测，严禁凭目录路径拼项目名）
CBM_BIN = Path.home() / ".local/bin/codebase-memory-mcp"
CBM_PROJECTS = {
    "jzjy": "Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc",
    "cszx": "jygl_sys_cszx",
    "dys": "dys",
    "grc": "Volumes-Macintosh-HD_Data-Project-grc",
    "jzqs": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src",
}
KB_FILE = SKILL_DIR / "references" / "graph_lookup.md"
SYM_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]{3,})`")
ZH_RE = re.compile(r"[\u4e00-\u9fa5]{2,6}")


def load_kb_symbols():
    """解析 §8 预映射字典：业务概念(中文) → (系统域, [英文符号])。"""
    if not KB_FILE.is_file():
        return []
    rows = []
    for line in KB_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.startswith("|") or line.startswith("| :") or line.startswith("| 业务概念"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3:
            continue
        concept, domain = cells[0], cells[1].lower()
        syms = list(dict.fromkeys(SYM_RE.findall(cells[2])))
        # 过滤纯 SQL 关键字/字典常量噪声
        syms = [s for s in syms if s.lower() not in {"select", "where", "from", "and", "in", "null"}]
        if syms:
            rows.append((concept, domain, syms[:4]))
    return rows


def pick_cbm_queries(title, user_syms):
    """按 §8 预映射字典 + 显式 --sym 生成 CBM 首查任务 [(sym, [project,...])]，最多 4 组。"""
    tasks = []
    seen = set()
    for s in user_syms:
        if s not in seen:
            seen.add(s)
            tasks.append((s, list(CBM_PROJECTS.values())))
    if len(tasks) >= 4:
        return tasks[:4]

    # 滑动窗口生成标题 2~6 字中文片段（避免正则贪心切分漏掉「行权融资」这类 4 字核心词）
    zh = "".join(ZH_RE.findall(title))
    title_zh = {zh[i:i + n] for n in range(2, 7) for i in range(len(zh) - n + 1)}
    kb = load_kb_symbols()
    scored = []
    for concept, domain, syms in kb:
        # 严格包含评分：仅统计标题片段命中字典概念，按片段长度加权（≥3 字才计分，滤泛词）
        score = sum(len(z) for z in title_zh if len(z) >= 3 and z in concept)
        conc = concept.strip("*_ ")
        if conc and conc in title:
            score += 10
        if score >= 3:
            scored.append((score, domain, syms))
    scored.sort(key=lambda x: -x[0])
    for _, domain, syms in scored:
        candidates = [k for k in CBM_PROJECTS if k in domain]
        if not candidates:
            continue
        for s in syms:
            if s in seen:
                continue
            seen.add(s)
            tasks.append((s, [CBM_PROJECTS[k] for k in candidates]))
            if len(tasks) >= 4:
                return tasks
    return tasks


def run_cbm_batch(queries):
    """第一波全并发执行代码知识图谱首查：优先 _shared/graph_fast.py 毫秒级直查（~40ms），缺 DB 才回退 CBM CLI。"""
    if not queries:
        return [], 0.0
    t0 = time.perf_counter()
    # 反向映射：全名 -> 简称（供 graph_fast.search_one 使用）
    rev_proj = {v: k for k, v in CBM_PROJECTS.items()}
    shared_dir = str(Path.home() / ".workbuddy/skills/_shared")
    if shared_dir not in sys.path and os.path.isdir(shared_dir):
        sys.path.insert(0, shared_dir)
    gf = None
    try:
        import graph_fast as gf  # noqa: PLC0415
    except Exception:
        gf = None

    flat = [(sym, proj) for sym, projs in queries for proj in projs]

    def _one(sym, proj):
        t1 = time.perf_counter()
        if gf is not None:
            short = rev_proj.get(proj, proj)
            hits = gf.search_one(short, sym, limit=6)
            dt = time.perf_counter() - t1
            if hits:
                fmt = [
                    f"[{h['label']}] {h['name']} | {h['file']}:{h['start_line']}-{h['end_line']} | qn={h['qn']}"
                    for h in hits[:6]
                ]
                return sym, proj, fmt, dt
            # 若本地 DB 存在且返回 0 命中，不再浪费 4s 重复跑 CLI
            if gf._db_path(short):
                return sym, None, [], dt
        if not CBM_BIN.is_file():
            return sym, None, [], 0.0
        cmd = [
            str(CBM_BIN), "cli", "search_graph",
            "--project", proj, "--query", sym,
            "--limit", "6", "--format", "tree",
        ]
        rc, out, err, dt = run_cmd(cmd, timeout=12)
        body = "\n".join(l for l in out.splitlines() if "level=info" not in l).strip()
        if rc == 0 and body and "total: 0" not in body:
            return sym, proj, body.splitlines()[:8], dt
        return sym, None, [], dt

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(lambda q: _one(*q), flat):
            if res[2]:
                results.append(res)
    return results, time.perf_counter() - t0


def run_cmd(cmd, timeout=15, env_extra=None):
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    t0 = time.perf_counter()
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        dt = time.perf_counter() - t0
        out = (res.stdout or "").strip()
        err = (res.stderr or "").strip()
        return res.returncode, out, err, dt
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout ({timeout}s)", time.perf_counter() - t0
    except Exception as e:
        return 1, "", str(e), time.perf_counter() - t0


def search_local_demand(req_id: str):
    """L1/L2/L3 检索本地需求分析目录。"""
    t0 = time.perf_counter()
    if not DEMAND_DIR.is_dir():
        return None, "missing_dir", time.perf_counter() - t0

    all_mds = sorted(DEMAND_DIR.rglob("*.md"))
    for p in all_mds:
        if req_id in p.name:
            return p, "L1(文件名)", time.perf_counter() - t0

    for p in all_mds:
        head = p.read_text(encoding="utf-8", errors="ignore")[:800]
        if re.search(rf"^req_id:\s*['\"]?{re.escape(req_id)}\b", head, re.M):
            return p, "L2(front-matter)", time.perf_counter() - t0

    for p in all_mds:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if req_id in txt:
            return p, "L3(正文兜底)", time.perf_counter() - t0

    return None, "miss", time.perf_counter() - t0


def extract_signals(text: str, title: str, req_id: str = ""):
    """从需求文本中提取接口号、文件编号、关联需求号、附件信号、核心词。"""
    func_codes = sorted(set(re.findall(r"(?<!\d)(\d{5,7})(?!\d)", text)))
    # 过滤常见年份/日期前缀与员工号片段
    func_codes = [c for c in func_codes if not c.startswith(("2025", "2026", "2024")) and c != "125360"]
    # 覆盖 Q/A（回流/下发）、C（清算下场 C25/C26/C27）、S（参数下发 S05/S24）、P（参数文件 P32）
    file_codes = sorted(set(re.findall(r"(?<![A-Za-z0-9])([QACSP]\d{2}[A-Z]?\d{0,2})(?![A-Za-z0-9])", text)))
    # 关联需求号（排除自身 req_id）
    related_reqs = sorted({r for r in re.findall(r"\bR\d{10}\b", text) if r != req_id})
    # 附件信号（属性速览表「平台附件」行或 downloadUrl）
    att_urls = sorted(set(re.findall(r"https?://[^\s\)|\"']*download[^\s\)|\"']*", text, re.I)))
    # 简单提取中文词组作为默认检索词
    clean_title = re.sub(r"^关于|需求$", "", title)
    return func_codes[:12], file_codes[:8], related_reqs[:6], att_urls[:6], clean_title


def run_openviking_batch(keywords):
    """2~3 个近义/切分关键词并行执行 openviking find 并合并去重。"""
    kws = [k.strip() for k in keywords if k and len(k.strip()) >= 2][:3]
    if not kws or not OPENVIKING_SCRIPT.is_file():
        return "", 0.0
    t0 = time.perf_counter()
    env_extra = {"NO_PROXY": "csgl.gtht.com.cn,fintech.gtht.com.cn", "no_proxy": "csgl.gtht.com.cn,fintech.gtht.com.cn"}

    def _one(kw):
        rc, out, err, dt = run_cmd(
            [sys.executable, str(OPENVIKING_SCRIPT), "find", kw, "--limit", "5"],
            timeout=18,
            env_extra=env_extra,
        )
        return kw, rc, out, err, dt

    sections = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(kws)) as ex:
        for kw, rc, out, err, dt in ex.map(_one, kws):
            body = out[:700] if out else (err or "无命中")
            sections.append(f"### query: {kw} ({dt:.2f}s)\n{body}")
    return "\n\n".join(sections), time.perf_counter() - t0


def scan_evergreen_wiki(keywords):
    """钩子 A：扫描 200_Knowledge 常青笔记命中情况。"""
    t0 = time.perf_counter()
    hits = []
    if not WIKI_DIR.is_dir():
        return hits, 0.0
    kws = [k.strip() for k in keywords if len(k.strip()) >= 2]
    for p in sorted(WIKI_DIR.rglob("*.md")):
        if p.parent == WIKI_DIR or p.name.endswith("_Index.md"):
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        head = txt[:600]
        score = sum(1 for k in kws if k in p.stem or k in head)
        if score > 0:
            vf = re.search(r"^verified:\s*(.+)$", head, re.M)
            verified = vf.group(1).strip() if vf else "null"
            hits.append((score, str(p.relative_to(WIKI_DIR)), verified))
    hits.sort(key=lambda x: (-x[0], x[1]))
    return hits[:8], time.perf_counter() - t0


def run_rg_code(patterns):
    """用 ripgrep（无则回退到排除 .svn 的 grep）并发扫描本地代码仓。"""
    if not patterns:
        return [], 0.0
    rg_bin = shutil.which("rg") or next(
        (p for p in ("/opt/homebrew/bin/rg", "/usr/local/bin/rg") if os.path.isfile(p)),
        None,
    )
    t0 = time.perf_counter()
    pattern = "|".join(re.escape(p) for p in patterns[:6] if p)
    if not pattern:
        return [], 0.0

    results = []

    def _scan_one(name, repo_path):
        if not repo_path.is_dir():
            return None
        if rg_bin:
            cmd = [
                rg_bin, "-n", "--no-heading", "--max-count", "3",
                "--max-filesize", "2M", "-g", "!.svn/**", "-g", "!.git/**",
                pattern, str(repo_path),
            ]
        else:
            cmd = [
                "grep", "-rnE", "--max-count=3",
                "--exclude-dir=.svn", "--exclude-dir=.git", "--exclude-dir=.code-review-graph",
                pattern, str(repo_path),
            ]
        rc, out, _, dt = run_cmd(cmd, timeout=10)
        if rc == 0 and out:
            lines = out.splitlines()[:12]
            return name, lines, dt
        return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(lambda item: _scan_one(*item), CODE_REPOS):
            if res:
                results.append(res)
    return results, time.perf_counter() - t0


def main():
    ap = argparse.ArgumentParser(description="ba-to-dev 10x 提速并发预研脚本")
    ap.add_argument("req_id", help="需求编号，如 R2612110102")
    ap.add_argument("--force", action="store_true", help="强制从平台拉取最新骨架")
    ap.add_argument("--kw", default="", help="逗号分隔的业务关键词，如 融资,平仓")
    ap.add_argument("--sym", default="", help="逗号分隔的代码符号/表名，如 t_order,GetMarginRate")
    ap.add_argument("--deep-code", action="store_true", help="无 rg 时仍强制用 grep 扫全仓")
    ap.add_argument("--out", default="", help="输出报告路径（默认打印到 stdout）")
    args = ap.parse_args()

    t_start = time.perf_counter()
    req_id = args.req_id.strip().upper()
    if not re.match(r"^R\d{10}$", req_id):
        print(f"[ERR] 需求编号格式须为 R+10位数字，收到: {req_id}", file=sys.stderr)
        sys.exit(2)

    # Step 1: 本地检索 或 平台骨架拉取
    local_path, hit_tier, dt_local = search_local_demand(req_id)
    skel_path = None
    doc_text = ""
    title = ""

    if local_path and not args.force:
        doc_text = local_path.read_text(encoding="utf-8", errors="ignore")
        m_h1 = re.search(r"^#\s+(.+)$", doc_text, re.M)
        title = m_h1.group(1).strip() if m_h1 else local_path.stem
    else:
        skel_path = Path(f"/tmp/ba_skel_{req_id}.md")
        rc, out, err, dt_skel = run_cmd(
            [
                sys.executable,
                str(SCRIPTS_DIR / "extract_demand.py"),
                req_id, "--online", "--out", str(skel_path),
            ],
            timeout=30,
            env_extra={"NO_PROXY": "fintech.gtht.com.cn", "no_proxy": "fintech.gtht.com.cn"},
        )
        dt_local += dt_skel
        if skel_path.is_file():
            doc_text = skel_path.read_text(encoding="utf-8", errors="ignore")
            m_h1 = re.search(r"^#\s+(.+)$", doc_text, re.M)
            title = m_h1.group(1).strip() if m_h1 else req_id
        else:
            print(f"[ERR] 拉取平台骨架失败 (rc={rc}): {err or out}", file=sys.stderr)
            sys.exit(1)

    func_codes, file_codes, related_reqs, att_urls, clean_title = extract_signals(doc_text, title, req_id)
    user_kws = [k.strip() for k in args.kw.split(",") if k.strip()]
    user_syms = [s.strip() for s in args.sym.split(",") if s.strip()]

    # 提取 2~4 字中文片段作为常青库补充关键词
    title_chunks = re.findall(r"[\u4e00-\u9fa5]{2,6}", clean_title)
    wiki_kws = list(dict.fromkeys(user_kws + title_chunks))

    # Step 2: 第 1 波次全并发发枪
    tasks = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        tasks["wiki"] = ex.submit(scan_evergreen_wiki, wiki_kws)

        dep_cmd = [sys.executable, str(SCRIPTS_DIR / "demand_dep_find.py"), req_id]
        if clean_title and not local_path:
            dep_cmd += ["--summary", clean_title]
        if user_kws:
            dep_cmd += user_kws[:3]
        tasks["dep"] = ex.submit(run_cmd, dep_cmd, 15)

        if func_codes:
            tasks["iface"] = ex.submit(
                run_cmd,
                [sys.executable, str(SCRIPTS_DIR / "batch_iface_check.py")] + func_codes,
                15,
            )
            if (SCRIPTS_DIR / "menu_interface_query.py").is_file():
                tasks["menu"] = ex.submit(
                    run_cmd,
                    [sys.executable, str(SCRIPTS_DIR / "menu_interface_query.py"), "--batch", ",".join(func_codes[:8])],
                    15,
                )

        if file_codes and SUB_MATRIX_SCRIPT.is_file():
            tasks["sub"] = ex.submit(
                run_cmd,
                [sys.executable, str(SUB_MATRIX_SCRIPT), "query"] + file_codes[:4],
                15,
            )

        # OpenViking 2~3 近义/切分词并行 find（对齐 engineering_notes 策略）
        ov_kws = list(dict.fromkeys(user_kws[:3] + ([clean_title[:12]] if clean_title else []) + title_chunks[:2]))[:3]
        if ov_kws and OPENVIKING_SCRIPT.is_file():
            tasks["openviking"] = ex.submit(run_openviking_batch, ov_kws)

        cbm_queries = pick_cbm_queries(title, user_syms)
        if cbm_queries:
            tasks["cbm"] = ex.submit(run_cbm_batch, cbm_queries)

        rg_patterns = list(dict.fromkeys(user_syms + func_codes[:4]))
        if rg_patterns and (shutil.which("rg") or args.deep_code):
            tasks["rg"] = ex.submit(run_rg_code, rg_patterns)

    # 汇总报告
    total_dt = time.perf_counter() - t_start
    lines = [
        f"# ba-to-dev 并发预研报告 · {req_id}",
        f"- **总耗时**: `{total_dt:.2f}s` | **Step1**: `{hit_tier}` (`{dt_local:.2f}s`)",
        f"- **本地文档**: `{local_path}`" if (local_path and not args.force) else f"- **平台骨架**: `{skel_path}`",
        f"- **自动识别信号**: 接口/功能号 `{func_codes or '无'}` | 文件编号 `{file_codes or '无'}`",
        f"- **关联需求与附件**: 关联需求 `{related_reqs or '无'}` | 附件链接 `{len(att_urls)} 个`",
        "",
    ]

    wiki_hits, dt_wiki = tasks["wiki"].result()
    lines.append(f"## 1. 常青知识库命中 (钩子 A, {dt_wiki:.2f}s)")
    if wiki_hits:
        for sc, rel, vf in wiki_hits:
            lines.append(f"- `{rel}` (匹配度 {sc}, `verified: {vf}`)")
    else:
        lines.append("- 未命中相关常青笔记")
    lines.append("")

    rc_dep, out_dep, err_dep, dt_dep = tasks["dep"].result()
    lines.append(f"## 2. 需求依赖反查 ({dt_dep:.2f}s)")
    lines.append("```text\n" + (out_dep[:1500] if out_dep else (err_dep or "无输出")) + "\n```\n")

    if "iface" in tasks:
        rc_i, out_i, err_i, dt_i = tasks["iface"].result()
        lines.append(f"## 3. 本地接口契约核对 ({dt_i:.2f}s)")
        lines.append((out_i[:2500] if out_i else f"未命中/错误: {err_i}") + "\n")

    if "menu" in tasks:
        rc_m, out_m, err_m, dt_m = tasks["menu"].result()
        lines.append(f"## 4. 前台菜单双向反查 ({dt_m:.2f}s)")
        lines.append("```text\n" + (out_m[:1500] if out_m else (err_m or "无命中")) + "\n```\n")

    if "sub" in tasks:
        rc_s, out_s, err_s, dt_s = tasks["sub"].result()
        lines.append(f"## 5. 文件订阅矩阵 ({dt_s:.2f}s)")
        lines.append("```text\n" + (out_s[:1500] if out_s else (err_s or "无命中")) + "\n```\n")

    if "openviking" in tasks:
        out_o, dt_o = tasks["openviking"].result()
        lines.append(f"## 6. OpenViking 业务规则并行检索 ({dt_o:.2f}s)")
        lines.append((out_o[:2400] if out_o else "- 无命中") + "\n")

    if "cbm" in tasks:
        cbm_res, dt_cbm = tasks["cbm"].result()
        lines.append(f"## 7. 代码知识图谱 CBM 首查 ({dt_cbm:.2f}s，查询 {len(cbm_queries)} 路)")
        if cbm_res:
            for sym, proj, matched, dt_r in cbm_res:
                lines.append(f"### `{sym}` @ `{proj}` ({dt_r:.2f}s)")
                lines.append("```text\n" + "\n".join(matched) + "\n```")
        else:
            lines.append("- 0 命中：换 §8 字典同族英文符号或定向 grep 兜底，勿直接判「无改造点」")
        lines.append("")

    if "rg" in tasks:
        rg_res, dt_rg = tasks["rg"].result()
        lines.append(f"## 8. 本地代码 ripgrep 初筛 ({dt_rg:.2f}s)")
        if rg_res:
            for repo_name, matched_lines, dt_r in rg_res:
                lines.append(f"### {repo_name} ({dt_r:.2f}s)")
                lines.append("```text\n" + "\n".join(matched_lines) + "\n```")
        else:
            lines.append("- 未命中")
        lines.append("")
    elif not shutil.which("rg"):
        lines.append("## 8. 本地代码 ripgrep 初筛\n- 本机无 `rg` 二进制，代码初筛由第 7 节 CBM 图谱首查承担（不再静默跳过）\n")

    report = "\n".join(lines)
    if args.out:
        out_path = Path(args.out)
        out_path.write_text(report, encoding="utf-8")
        print(f"OK: wrote {out_path} ({total_dt:.2f}s)")
    else:
        print(report)


if __name__ == "__main__":
    main()
