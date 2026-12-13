#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ba-to-dev 10x 提速并发预研引擎 (fast_prefetch.py)。

将 Step 1（本地检索 / 平台骨架）与 Step 2 第 1 波次（常青库 / 需求依赖 /
接口契约 / 菜单反查 / 订阅矩阵 / OpenViking / 本地代码 rg 初筛）
合并为单命令并发执行，消除 6~10 轮 LLM 工具往返与 30~120s CBM 盲搜阻塞。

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
]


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


def extract_signals(text: str, title: str):
    """从需求文本中提取接口号、文件编号、核心词。"""
    func_codes = sorted(set(re.findall(r"(?<!\d)(\d{5,7})(?!\d)", text)))
    # 过滤常见年份/日期前缀与员工号片段
    func_codes = [c for c in func_codes if not c.startswith(("2025", "2026", "2024")) and c != "125360"]
    file_codes = sorted(set(re.findall(r"\b([QA]\d{2}[A-Z]?\d{0,2})\b", text)))
    # 简单提取中文词组作为默认检索词
    clean_title = re.sub(r"^关于|需求$", "", title)
    return func_codes[:12], file_codes[:8], clean_title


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

    func_codes, file_codes, clean_title = extract_signals(doc_text, title)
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

        ov_kw = user_kws[0] if user_kws else (clean_title[:12] if clean_title else "")
        if ov_kw and OPENVIKING_SCRIPT.is_file():
            tasks["openviking"] = ex.submit(
                run_cmd,
                [sys.executable, str(OPENVIKING_SCRIPT), "find", ov_kw, "--limit", "5"],
                18,
                {"NO_PROXY": "csgl.gtht.com.cn,fintech.gtht.com.cn", "no_proxy": "csgl.gtht.com.cn,fintech.gtht.com.cn"},
            )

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
        rc_o, out_o, err_o, dt_o = tasks["openviking"].result()
        lines.append(f"## 6. OpenViking 业务规则 ({dt_o:.2f}s)")
        lines.append("```text\n" + (out_o[:1800] if out_o else (err_o or "无命中")) + "\n```\n")

    if "rg" in tasks:
        rg_res, dt_rg = tasks["rg"].result()
        lines.append(f"## 7. 本地代码 ripgrep 初筛 ({dt_rg:.2f}s)")
        if rg_res:
            for repo_name, matched_lines, dt_r in rg_res:
                lines.append(f"### {repo_name} ({dt_r:.2f}s)")
                lines.append("```text\n" + "\n".join(matched_lines) + "\n```")
        else:
            lines.append("- 未命中")
        lines.append("")

    report = "\n".join(lines)
    if args.out:
        out_path = Path(args.out)
        out_path.write_text(report, encoding="utf-8")
        print(f"OK: wrote {out_path} ({total_dt:.2f}s)")
    else:
        print(report)


if __name__ == "__main__":
    main()
