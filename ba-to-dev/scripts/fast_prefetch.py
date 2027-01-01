#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ba-to-dev 10x 提速并发预研引擎 (fast_prefetch.py)。

将 Step 1（本地检索 / 平台骨架）与 Step 2 第 1 波次（常青库 / 需求依赖 /
接口契约 / 菜单反查 / 订阅矩阵 / OpenViking / 代码图谱首查，装有 rg 时加做本地代码初筛）
合并为单命令并发执行，消除 6~10 轮 LLM 工具往返。

2026-12-23 提速修订：CBM 代码知识图谱升为第一波首查（英文符号精准查询实测
3~5.4s，旧结论「30~120s」仅适用于中文盲搜）；项目名以 list_projects 实测为准
（dys 注册名即 `dys`）。无 rg 时代码初筛由图谱首查承担，不再回退 shell grep 扫全仓。

用法:
    python3 fast_prefetch.py R2612110102
    python3 fast_prefetch.py R2612110102 --force --kw "追加,平仓" --sym "CheckMargin,t_order"
    python3 fast_prefetch.py R2612110102 --out /tmp/ba_prefetch_R2612110102.md
"""
import argparse
import datetime
import json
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
TIMING_LOG = Path.home() / ".workbuddy/skill-data/ba-to-dev/prefetch_timing.jsonl"


def append_timing(record):
    """每次预研自动追加一行耗时记录（替代手动 --profile 挂账，2026-12-27）。写失败静默忽略，不影响主流程。"""
    try:
        TIMING_LOG.parent.mkdir(parents=True, exist_ok=True)
        with TIMING_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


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


FM_REQ_RE = re.compile(r"^req_id:\s*['\"]?(R\d{10})", re.M)


def _own_req_ids(path: Path, head: str):
    """文档自身归属的需求号：文件名 R+10 位 + front matter req_id。"""
    ids = set(re.findall(r"R\d{10}", path.name))
    m = FM_REQ_RE.search(head)
    if m:
        ids.add(m.group(1))
    return ids


def search_local_demand(req_id: str):
    """L1/L2/L3 检索本地需求分析目录。

    返回 (path, tier, dt, ref_docs)。
    L3 正文兜底须区分「正主」与「引用方」（2026-12-27 修正）：正文含该号的文档，
    若其文件名/req_id 已归属其他需求号，则只是在相关链接/关联需求里引用了本号，
    严禁当作本需求文档复用；仅「无他号归属」的隐身文档才算疑似正主，且须核对标题。
    """
    t0 = time.perf_counter()
    if not DEMAND_DIR.is_dir():
        return None, "missing_dir", time.perf_counter() - t0, []

    all_mds = sorted(DEMAND_DIR.rglob("*.md"))
    for p in all_mds:
        if req_id in p.name:
            return p, "L1(文件名)", time.perf_counter() - t0, []

    for p in all_mds:
        head = p.read_text(encoding="utf-8", errors="ignore")[:800]
        m = FM_REQ_RE.search(head)
        if m and m.group(1) == req_id:
            return p, "L2(front-matter)", time.perf_counter() - t0, []

    owners, refs = [], []
    for p in all_mds:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if req_id not in txt:
            continue
        own = _own_req_ids(p, txt[:800])
        (refs if own and req_id not in own else owners).append(p)

    if owners:
        return owners[0], "L3(疑似正主·须核对标题)", time.perf_counter() - t0, refs
    if refs:
        return None, "miss(仅被他文引用)", time.perf_counter() - t0, refs
    return None, "miss", time.perf_counter() - t0, []


STAFF_ID_FALLBACK = {"125360"}  # 受理人工号兜底；正文「姓名-工号」会被动态识别


def _year_prefixes():
    """动态年份窗口（今年 -3 ~ +2），替代写死的 2024/2025/2026，跨年不失效。"""
    y = datetime.date.today().year
    return tuple(str(v) for v in range(y - 3, y + 3))


def _looks_like_date(code: str, years) -> bool:
    """6~7 位且以窗口年份开头（如 202701 / 2027011）视为日期片段；5 位保留（菜单业务代码如 20000）。"""
    return len(code) >= 6 and code.startswith(years)


def extract_signals(text: str, title: str, req_id: str = ""):
    """从需求文本中提取接口号、文件编号、关联需求号、附件信号、核心词。"""
    func_codes = sorted(set(re.findall(r"(?<!\d)(\d{5,7})(?!\d)", text)))
    # 过滤日期片段（动态年份窗口）与员工号（「吴进-125360」类姓名-工号 + 兜底集合）
    years = _year_prefixes()
    staff_ids = set(re.findall(r"[\u4e00-\u9fa5]{2,4}-(\d{5,7})(?!\d)", text)) | STAFF_ID_FALLBACK
    func_codes = [c for c in func_codes if c not in staff_ids and not _looks_like_date(c, years)]
    # 覆盖 Q/A（回流/下发）、C（清算下场 C25/C26/C27）、S（参数下发 S05/S24）、P（参数文件 P32）、
    # T/L（P0#9 示例 T13/L28，2026-12-27 补齐，原正则漏识别导致永不自动核对）
    file_codes = sorted(set(re.findall(r"(?<![A-Za-z0-9])([QACSPTL]\d{2}[A-Z]?\d{0,2})(?![A-Za-z0-9])", text)))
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


def _rg_bin():
    """定位 ripgrep（PATH 或 Homebrew 常见路径）；未安装返回 None。"""
    return shutil.which("rg") or next(
        (p for p in ("/opt/homebrew/bin/rg", "/usr/local/bin/rg") if os.path.isfile(p)),
        None,
    )


def run_rg_code(patterns):
    """仅在本机装有 ripgrep 时并发初筛本地代码仓。

    2026-12-27 清理：删除「无 rg → shell grep -r 扫全仓」回退与 --deep-code 开关——
    该路径即 R2612040089 实测的 48s 慢路径；无 rg 时代码域由图谱首查承担，
    0 查询时报告会显式告警并给出 graph_fast gbk-grep 定向命令。
    """
    rg_bin = _rg_bin()
    if not patterns or not rg_bin:
        return [], 0.0
    t0 = time.perf_counter()
    pattern = "|".join(re.escape(p) for p in patterns[:6] if p)
    if not pattern:
        return [], 0.0

    results = []

    def _scan_one(name, repo_path):
        if not repo_path.is_dir():
            return None
        cmd = [
            rg_bin, "-n", "--no-heading", "--max-count", "3",
            "--max-filesize", "2M", "-g", "!.svn/**", "-g", "!.git/**",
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


def run_drift_check(req_id, local_path):
    """LOCAL_REUSE 可选：拉平台骨架到 /tmp，用 validate 同口径指纹比对本地一二章。只报告，绝不写本地文档。"""
    try:
        sys.path.insert(0, str(SCRIPTS_DIR))
        from validate_ba_md import source_chapters_fingerprint  # noqa: PLC0415
    except Exception as e:  # pragma: no cover
        return f"- ⚠️ 漂移比对不可用：{e}"
    skel = Path(f"/tmp/ba_drift_{req_id}.md")
    skel.unlink(missing_ok=True)
    rc, out, err, dt = run_cmd(
        [sys.executable, str(SCRIPTS_DIR / "extract_demand.py"), req_id, "--online", "--out", str(skel)],
        timeout=30,
        env_extra={"NO_PROXY": "fintech.gtht.com.cn", "no_proxy": "fintech.gtht.com.cn"},
    )
    if rc in (3, 4):
        why = "平台未返回需求描述正文" if rc == 3 else "平台不可达/鉴权失败"
        return f"- ⚠️ **平台原文漂移比对失败**：{why}（rc={rc}），无法比对；本地文档未动"
    if not skel.is_file():
        return f"- ⚠️ **平台原文漂移比对失败**（rc={rc}，{(err or out)[:80]}），本地文档未动"
    skel_text = skel.read_text(encoding="utf-8", errors="ignore")
    if "未获取到平台描述正文" in skel_text:
        return f"- ⚠️ **平台原文漂移比对失败**：平台未返回描述正文（鉴权/网络/缓存缺失），无法比对；本地文档未动（骨架 `{skel}`）"
    h_local, _ = source_chapters_fingerprint(local_path.read_text(encoding="utf-8", errors="ignore"))
    # 平台侧指纹直接取 extract_demand.py 写入骨架 front matter 的 source_hash（与 R11 同口径），
    # 骨架无「三、技术实现」锚点，不能再走 source_chapters_fingerprint
    m_h = re.search(r"^source_hash:\s*([0-9a-fA-F]{64})\s*$", skel_text, re.M)
    h_plat = m_h.group(1).lower() if m_h else None
    if not h_local or not h_plat:
        return f"- ⚠️ **平台原文漂移比对**：未能定位一二章（本地 {bool(h_local)} / 平台 {bool(h_plat)}），平台骨架 `{skel}`"
    if h_local == h_plat:
        return f"- ✅ **平台原文无漂移**（一二章指纹一致 `{h_local[:12]}…`，{dt:.1f}s）"
    return (f"- 🔴 **平台原文已漂移**：本地 `{h_local[:12]}…` ≠ 平台 `{h_plat[:12]}…`——"
            f"平台骨架已存 `{skel}` 供 diff；建议用户确认后走 `--force` 覆盖一二章（本次未动本地文档）")


def main():
    ap = argparse.ArgumentParser(description="ba-to-dev 10x 提速并发预研脚本")
    ap.add_argument("req_id", help="需求编号，如 R2612110102")
    ap.add_argument("--force", action="store_true", help="强制从平台拉取最新骨架")
    ap.add_argument("--kw", default="", help="逗号分隔的业务关键词，如 融资,平仓")
    ap.add_argument("--sym", default="", help="逗号分隔的代码符号/表名，如 t_order,GetMarginRate")
    ap.add_argument("--drift-check", action="store_true",
                    help="本地命中时额外拉平台骨架到 /tmp，比对一二章指纹（只报告不覆盖）")
    ap.add_argument("--json", action="store_true", help="输出结构化 JSON（含信号/耗时/代码域状态/完整 Markdown 报告）")
    ap.add_argument("--out", default="", help="输出报告路径（默认打印到 stdout）")
    args = ap.parse_args()

    t_start = time.perf_counter()
    req_id = args.req_id.strip().upper()
    if not re.match(r"^R\d{10}$", req_id):
        print(f"[ERR] 需求编号格式须为 R+10位数字，收到: {req_id}", file=sys.stderr)
        sys.exit(2)

    # Step 1: 本地检索 或 平台骨架拉取
    local_path, hit_tier, dt_local, ref_docs = search_local_demand(req_id)
    skel_path = None
    doc_text = ""
    title = ""

    if local_path and not args.force:
        doc_text = local_path.read_text(encoding="utf-8", errors="ignore")
        m_h1 = re.search(r"^#\s+(.+)$", doc_text, re.M)
        title = m_h1.group(1).strip() if m_h1 else local_path.stem
    else:
        skel_path = Path(f"/tmp/ba_skel_{req_id}.md")
        skel_path.unlink(missing_ok=True)  # 防误读上一轮残留骨架（2026-12-27）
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
        if rc == 0 and skel_path.is_file():
            doc_text = skel_path.read_text(encoding="utf-8", errors="ignore")
            m_h1 = re.search(r"^#\s+(.+)$", doc_text, re.M)
            title = m_h1.group(1).strip() if m_h1 else req_id
        else:
            reason = {3: "平台未返回需求描述正文", 4: "平台不可达/鉴权失败/无需求数据",
                      124: "平台拉取超时"}.get(rc, "平台骨架拉取失败")
            print(f"[ERR] {reason} (rc={rc}): {(err or out)[-300:]}", file=sys.stderr)
            if local_path:
                print(f"[ERR] 本地文档未动：{local_path}——严禁在平台恢复前覆盖其一二章", file=sys.stderr)
            else:
                print("[ERR] 请恢复平台连通后重跑，或让用户粘贴需求原文走 GENERATE_DOC", file=sys.stderr)
            sys.exit(rc if rc in (3, 4) else 1)

    func_codes, file_codes, related_reqs, att_urls, clean_title = extract_signals(doc_text, title, req_id)
    drift_note = run_drift_check(req_id, local_path) if (args.drift_check and local_path and not args.force) else ""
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
        if rg_patterns and _rg_bin():
            tasks["rg"] = ex.submit(run_rg_code, rg_patterns)

    # 汇总报告
    total_dt = time.perf_counter() - t_start
    lines = [
        f"# ba-to-dev 并发预研报告 · {req_id}",
        f"- **总耗时**: `{total_dt:.2f}s` | **Step1**: `{hit_tier}` (`{dt_local:.2f}s`)",
        f"- **本地文档**: `{local_path}`" if (local_path and not args.force) else f"- **平台骨架**: `{skel_path}`",
        f"- **自动识别信号**: 接口/功能号 `{func_codes or '无'}` | 文件编号 `{file_codes or '无'}`",
        f"- **关联需求与附件**: 关联需求 `{related_reqs or '无'}` | 附件链接 `{len(att_urls)} 个`",
    ]
    if local_path and not args.force and hit_tier.startswith("L3"):
        lines.append(
            "- ⚠️ **L3 疑似正主**：该文档文件名与 req_id 均无需求号，仅正文含本号——"
            "复用前须核对其 H1 标题与平台标题一致，不一致则按 GENERATE_DOC 走 `--force` 重建"
        )
    if ref_docs:
        lines.append(
            f"- **被以下 {len(ref_docs)} 份文档引用（非本需求正主，可作关联需求线索）**: "
            + "、".join(f"`{p.name}`" for p in ref_docs[:6])
        )
    if drift_note:
        lines.append(drift_note)
    # 空骨架护栏（2026-12-27）：extract_demand 在平台不可达时仍会生成「无正文」骨架且提示成功，
    # --force 路径若据此覆盖一二章会把本地原文清空 —— 必须显式拦截
    if skel_path and "未获取到平台描述正文" in doc_text:
        lines.append("- 🔴 **平台未返回需求正文（鉴权/网络/缓存缺失）**：骨架一二章为空，"
                     "**严禁用该骨架覆盖本地一二章**；请恢复平台连通后重跑，或请用户粘贴原文走 GENERATE_DOC")
    lines.append("")

    wiki_hits, dt_wiki = tasks["wiki"].result()
    timings = {"local": round(dt_local, 3), "wiki": round(dt_wiki, 3)}
    lines.append(f"## 1. 常青知识库命中 (钩子 A, {dt_wiki:.2f}s)")
    if wiki_hits:
        for sc, rel, vf in wiki_hits:
            lines.append(f"- `{rel}` (匹配度 {sc}, `verified: {vf}`)")
    else:
        lines.append("- 未命中相关常青笔记")
    lines.append("")

    rc_dep, out_dep, err_dep, dt_dep = tasks["dep"].result()
    timings["dep"] = round(dt_dep, 3)
    lines.append(f"## 2. 需求依赖反查 ({dt_dep:.2f}s)")
    lines.append("```text\n" + (out_dep[:1500] if out_dep else (err_dep or "无输出")) + "\n```\n")

    if "iface" in tasks:
        rc_i, out_i, err_i, dt_i = tasks["iface"].result()
        timings["iface"] = round(dt_i, 3)
        lines.append(f"## 3. 本地接口契约核对 ({dt_i:.2f}s)")
        lines.append((out_i[:2500] if out_i else f"未命中/错误: {err_i}") + "\n")

    if "menu" in tasks:
        rc_m, out_m, err_m, dt_m = tasks["menu"].result()
        timings["menu"] = round(dt_m, 3)
        lines.append(f"## 4. 前台菜单双向反查 ({dt_m:.2f}s)")
        lines.append("```text\n" + (out_m[:1500] if out_m else (err_m or "无命中")) + "\n```\n")

    if "sub" in tasks:
        rc_s, out_s, err_s, dt_s = tasks["sub"].result()
        timings["sub"] = round(dt_s, 3)
        lines.append(f"## 5. 文件订阅矩阵 ({dt_s:.2f}s)")
        lines.append("```text\n" + (out_s[:1500] if out_s else (err_s or "无命中")) + "\n```\n")

    if "openviking" in tasks:
        out_o, dt_o = tasks["openviking"].result()
        timings["openviking"] = round(dt_o, 3)
        lines.append(f"## 6. OpenViking 业务规则并行检索 ({dt_o:.2f}s)")
        lines.append((out_o[:2400] if out_o else "- 无命中") + "\n")

    if "cbm" in tasks:
        cbm_res, dt_cbm = tasks["cbm"].result()
        timings["cbm"] = round(dt_cbm, 3)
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
        timings["rg"] = round(dt_rg, 3)
        lines.append(f"## 8. 本地代码 ripgrep 初筛 ({dt_rg:.2f}s)")
        if rg_res:
            for repo_name, matched_lines, dt_r in rg_res:
                lines.append(f"### {repo_name} ({dt_r:.2f}s)")
                lines.append("```text\n" + "\n".join(matched_lines) + "\n```")
        else:
            lines.append("- 未命中")
        lines.append("")
    elif not _rg_bin() and cbm_queries:
        lines.append("## 8. 本地代码 ripgrep 初筛\n- 本机无 `rg` 二进制，代码初筛由第 7 节 CBM 图谱首查承担（不再静默跳过）\n")

    # 代码域 0 查询显式告警（2026-12-27）：标题未命中 §8 字典且无 --sym、又无 rg 时，
    # 代码域实际一条都没查，严禁被误读为「已检索无命中」
    if not cbm_queries and "rg" not in tasks:
        hint_syms = ",".join(func_codes[:4]) if func_codes else "英文符号,表名"
        lines.append(
            "## 7. ⚠️ 代码域本轮 0 查询（未检索 ≠ 无命中）\n"
            "- 标题未命中 `graph_lookup.md` §8 预映射字典且未提供 `--sym`，CBM 未发起任何查询；"
            + ("本机无 `rg`，ripgrep 初筛亦未执行\n" if not _rg_bin() else "ripgrep 初筛无可用检索词\n")
            + "- **严禁据此判「无改造点 / 无图谱」**：补 `--sym` 重跑，或定向检索：\n"
            "  - `python3 ~/.workbuddy/skills/_shared/graph_fast.py search --project all <英文符号>`\n"
            "  - 功能号/字段类：`python3 ~/.workbuddy/skills/_shared/graph_fast.py gbk-grep --project <jzjy|dys|jzqs|grc|cszx> <检索词>`"
            f"（候选：`{hint_syms}`）\n"
        )

    report = "\n".join(lines)
    timings["total"] = round(time.perf_counter() - t_start, 3)
    code_status = "not_queried" if (not cbm_queries and "rg" not in tasks) else "queried"
    record = {
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "req_id": req_id,
        "hit_tier": hit_tier,
        "force": bool(args.force),
        "code_domain": code_status,
        "empty_skeleton": bool(skel_path and "未获取到平台描述正文" in doc_text),
        "timings": timings,
        "slowest": max(((k, v) for k, v in timings.items() if k != "total"), key=lambda kv: kv[1], default=(None, 0))[0],
    }
    append_timing(record)

    if args.json:
        payload = dict(record)
        payload.update({
            "local_path": str(local_path) if (local_path and not args.force) else None,
            "skeleton_path": str(skel_path) if skel_path else None,
            "ref_docs": [str(p) for p in ref_docs],
            "signals": {"func_codes": func_codes, "file_codes": file_codes,
                        "related_reqs": related_reqs, "attachments": att_urls},
            "drift": drift_note or None,
            "report_markdown": report,
        })
        out = json.dumps(payload, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).write_text(out, encoding="utf-8")
            print(f"OK: wrote {args.out} ({total_dt:.2f}s)")
        else:
            print(out)
        return
    if args.out:
        out_path = Path(args.out)
        out_path.write_text(report, encoding="utf-8")
        print(f"OK: wrote {out_path} ({total_dt:.2f}s)")
    else:
        print(report)


if __name__ == "__main__":
    main()
