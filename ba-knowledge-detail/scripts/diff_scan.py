#!/usr/bin/env python3
"""Incremental freshness diff scanner for ba-knowledge-detail (ba-*.md).

Scans 100_Projects/需求分析/ and 100_Projects/代码逆向/ (recursively, incl. 2026Q2/2026Q3/... subfolders)
against a target manual's `来源需求`, `verified` date, and L1/L2 taxonomy tags, reporting:
  - Candidate new requirement notes not yet in `来源需求`
  - Already-listed requirement notes updated after `verified`
  - Candidate code-reverse snapshots matching domain/topic updated after `verified`
  - `🔖 沉淀候选` lines written by ba-to-dev hook B that belong to this manual

2026-12-27: switched glob → rglob (128 of 171 需求文档 live in sub-folders and were
invisible before) and added the 沉淀候选 hand-off from ba-to-dev.

Usage:
  python3 diff_scan.py <path/to/ba-*.md> [--vault "/Volumes/Macintosh HD_Data/obsidian"] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

REQ_ID_RE = re.compile(r"R\d{10}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
CANDIDATE_MARK = "🔖 沉淀候选"
SKIP_DIRS = {"png", "附件", ".obsidian", ".trash"}


def iter_md(root: Path):
    """递归枚举 .md（跳过索引页、图片/附件目录与隐藏目录）。"""
    for p in sorted(root.rglob("*.md")):
        if p.name.endswith("_Index.md"):
            continue
        if any(part in SKIP_DIRS or part.startswith(".") for part in p.relative_to(root).parts[:-1]):
            continue
        yield p


def parse_front_matter(text: str) -> Dict[str, str]:
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    out: Dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def extract_list_items(raw: str) -> List[str]:
    s = raw.strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1]
    return [x.strip().strip("'\"") for x in s.split(",") if x.strip()]


def extract_date(val: str) -> Optional[str]:
    m = DATE_RE.search(val or "")
    return m.group(0) if m else None


def scan_manual(manual: Path, vault: Path) -> Dict[str, object]:
    text = manual.read_text(encoding="utf-8", errors="ignore")
    fm = parse_front_matter(text)
    verified = extract_date(fm.get("verified", "")) or "1970-01-01"
    updated = extract_date(fm.get("updated", "")) or ""
    src_reqs: Set[str] = set(REQ_ID_RE.findall(fm.get("来源需求", "")))
    tags = extract_list_items(fm.get("tags", ""))
    l1_l2_tags = [t for t in tags if "/" in t]
    l2_names = [t.split("/", 1)[1] for t in l1_l2_tags]
    l1_names = [t.split("/", 1)[0] for t in l1_l2_tags]

    # Infer fallback L1/L2 from filename ba-{L1}-{L2}.md
    stem = manual.stem[3:] if manual.stem.startswith("ba-") else manual.stem
    if "-" in stem and not l2_names:
        l1_f, l2_f = stem.split("-", 1)
        l1_names.append(l1_f)
        l2_names.append(l2_f)

    new_reqs: List[Tuple[str, str, str]] = []
    updated_reqs: List[Tuple[str, str, str]] = []
    reverse_hits: List[Tuple[str, str, str]] = []
    candidates: List[Tuple[str, str]] = []

    req_dir = vault / "100_Projects" / "需求分析"
    if req_dir.is_dir():
        for p in iter_md(req_dir):
            pt = p.read_text(encoding="utf-8", errors="ignore")
            pfm = parse_front_matter(pt)
            p_tags = extract_list_items(pfm.get("tags", ""))
            p_upd = extract_date(pfm.get("updated", "")) or extract_date(pfm.get("created", "")) or ""
            p_reqs = set(REQ_ID_RE.findall(p.name + " " + pfm.get("demand_id", "") + " " + pfm.get("req_id", "")))
            tag_match = any(t in p_tags for t in l1_l2_tags)
            kw_match = any(k in p.name for k in l2_names) and (not l1_names or any(l1 in pt[:1500] for l1 in l1_names))
            # ba-to-dev 钩子 B 交接：沉淀候选行提到本册二级业务名（或文档已带本册标签）即归本册
            cand_lines = [ln.strip() for ln in pt.splitlines() if CANDIDATE_MARK in ln]
            own_cands = [ln for ln in cand_lines
                         if tag_match or (any(k in ln for k in l2_names)
                                          and (not l1_names or any(l1 in pt[:1500] for l1 in l1_names)))]
            for ln in own_cands:
                candidates.append((str(p.relative_to(req_dir)), ln))
            if not (tag_match or kw_match or own_cands):
                continue
            rid = sorted(p_reqs)[0] if p_reqs else "-"
            rel = str(p.relative_to(req_dir))
            if p_reqs and p_reqs.isdisjoint(src_reqs):
                new_reqs.append((rid, p_upd, rel))
            elif p_reqs and not p_reqs.isdisjoint(src_reqs) and p_upd > verified:
                updated_reqs.append((rid, p_upd, rel))

    rev_dir = vault / "100_Projects" / "代码逆向"
    if rev_dir.is_dir():
        for p in iter_md(rev_dir):
            pt = p.read_text(encoding="utf-8", errors="ignore")
            pfm = parse_front_matter(pt)
            p_upd = extract_date(pfm.get("updated", "")) or extract_date(pfm.get("created", "")) or ""
            if p_upd <= verified:
                continue
            if any(k in p.name or k in pt[:2000] for k in l2_names):
                staleness = pfm.get("staleness", "unknown")
                reverse_hits.append((staleness, p_upd, str(p.relative_to(rev_dir))))

    return {
        "manual": manual.name,
        "verified": verified,
        "updated": updated,
        "l1_l2_tags": l1_l2_tags,
        "source_req_count": len(src_reqs),
        "new_reqs": [{"req": r, "updated": d, "file": f} for r, d, f in new_reqs],
        "updated_reqs": [{"req": r, "updated": d, "file": f} for r, d, f in updated_reqs],
        "reverse_hits": [{"staleness": s, "updated": d, "file": f} for s, d, f in reverse_hits],
        "candidates": [{"file": f, "line": ln} for f, ln in candidates],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Diff-scan candidate updates for a ba-*.md manual.")
    parser.add_argument("manual", help="Path to target ba-*.md")
    parser.add_argument("--vault", default="/Volumes/Macintosh HD_Data/obsidian", help="Obsidian vault root")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    manual = Path(args.manual)
    vault = Path(args.vault)
    if not manual.is_file():
        print(f"ERROR: manual not found: {manual}", file=sys.stderr)
        return 2

    res = scan_manual(manual, vault)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    print(f"=== {res['manual']} ===")
    print(f"verified={res['verified']} | updated={res['updated']} | 来源需求={res['source_req_count']} | tags={res['l1_l2_tags']}")
    print(f"\n[NEW] 未收录候选需求 ({len(res['new_reqs'])}):")
    for x in res["new_reqs"]:
        print(f"  + {x['req']} ({x['updated']}) {x['file']}")
    print(f"\n[UPDATED] 已收录但晚于 verified 更新的需求 ({len(res['updated_reqs'])}):")
    for x in res["updated_reqs"]:
        print(f"  ~ {x['req']} ({x['updated']}) {x['file']}")
    print(f"\n[REVERSE] 晚于 verified 更新的关联代码逆向 ({len(res['reverse_hits'])}):")
    for x in res["reverse_hits"]:
        print(f"  * [{x['staleness']}] ({x['updated']}) {x['file']}")
    print(f"\n[CANDIDATE] ba-to-dev 沉淀候选（归本册） ({len(res['candidates'])}):")
    for x in res["candidates"]:
        print(f"  🔖 {x['file']}: {x['line'][:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
