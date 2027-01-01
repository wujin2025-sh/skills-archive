#!/usr/bin/env python3
"""Automated quality gate validator for ba-knowledge-detail outputs (ba-*.md).

Checks:
  - Front matter completeness, verified date, confidence/staleness enum, code_anchor hygiene
  - Taxonomy tag whitelist (loaded from references/taxonomy.json)
  - Zero local wikilinks ([[) and zero local vault paths
  - Zero source-code implementation details (.cpp/.h/line numbers/internal dirs)
  - Zero internal retrieval tool names & graph metadata leaks
  - Chapter skeleton (Chapters 1-5 + Appendix 3) & no retrieval-method column in Appendix 3
  - Warnings for hollow references ("详见", "不在此复述") and missing taxonomy tags

Usage:
  python3 validate_ba_knowledge.py <file.md> [<file2.md> ...]
  python3 validate_ba_knowledge.py --all --vault "/Volumes/Macintosh HD_Data/obsidian"

Exit codes:
  0 = all files passed (0 errors; warnings allowed)
  1 = one or more files have errors
  2 = invalid arguments / file not found
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
TAXONOMY_JSON = SCRIPT_DIR.parent / "references" / "taxonomy.json"

REQUIRED_FM_FIELDS = (
    "created",
    "updated",
    "tags",
    "verified",
    "confidence",
    "code_anchor",
    "staleness",
    "来源需求",
)
VALID_CONFIDENCE = {"verified", "inherited", "draft"}
VALID_STALENESS = {"fresh", "stale", "unknown"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

LOCAL_PATH_PATTERNS = (
    r"100_Projects/",
    r"200_Knowledge/",
    r"000_Inbox/",
    r"300_Resources/",
    r"/Volumes/Macintosh",
)

SOURCE_FILE_RE = re.compile(r"(?<![A-Za-z0-9_])[\w-]+\.(?:cpp|cc|cxx|hpp|h|java|py|go)(?![A-Za-z0-9_])", re.IGNORECASE)
SOURCE_DIR_RE = re.compile(r"(?:biz_impl|lbm_stk|lbm_sett|lbm_periphery)/", re.IGNORECASE)
SOURCE_LINE_RE = re.compile(r"(?<![A-Za-z0-9_])L\d{2,}(?:-\d{2,})?(?![A-Za-z0-9_])")
CPP_SCOPE_RE = re.compile(r"[A-Za-z_]\w*::[A-Za-z_]\w*")

TOOL_LEAK_RE = re.compile(
    r"(?:codebase-memory(?:-mcp)?|OpenDeepWiki|fwzl-mcp|OpenViking|Obsidian\s*MCP|"
    r"obsidian\s*直读|工作区直读|indexed_at|parse_partial|no_recorded_issue|"
    r"search_graph|trace_path|check_index_coverage|\bfwzl\b)",
    re.IGNORECASE,
)

HOLLOW_REF_RE = re.compile(r"(?:详见[^\n。；;]{0,20}(?:笔记|文档)|(?<!原始分析)不在此复述(?!全文))")

CHAPTER_PATTERNS = [
    ("一、业务详细知识", re.compile(r"^#{1,6}\s+\*{0,2}一、", re.M)),
    ("二、参数设置", re.compile(r"^#{1,6}\s+\*{0,2}二、", re.M)),
    ("三、整体业务流程", re.compile(r"^#{1,6}\s+\*{0,2}三、", re.M)),
    ("四、子业务", re.compile(r"^#{1,6}\s+\*{0,2}四、", re.M)),
    ("五、系统间接口", re.compile(r"^#{1,6}\s+\*{0,2}五、", re.M)),
    ("附录三：参考来源", re.compile(r"^#{1,6}\s+\*{0,2}附录三", re.M)),
]


def load_valid_taxonomy() -> set[str]:
    if not TAXONOMY_JSON.is_file():
        raise FileNotFoundError(f"taxonomy.json not found: {TAXONOMY_JSON}")
    data = json.loads(TAXONOMY_JSON.read_text(encoding="utf-8"))
    valid = set()
    for cat, subs in data.get("taxonomy", {}).items():
        for sub in subs:
            valid.add(f"{cat}/{sub}")
    return valid


def parse_front_matter(text: str) -> Tuple[Dict[str, str], List[str], int]:
    """Return (field_map, tags_list, body_start_line_index_1based)."""
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return {}, [], 1
    end = text.find("\n---", 3)
    if end == -1:
        return {}, [], 1
    block = text[4:end]
    body_start_line = text[: end + 4].count("\n") + 1

    fields: Dict[str, str] = {}
    lines = block.splitlines()
    for line in lines:
        m = re.match(r"^([^:\s][^:]*):\s*(.*)$", line)
        if m:
            fields[m.group(1).strip()] = m.group(2).strip()

    tags: List[str] = []
    raw_tags = fields.get("tags", "")
    if raw_tags.startswith("[") and raw_tags.endswith("]"):
        tags = [t.strip().strip("'\"") for t in raw_tags[1:-1].split(",") if t.strip()]
    elif raw_tags:
        tags = [raw_tags.strip("'\"")]
    else:
        in_tags = False
        for line in lines:
            if re.match(r"^tags:\s*$", line):
                in_tags = True
                continue
            if in_tags:
                m = re.match(r"^\s*-\s+(.+)$", line)
                if m:
                    tags.append(m.group(1).strip().strip("'\""))
                elif line.strip():
                    in_tags = False

    return fields, tags, body_start_line


def validate_file(path: Path, valid_taxonomy: set[str]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    fields, tags, body_start = parse_front_matter(text)

    # 1. Front matter checks
    if not fields:
        errors.append("[FM-MISSING] 缺少有效 YAML front matter")
    else:
        missing = [k for k in REQUIRED_FM_FIELDS if k not in fields]
        if missing:
            errors.append(f"[FM-MISSING] 缺少必填字段: {', '.join(missing)}")

        verified = fields.get("verified", "").strip("'\"")
        if verified and verified.lower() != "null" and not DATE_RE.match(verified):
            errors.append(f"[FM-VERIFIED] verified 应为 YYYY-MM-DD 或 null，当前为: {verified}")

        confidence = fields.get("confidence", "").strip("'\"")
        if confidence and confidence not in VALID_CONFIDENCE:
            errors.append(f"[FM-CONFIDENCE] confidence 非法: {confidence}（允许: verified/inherited/draft）")

        staleness = fields.get("staleness", "").strip("'\"")
        if staleness and staleness not in VALID_STALENESS:
            errors.append(f"[FM-STALENESS] staleness 非法: {staleness}（允许: fresh/stale/unknown）")

        code_anchor = fields.get("code_anchor", "").strip("'\"")
        if code_anchor:
            if SOURCE_FILE_RE.search(code_anchor) or CPP_SCOPE_RE.search(code_anchor) or SOURCE_LINE_RE.search(code_anchor):
                errors.append(f"[FM-CODE-ANCHOR] code_anchor 含源码细节（违反 v2.5.2）: {code_anchor[:80]}")
            if not re.search(r"\d{4}-\d{2}-\d{2}", code_anchor):
                warnings.append("[FM-CODE-ANCHOR] code_anchor 建议包含 YYYY-MM-DD 核验日期")

        # Taxonomy tags
        hierarchical = [t for t in tags if "/" in t]
        for ht in hierarchical:
            if ht not in valid_taxonomy:
                errors.append(f"[TAXONOMY] 非法层级标签: {ht}（不在 taxonomy.json 26 条白名单内）")
        if not hierarchical:
            warnings.append("[NO-TAXONOMY-TAG] tags 中未包含 一级大类/二级业务 层级标签")

    # 2. Line-by-line hygiene checks (body + front matter)
    in_fence = False
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence

        if "[[" in line:
            errors.append(f"[WIKILINK] L{idx} 存在本地双链: {stripped[:80]}")

        for pat in LOCAL_PATH_PATTERNS:
            if re.search(pat, line):
                errors.append(f"[LOCAL-PATH] L{idx} 存在本地路径 ({pat}): {stripped[:80]}")
                break

        if SOURCE_FILE_RE.search(line) or SOURCE_DIR_RE.search(line) or CPP_SCOPE_RE.search(line):
            errors.append(f"[SOURCE-CODE] L{idx} 存在源码文件/目录/符号细节（v2.5.4）: {stripped[:80]}")
        elif SOURCE_LINE_RE.search(line):
            errors.append(f"[SOURCE-CODE] L{idx} 存在疑似源码行号（v2.5.4）: {stripped[:80]}")

        m_tool = TOOL_LEAK_RE.search(line)
        if m_tool:
            errors.append(f"[TOOL-LEAK] L{idx} 存在内部工具/图谱术语 ({m_tool.group(0)}): {stripped[:80]}")

        if idx >= body_start and not in_fence and HOLLOW_REF_RE.search(line):
            warnings.append(f"[EMPTY-REF] L{idx} 疑似空壳引用: {stripped[:80]}")

    # 3. Skeleton & Appendix 3 column check
    for name, pat in CHAPTER_PATTERNS:
        if not pat.search(text):
            errors.append(f"[SKELETON] 缺少必需章节: {name}")

    app3_match = re.search(r"^#{1,6}\s+\*{0,2}附录三", text, re.M)
    if app3_match:
        app3_text = text[app3_match.start() :]
        # Stop before trailing changelog section if present
        changelog_match = re.search(r"^#{1,3}\s+变更记录", app3_text, re.M)
        if changelog_match:
            app3_text = app3_text[: changelog_match.start()]
        app3_lines = app3_text.splitlines()
        for i in range(len(app3_lines) - 1):
            hdr = app3_lines[i].strip()
            sep = app3_lines[i + 1].strip()
            if hdr.startswith("|") and sep.startswith("|") and re.match(r"^\|[\s:\-|]+\|$", sep):
                if re.search(r"(?:检索方式|获取方式)", hdr):
                    errors.append(f"[APPENDIX-COL] 附录三表头禁止包含「检索方式/获取方式」列: {hdr[:80]}")

    # 4. H1 vs filename check (warn)
    h1_match = re.search(r"^#\s+(.+)$", text, re.M)
    if h1_match:
        h1 = h1_match.group(1).strip()
        stem = path.stem
        expected = stem[3:] if stem.startswith("ba-") else stem
        if h1 != stem and h1 != expected:
            warnings.append(f"[H1-MISMATCH] H1「{h1}」与文件名「{stem}」不一致")

    # 5. Overview 6-element gate (v2.9.3) & Diagram quality gates (v2.9.2)
    ov_match = re.search(r"^## 🗺️ 一图速览\n(.*?)(?=^#{1,4}\s|\Z)", text, re.M | re.S)
    if not ov_match:
        errors.append("[OVERVIEW-6ELEM] 缺少标准标题 `## 🗺️ 一图速览`")
    else:
        ov_body = ov_match.group(1)
        ov_missing = []
        if not re.search(r"!\[[^\]]*\]\(png/[^)]+-drawio\.svg\)", ov_body):
            ov_missing.append("Draw.io 全景 SVG")
        if "> [!abstract]- 结构化语义摘要（供检索）" not in ov_body:
            ov_missing.append("`> [!abstract]- 结构化语义摘要（供检索）`")
        if not re.search(r"(?m)^> 一屏看清", ov_body):
            ov_missing.append("`> 一屏看清……` 导读")
        if "| 全景板块 | 图中要点 | 深入章节 |" not in ov_body:
            ov_missing.append("`| 全景板块 | 图中要点 | 深入章节 |` 速查表")
        if not re.search(r"(?m)^---\s*$", ov_body):
            ov_missing.append("`---` 分隔线")
        if "```mermaid" in ov_body:
            ov_missing.append("段内存在冗余 Mermaid 代码块（须移除）")
        if ov_missing:
            errors.append("[OVERVIEW-6ELEM] 一图速览六要素不全/不合规: " + "；".join(ov_missing))

    changelog_pos = re.search(r"^#{1,3}\s+变更记录", text, re.M)
    body_no_cl = text[: changelog_pos.start()] if changelog_pos else text
    if re.search(r"<details\b", body_no_cl, re.I):
        errors.append("[DIAGRAM-DETAILS] 正文存在 HTML <details> 标签，须改用原生折叠 Callout `> [!abstract]-`")

    for m_img in re.finditer(r"!\[[^\]]*\]\((png/[^)]+\.(?:svg|png))\)", text):
        rel_img = m_img.group(1)
        after = text[m_img.end() : m_img.end() + 180]
        if "[!abstract]-" not in after:
            warnings.append(f"[DIAGRAM-NO-CALLOUT] 外置图 {rel_img} 缺少紧随其后的 `> [!abstract]-` 语义摘要")
        img_path = path.parent / rel_img
        if img_path.suffix.lower() == ".svg" and img_path.is_file():
            svg_head = img_path.read_text(encoding="utf-8", errors="ignore")[:800]
            mv = re.search(r'viewBox="([^"]+)"', svg_head)
            if mv:
                parts = mv.group(1).split()
                if len(parts) == 4:
                    w, h = float(parts[2]), float(parts[3])
                    ratio = w / h if h else 0.0
                    if ratio < 1.20 or ratio > 1.85 or h < 340:
                        warnings.append(
                            f"[DIAGRAM-RATIO] {rel_img} 尺寸 {int(w)}x{int(h)} ({ratio:.2f}:1) 超出最佳区间 1.20:1~1.85:1 或高<340px"
                        )
            drawio_path = img_path.with_suffix(".drawio")
            if drawio_path.is_file():
                dxml = drawio_path.read_text(encoding="utf-8", errors="ignore")
                non_r0 = sum(
                    1
                    for tag in re.findall(r"<mxCell\b[^>]*>", dxml)
                    if 'edge="1"' in tag and "rounded=0" not in tag
                )
                if non_r0:
                    warnings.append(f"[DIAGRAM-ROUNDED] {drawio_path.name} 有 {non_r0} 条边缺失 rounded=0（非严格直角横平竖直）")

    for m_mmd in re.finditer(r"```mermaid\s*\n(.*?)```", text, re.S):
        block = m_mmd.group(1)
        line_no = text[: m_mmd.start()].count("\n") + 1
        if re.search(r"^\s*flowchart\s+LR\b", block, re.M):
            edges = len(re.findall(r"-->|-.->|==>", block))
            if edges >= 5:
                warnings.append(
                    f"[DIAGRAM-LR-FLAT] L{line_no} 内联 flowchart LR 含 {edges} 条边（易渲染为扁宽细条），建议改 Draw.io 双排正交 SVG"
                )
        if re.search(r"^\s*flowchart\b", block, re.M):
            if re.search(r"(?:-->|-.->|==>)\s*\|[^|\n]*(?:退回|驳回|打回)[^|\n]*\|", block):
                warnings.append(
                    f"[DIAGRAM-BACK-EDGE] L{line_no} 内联流程图含退回/驳回反向连线（v2.9.8 建议改 Draw.io 外置图）"
                )
            rows = re.findall(r"subgraph\s+ROW\w*.*?\n(.*?)\n\s*end", block, re.S)
            if len(rows) >= 2:
                single_rows = [
                    idx_r + 1
                    for idx_r, rbody in enumerate(rows)
                    if len(set(re.findall(r"\b([A-Za-z][A-Za-z0-9_]*)\s*[\[\(\{]", rbody))) == 1
                ]
                if single_rows:
                    warnings.append(
                        f"[DIAGRAM-SINGLE-ROW] L{line_no} 多行分带 Mermaid 第 {single_rows} 行仅含 1 个节点，建议合并行或改 Draw.io"
                    )

    # 5b. Appendix 1/2 duplicate inline Mermaid check (v2.9.9)
    m_app12 = re.search(r"^(#{2,3}\s+附录一[：:].*?)(?=^#{2,3}\s+附录三|\Z)", text, re.M | re.S)
    if m_app12 and "```mermaid" in m_app12.group(1):
        warnings.append("[APPENDIX-DUP-DIAGRAM] 附录一/二存在内联 Mermaid 图，若正文已有图请改为一句回指不重复画图")

    # 6. Additional blind-spot checks (v2.9.5)
    # 6a. Duplicate req IDs in front matter 来源需求
    fm_src = re.search(r"^来源需求:\s*\[([^\]]*)\]", text, re.M)
    if fm_src:
        reqs = [r.strip() for r in fm_src.group(1).split(",") if r.strip()]
        seen_r = set()
        dup_r = []
        for r in reqs:
            if r in seen_r and r not in dup_r:
                dup_r.append(r)
            seen_r.add(r)
        if dup_r:
            warnings.append(f"[REQ-DUP] 来源需求存在重复项: {', '.join(dup_r)}")

    # 6b. Missing changelog section (accepts ## 变更记录 or ##/### 附录X：变更记录)
    if not re.search(r"^#{1,3}\s+(?:附录[一二三四五六七八九十]+[:：]\s*)?变更记录\b", text, re.M):
        warnings.append("[NO-CHANGELOG] 缺少 `## 变更记录` 章节")

    # 6c. INT-xxx strict ascending & dedup inside table first column
    int_ids = []
    in_code = False
    for line in body_no_cl.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m_int = re.match(r"^\|\s*`?(INT-(\d+))`?\s*\|", line.strip())
        if m_int:
            int_ids.append((m_int.group(1), int(m_int.group(2))))
    if int_ids:
        seen_i = set()
        dup_i = []
        for lbl, num in int_ids:
            if lbl in seen_i and lbl not in dup_i:
                dup_i.append(lbl)
            seen_i.add(lbl)
        if dup_i:
            warnings.append(f"[INT-ORDER] 接口总览存在重复编号: {', '.join(dup_i)}")
        # Check ascending only within contiguous blocks (ignore reset if another table starts)
        prev_num = -1
        disorder = []
        for lbl, num in int_ids:
            if prev_num != -1 and num < prev_num:
                disorder.append(lbl)
            prev_num = num
        if disorder:
            warnings.append(f"[INT-ORDER] 接口编号未严格升序（逆序项: {', '.join(disorder[:5])}）")

    # 6d. Markdown table column count alignment (skip code fences & escaped pipes)
    in_code = False
    lines_all = text.splitlines()
    i = 0
    while i < len(lines_all) - 1:
        s = lines_all[i].strip()
        if s.startswith("```"):
            in_code = not in_code
            i += 1
            continue
        if not in_code and s.startswith("|") and s.endswith("|"):
            nxt = lines_all[i + 1].strip()
            if nxt.startswith("|") and nxt.endswith("|") and re.match(r"^\|[\s:\-|]+\|$", nxt):
                hdr_cols = len(re.split(r"(?<!\\)\|", s.strip("|")))
                sep_cols = len(re.split(r"(?<!\\)\|", nxt.strip("|")))
                if hdr_cols != sep_cols:
                    warnings.append(f"[TABLE-COL] L{i+1} 表头({hdr_cols}列)与分隔行({sep_cols}列)不一致")
                j = i + 2
                while j < len(lines_all):
                    rs = lines_all[j].strip()
                    if not (rs.startswith("|") and rs.endswith("|")):
                        break
                    rcols = len(re.split(r"(?<!\\)\|", rs.strip("|")))
                    if rcols != hdr_cols:
                        warnings.append(f"[TABLE-COL] L{j+1} 表格行({rcols}列)与表头({hdr_cols}列)不一致")
                    j += 1
                i = j
                continue
        i += 1

    # 6e. Overview table 深入章节 dead-ref check
    if ov_match:
        heading_nums = set(re.findall(r"(?m)^#{1,6}\s+\*{0,2}(\d+\.\d+)\b", text))
        ov_body = ov_match.group(1)
        dead_refs = []
        for row_m in re.finditer(r"(?m)^\|[^|]+\|[^|]+\|([^|]+)\|", ov_body):
            cell = row_m.group(1).strip()
            if cell in ("深入章节", ":---", "---"):
                continue
            for num in re.findall(r"\b(\d+\.\d+)\b", cell):
                if num not in heading_nums and num not in dead_refs:
                    dead_refs.append(num)
        if dead_refs:
            warnings.append(f"[OVERVIEW-DEADREF] 一图速览「深入章节」未命中正文标题: {', '.join(dead_refs)}")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ba-knowledge-detail output markdown files.")
    parser.add_argument("files", nargs="*", help="Target markdown file paths")
    parser.add_argument("--all", action="store_true", help="Validate all ba-*.md under <vault>/200_Knowledge")
    parser.add_argument("--vault", default="/Volumes/Macintosh HD_Data/obsidian", help="Obsidian vault root")
    parser.add_argument("--quiet", action="store_true", help="Only print failing files")
    parser.add_argument("--no-render", action="store_true",
                        help="Skip real-render check of inline Mermaid flowcharts (headless Chrome)")
    args = parser.parse_args()

    targets: List[Path] = []
    if args.all:
        root = Path(args.vault) / "200_Knowledge"
        if not root.is_dir():
            print(f"ERROR: vault 200_Knowledge not found: {root}", file=sys.stderr)
            return 2
        targets = sorted(root.rglob("ba-*.md"))
    else:
        for f in args.files:
            p = Path(f)
            if not p.is_file():
                print(f"ERROR: file not found: {p}", file=sys.stderr)
                return 2
            targets.append(p)

    if not targets:
        parser.print_help()
        return 2

    valid_taxonomy = load_valid_taxonomy()

    # Real-render reading-band check (v2.9.6): source of truth for too tall / too flat / tiny text
    render_warns: Dict[str, List[str]] = {}
    if not args.no_render:
        try:
            sys.path.insert(0, str(SCRIPT_DIR))
            import mermaid_measure as _mm  # type: ignore

            if Path(_mm.CHROME).is_file() and Path(_mm.MERMAID_JS).is_file():
                _items = _mm.collect(targets)
                _res = _mm.render_all([it["code"] for it in _items]) if _items else []
                for it, r in zip(_items, _res):
                    if not r.get("ok"):
                        render_warns.setdefault(it["file"], []).append(
                            f"[DIAGRAM-RENDER] L{it['line']} Mermaid 渲染失败: {r.get('err')}")
                        continue
                    j = _mm.judge(r["w"], r["h"])
                    if j["issues"]:
                        render_warns.setdefault(it["file"], []).append(
                            f"[DIAGRAM-BAND] L{it['line']} 实渲 {int(r['w'])}x{int(r['h'])} (比例 {j['ratio']}:1, 显示缩放 {j['scale']}) "
                            f"{'/'.join(j['issues'])}；超出阅读区间 {_mm.MIN_RATIO}~{_mm.MAX_RATIO}:1、缩放≥{_mm.MIN_SCALE}，"
                            f"先试 mermaid_reflow.py，不行则重绘（分行/拆图/Draw.io）")
            else:
                print("NOTE: 未找到 Chrome 或 mermaid.min.js，跳过实渲阅读区间检查", file=sys.stderr)
        except Exception as exc:  # render is best-effort; never block static gates
            print(f"NOTE: 实渲检查异常，已跳过: {exc}", file=sys.stderr)

    failed_files = 0
    total_errors = 0
    total_warnings = 0

    for p in targets:
        errs, warns = validate_file(p, valid_taxonomy)
        warns = warns + render_warns.get(str(p), [])
        total_errors += len(errs)
        total_warnings += len(warns)
        if errs:
            failed_files += 1
            print(f"❌ FAIL {p.name} ({len(errs)} errors, {len(warns)} warnings)")
            for e in errs:
                print(f"   ERR  {e}")
            for w in warns:
                print(f"   WARN {w}")
        elif not args.quiet:
            tag = f"⚠️ PASS-WITH-WARN ({len(warns)} warnings)" if warns else "✅ PASS"
            print(f"{tag} {p.name}")
            for w in warns:
                print(f"   WARN {w}")

    # Domain-level orphan asset check when running --all
    orphan_warns: List[str] = []
    if args.all:
        root = Path(args.vault) / "200_Knowledge"
        for png_dir in sorted(root.glob("*/png")):
            if not png_dir.is_dir():
                continue
            dom_dir = png_dir.parent
            all_md_text = "\n".join(
                mp.read_text(encoding="utf-8", errors="ignore")
                for mp in dom_dir.glob("*.md")
            )
            referenced_stems = set()
            for m_ref in re.finditer(r"png/([^)\s]+)", all_md_text):
                referenced_stems.add(Path(m_ref.group(1)).stem)
            for asset in sorted(png_dir.iterdir()):
                if asset.suffix.lower() in {".svg", ".png", ".drawio", ".d2"}:
                    if asset.stem not in referenced_stems and asset.name not in all_md_text:
                        orphan_warns.append(f"[ORPHAN-ASSET] 未被引用资产: {dom_dir.name}/png/{asset.name}")
        if orphan_warns:
            total_warnings += len(orphan_warns)
            if not args.quiet:
                print(f"⚠️ DOMAIN ASSETS ({len(orphan_warns)} orphan warnings)")
                for ow in orphan_warns:
                    print(f"   WARN {ow}")

    print(
        f"\nSummary: {len(targets)} file(s) checked | "
        f"{len(targets) - failed_files} passed | {failed_files} failed | "
        f"{total_errors} error(s) | {total_warnings} warning(s)"
    )
    return 1 if failed_files else 0


if __name__ == "__main__":
    sys.exit(main())
