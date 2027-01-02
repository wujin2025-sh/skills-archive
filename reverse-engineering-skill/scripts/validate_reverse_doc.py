#!/usr/bin/env python3
"""Automated quality gate validator for reverse-engineering-business-logic outputs.

Checks (zero external Python dependencies):
  1. YAML front matter syntax (detects unquoted ': ' scalar pitfall; uses ruby YAML if available)
  2. Required freshness fields: created, updated, code_anchor, verified, staleness, tags
  3. Obsidian wiki anchor links [[#Heading|Alias]] match actual headings (0 mismatches)
  4. Zero legacy markdown anchors [text](#slug)
  5. Pipe character inside table wiki links escaped as \\|
  6. Zero MathJax / LaTeX display formulas ($$ or \\[) outside code fences
  7. Embedded panorama SVG (![[png/...svg]]) exists and parses as valid XML
  8. 11-section business logic skeleton coverage (warning if partial)

Usage:
  python3 validate_reverse_doc.py <file.md> [<file2.md> ...]
  python3 validate_reverse_doc.py --all --vault "/Volumes/Macintosh HD_Data/obsidian"
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import xml.dom.minidom as minidom
from pathlib import Path
from typing import Dict, List, Tuple

REQUIRED_FM_FIELDS = ("created", "updated", "code_anchor", "verified", "staleness", "tags")
VALID_STALENESS = {"fresh", "stale", "unknown"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def check_yaml_with_ruby(fm_text: str) -> str | None:
    """Use macOS built-in ruby Psych parser to catch exact YAML syntax errors."""
    ruby = shutil.which("ruby")
    if not ruby:
        return None
    proc = subprocess.run(
        [
            ruby,
            "-ryaml",
            "-rdate",
            "-e",
            "YAML.safe_load(STDIN.read, permitted_classes: [Date, Time])",
        ],
        input=fm_text,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        return (proc.stderr or proc.stdout).strip().splitlines()[0]
    return None


def parse_front_matter(text: str) -> Tuple[str | None, Dict[str, str]]:
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return None, {}
    end = text.find("\n---", 3)
    if end == -1:
        return None, {}
    block = text[4:end]
    fields: Dict[str, str] = {}
    for line in block.splitlines():
        m = re.match(r"^([^:\s][^:]*):\s*(.*)$", line)
        if m:
            fields[m.group(1).strip()] = m.group(2).strip()
    return block, fields


def validate_file(path: Path) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    fm_block, fields = parse_front_matter(text)

    # 1. YAML & Front matter
    if fm_block is None:
        errors.append("[YAML-MISSING] 缺少有效 YAML front matter")
    else:
        yaml_err = check_yaml_with_ruby(fm_block)
        if yaml_err:
            errors.append(f"[YAML-SYNTAX] front matter YAML 解析失败（检查值中是否含未加引号的 ': '）: {yaml_err}")

        missing = [k for k in REQUIRED_FM_FIELDS if k not in fields]
        if missing:
            errors.append(f"[FM-FRESHNESS] 缺少必填鲜度字段: {', '.join(missing)}")

        verified = fields.get("verified", "").strip("'\"")
        if verified and verified.lower() != "null" and not DATE_RE.match(verified):
            errors.append(f"[FM-VERIFIED] verified 应为 YYYY-MM-DD 或 null，当前: {verified}")

        staleness = fields.get("staleness", "").strip("'\"")
        if staleness and staleness not in VALID_STALENESS:
            errors.append(f"[FM-STALENESS] staleness 非法: {staleness}（允许 fresh/stale/unknown）")

    # 2. Headings & Obsidian wiki anchors
    headings = {h.strip() for h in re.findall(r"^#{1,6}\s+(.+?)\s*$", text, re.M)}
    wiki_links = re.findall(r"\[\[#([^\]]+)\]\]", text)
    bad_anchors = []
    for raw in wiki_links:
        target = raw.split("|")[0].strip().rstrip("\\").strip()
        if target not in headings:
            bad_anchors.append(target)
    if bad_anchors:
        errors.append(f"[WIKI-ANCHOR] {len(bad_anchors)} 处内部锚点与标题失配: {bad_anchors[:5]}")

    # 3. Legacy markdown anchors [text](#slug) outside code fences
    in_fence = False
    legacy_anchors = []
    mathjax_hits = []
    table_pipe_hits = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        if re.search(r"\]\(#[^)]+\)", line):
            legacy_anchors.append(f"L{idx}")

        if stripped.startswith("|"):
            for w in re.findall(r"\[\[#[^\]]+\]\]", line):
                if re.search(r"(?<!\\)\|", w):
                    table_pipe_hits.append(f"L{idx}:{w[:50]}")

        if "$$" in line or re.search(r"\\\[", line):
            mathjax_hits.append(f"L{idx}")

    if legacy_anchors:
        errors.append(f"[LEGACY-ANCHOR] 存在遗留 Markdown 锚点 [text](#slug)（应改用 [[#标题|别名]]）: {', '.join(legacy_anchors[:5])}")
    if table_pipe_hits:
        errors.append(f"[TABLE-PIPE] 表格内 wiki 链接管道符未转义为 \\|: {', '.join(table_pipe_hits[:5])}")
    if mathjax_hits:
        errors.append(f"[NO-MATHJAX] 禁用 MathJax 公式（应改用对齐注释的 cpp 代码块）: {', '.join(mathjax_hits[:5])}")

    # 4. Panorama SVG check
    svg_embeds = re.findall(r"!\[\[([^\]]+\.svg)\]\]", text, re.IGNORECASE)
    if not svg_embeds:
        warnings.append("[NO-PANORAMA] 未嵌入业务全景 SVG（![[png/<业务>-业务全景.svg]]）")
    else:
        for rel in svg_embeds:
            svg_path = path.parent / rel
            if not svg_path.is_file():
                errors.append(f"[SVG-MISSING] 嵌入的全景图不存在: {rel}")
            else:
                try:
                    minidom.parse(str(svg_path))
                except Exception as exc:
                    errors.append(f"[SVG-INVALID] SVG XML 解析失败 ({rel}): {exc}")

    # 5. 11-section skeleton check (warn)
    found_secs = set()
    for h in headings:
        m = re.match(r"^(?:第)?(\d{1,2})[\.、\s]", h)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 11:
                found_secs.add(n)
    if len(found_secs) < 11:
        # Also allow Chinese numerals 一..十一
        cn_map = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11}
        for h in headings:
            m = re.match(r"^(十一|[一二三四五六七八九十])、", h)
            if m:
                found_secs.add(cn_map[m.group(1)])
    missing_secs = sorted(set(range(1, 12)) - found_secs)
    if missing_secs:
        warnings.append(f"[SKELETON] 11 章节骨架缺编号: {missing_secs}")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate reverse-engineering-business-logic markdown files.")
    parser.add_argument("files", nargs="*", help="Target markdown file paths")
    parser.add_argument("--all", action="store_true", help="Validate all docs under <vault>/100_Projects/代码逆向")
    parser.add_argument("--vault", default="/Volumes/Macintosh HD_Data/obsidian", help="Obsidian vault root")
    args = parser.parse_args()

    targets: List[Path] = []
    if args.all:
        root = Path(args.vault) / "100_Projects" / "代码逆向"
        if not root.is_dir():
            print(f"ERROR: directory not found: {root}", file=sys.stderr)
            return 2
        targets = sorted(p for p in root.glob("*.md") if not p.name.endswith("_Index.md"))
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

    failed = 0
    total_err = 0
    total_warn = 0
    for p in targets:
        errs, warns = validate_file(p)
        total_err += len(errs)
        total_warn += len(warns)
        if errs:
            failed += 1
            print(f"❌ FAIL {p.name} ({len(errs)} errors, {len(warns)} warnings)")
            for e in errs:
                print(f"   ERR  {e}")
            for w in warns:
                print(f"   WARN {w}")
        else:
            tag = f"⚠️ PASS-WITH-WARN ({len(warns)} warnings)" if warns else "✅ PASS"
            print(f"{tag} {p.name}")
            for w in warns:
                print(f"   WARN {w}")

    print(
        f"\nSummary: {len(targets)} file(s) checked | "
        f"{len(targets) - failed} passed | {failed} failed | "
        f"{total_err} error(s) | {total_warn} warning(s)"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
