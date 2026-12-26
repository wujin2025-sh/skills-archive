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

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ba-knowledge-detail output markdown files.")
    parser.add_argument("files", nargs="*", help="Target markdown file paths")
    parser.add_argument("--all", action="store_true", help="Validate all ba-*.md under <vault>/200_Knowledge")
    parser.add_argument("--vault", default="/Volumes/Macintosh HD_Data/obsidian", help="Obsidian vault root")
    parser.add_argument("--quiet", action="store_true", help="Only print failing files")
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

    failed_files = 0
    total_errors = 0
    total_warnings = 0

    for p in targets:
        errs, warns = validate_file(p, valid_taxonomy)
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

    print(
        f"\nSummary: {len(targets)} file(s) checked | "
        f"{len(targets) - failed_files} passed | {failed_files} failed | "
        f"{total_errors} error(s) | {total_warnings} warning(s)"
    )
    return 1 if failed_files else 0


if __name__ == "__main__":
    sys.exit(main())
