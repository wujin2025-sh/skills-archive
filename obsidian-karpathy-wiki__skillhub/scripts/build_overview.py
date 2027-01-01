#!/usr/bin/env python3
"""Regenerate the "一图速览" Mermaid block in 200_Knowledge/知识地图.md.

Single source of truth: note front matter (tags / verified) + folder layout.
The script is idempotent: it only rewrites the text between OVERVIEW markers.

Usage:
    python build_overview.py --vault "/Volumes/Macintosh HD_Data/obsidian"
    python build_overview.py --vault "..." --check       # verify, no write
    python build_overview.py --vault "..." --lint        # check index/H1/tags/sources/freshness
    python build_overview.py --vault "..." --candidates  # scan 100_Projects/需求分析 for compile candidates

Requires only the Python standard library.
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

START = "<!-- OVERVIEW:START -->"
END = "<!-- OVERVIEW:END -->"
TARGET = "200_Knowledge/知识地图.md"
EXCLUDE_NAMES = {"知识地图.md", "部门知识库入库视图.md"}
TAXONOMY_JSON = Path.home() / ".workbuddy/skills/ba-knowledge-detail/references/taxonomy.json"

# Fallback 常量（优先从 ba-knowledge-detail/references/taxonomy.json 单一事实源加载）
_FALLBACK_TAXONOMY = [
    "融资融券",
    "转融通",
    "股票质押",
    "约定购回",
    "股权激励",
]

_FALLBACK_VALID_TAXONOMY_TAGS = {
    "融资融券/融资交易",
    "融资融券/融资偿还",
    "融资融券/融券交易",
    "融资融券/融券偿还",
    "融资融券/担保品与保证金",
    "融资融券/券源管理",
    "融资融券/履约管理",
    "融资融券/额度与集中度",
    "融资融券/违约处置",
    "转融通/转融资",
    "转融通/转融券",
    "转融通/证券出借",
    "转融通/保证金",
    "股票质押/初始交易",
    "股票质押/购回交易",
    "股票质押/履约管理",
    "股票质押/额度与集中度",
    "股票质押/违约处置",
    "股票质押/数据报送",
    "约定购回/初始交易",
    "约定购回/购回交易",
    "约定购回/履约管理",
    "约定购回/额度与集中度",
    "约定购回/违约处置",
    "股权激励/自主行权",
    "股权激励/行权融资",
}


def _load_taxonomy():
    if TAXONOMY_JSON.is_file():
        data = json.loads(TAXONOMY_JSON.read_text(encoding="utf-8"))
        cats = list(data.get("categories", _FALLBACK_TAXONOMY))
        valid = {
            f"{cat}/{sub}"
            for cat, subs in data.get("taxonomy", {}).items()
            for sub in subs
        }
        if cats and valid:
            return cats, valid
    return _FALLBACK_TAXONOMY, _FALLBACK_VALID_TAXONOMY_TAGS


TAXONOMY, VALID_TAXONOMY_TAGS = _load_taxonomy()


def read_front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end]

    out = {}
    for line in block.splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip()

    tags = []
    raw = out.get("tags", "")
    if raw.startswith("[") and raw.endswith("]"):
        tags = [t.strip().strip("'\"") for t in raw[1:-1].split(",") if t.strip()]
    elif raw:
        tags = [raw.strip("'\"")]
    else:
        in_tags = False
        for line in block.splitlines():
            if re.match(r"^tags:\s*$", line):
                in_tags = True
                continue
            if in_tags:
                m = re.match(r"^\s*-\s+(.+)$", line)
                if m:
                    tags.append(m.group(1).strip().strip("'\""))
                elif line.strip():
                    in_tags = False
    out["_tags"] = tags
    return out


def collect(vault: Path):
    root = vault / "200_Knowledge"
    if not root.is_dir():
        raise SystemExit(f"not found: {root}")

    domains = defaultdict(int)
    tag_notes = defaultdict(set)
    verified_count = 0
    total = 0

    for path in sorted(root.rglob("*.md")):
        name = path.name
        if name in EXCLUDE_NAMES or name.endswith("_Index.md"):
            continue
        if path.parent == root:
            continue

        fm = read_front_matter(path)
        total += 1
        domains[path.parent.name] += 1

        vf = fm.get("verified", "")
        if vf and vf.lower() not in ("null", "none", "~", ""):
            verified_count += 1

        for tag in fm["_tags"]:
            if "/" not in tag:
                continue
            top = tag.split("/", 1)[0]
            if top in TAXONOMY:
                tag_notes[top].add(name)

    return dict(domains), tag_notes, verified_count, total


def render(domains, tag_notes, verified_count, total) -> str:
    domain_order = sorted(domains.items(), key=lambda kv: (-kv[1], kv[0]))
    lines = [
        START,
        "```mermaid",
        "flowchart LR",
        f'  ROOT["常青知识 · {total} 篇"]',
        '  subgraph D["领域目录 · 按系统 / 模块"]',
        "    direction TB",
    ]
    for i, (domain, count) in enumerate(domain_order, 1):
        lines.append(f'    D{i}["{domain} · {count} 篇"]')
    lines += [
        "  end",
        '  subgraph T["业务标签 · 按交易品种（一级大类）"]',
        "    direction TB",
    ]
    for i, top in enumerate(TAXONOMY, 1):
        count = len(tag_notes.get(top, ()))
        mark = "●" if count else "○"
        label = f"{count} 篇" if count else "待沉淀"
        lines.append(f'    T{i}["{mark} {top} · {label}"]')
    lines += [
        "  end",
        "  ROOT --- D",
        "  ROOT --- T",
        "```",
        f"> **速览口径**：`●` 已覆盖 `○` 待沉淀（{len(TAXONOMY)} 大类中已覆盖 **{sum(1 for t in TAXONOMY if tag_notes.get(t))}/{len(TAXONOMY)}**）。"
        f"实证标记 `verified`：**{verified_count}/{total}** 篇。图由 front matter 自动生成，勿手改。",
        END,
    ]
    return "\n".join(lines)


def run_lint(vault: Path) -> int:
    root = vault / "200_Knowledge"
    errors = []
    warnings = []

    notes_by_stem = {}
    for domain_dir in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        index_path = domain_dir / f"{domain_dir.name}_Index.md"
        notes = sorted(p for p in domain_dir.glob("*.md") if not p.name.endswith("_Index.md"))
        if not index_path.is_file():
            errors.append(f"[INDEX] 缺少索引文件: {index_path.relative_to(root)}")
        else:
            idx_text = index_path.read_text(encoding="utf-8")
            linked = set(re.findall(r"\[\[([^\]|#]+)", idx_text))
            for n in notes:
                if n.stem not in linked:
                    errors.append(f"[INDEX] {index_path.name} 漏列笔记: {n.stem}")

        for n in notes:
            notes_by_stem[n.stem] = n
            text = n.read_text(encoding="utf-8")
            fm = read_front_matter(n)

            # 1. H1 == filename（业务手册 ba-{一级大类}-{二级业务}.md 允许 H1 省略 ba- 前缀，保持业务可读）
            h1 = next((line[2:].strip() for line in text.splitlines() if line.startswith("# ")), "")
            accepted_h1 = {n.stem}
            if n.stem.startswith("ba-"):
                accepted_h1.add(n.stem[3:])
            if h1 not in accepted_h1:
                errors.append(f"[H1] {n.relative_to(root)}: H1 '{h1}' != 文件名 '{n.stem}'")

            # 1.5 Taxonomy tag whitelist check
            for t in fm.get("_tags", []):
                if "/" in t and t not in VALID_TAXONOMY_TAGS:
                    errors.append(f"[TAG] {n.relative_to(root)} 包含未定义的层级标签: {t}")

            # 2. Source demand ID check
            if not re.search(r"R2[0-9]{8}", text):
                warnings.append(f"[SOURCE] {n.relative_to(root)}: 缺少 R2xxxxxxx 来源需求号")

            # 3. verified & code_anchor freshness
            vf = fm.get("verified", "")
            if not vf or vf.lower() in ("null", "none", "~"):
                warnings.append(f"[VERIFIED] {n.relative_to(root)}: verified 为空")

            anchor = fm.get("code_anchor", "").strip("'\"")
            if anchor:
                m = re.search(r"(\d{4}-\d{2}-\d{2})", anchor)
                if m:
                    anchor_dt = datetime.strptime(m.group(1), "%Y-%m-%d").date()
                    age_days = (date.today() - anchor_dt).days
                    if age_days > 90:
                        warnings.append(f"[STALE] {n.relative_to(root)}: code_anchor ({anchor}) 已超过 {age_days} 天")

    # 4. 部门知识库入库视图 vs front matter tags
    view_path = root / "部门知识库入库视图.md"
    if view_path.is_file():
        current_top = None
        for line in view_path.read_text(encoding="utf-8").splitlines():
            m_sec = re.match(r"^##\s+[一二三四五六七八九十]+、\s*(.+)$", line)
            if m_sec:
                sec = m_sec.group(1).strip()
                current_top = sec if sec in TAXONOMY else None
                continue
            if re.match(r"^##\s+附：", line):
                current_top = None
                continue
            if current_top and line.startswith("|") and "[[" in line:
                cols = [c.strip() for c in line.strip("|").split("|")]
                if len(cols) >= 2:
                    sub = cols[0]
                    for stem in re.findall(r"\[\[([^\]|#]+)", cols[1]):
                        expected_tag = f"{current_top}/{sub}"
                        note_path = notes_by_stem.get(stem)
                        if not note_path:
                            errors.append(f"[VIEW] 入库视图引用不存在的笔记: {stem}")
                        else:
                            fm = read_front_matter(note_path)
                            if expected_tag not in fm.get("_tags", []):
                                errors.append(f"[TAG] {note_path.relative_to(root)} 缺少入库视图声明的标签: {expected_tag}")

    # 5. 全库健康体检（2027-01-01 新增 5 项守门：断链/垃圾残留/无引用图/MEMORY超限/代码逆向鲜度）
    skip_link_files = {"AGENTS.md", "claude.md", "999_Meta/log.md"}
    all_md_files = []
    md_stems = set()
    asset_names = set()
    asset_paths = set()
    img_files = []
    img_exts = {".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp"}

    # 5.1 扫描全库文件与垃圾残留（.bak / tmp.md / 误建 Volumes/）
    if (vault / "Volumes").exists():
        warnings.append("[JUNK] 根目录存在误建目录: Volumes/")

    for p in sorted(vault.rglob("*")):
        if any(part.startswith(".") for part in p.relative_to(vault).parts):
            continue
        if not p.is_file():
            continue
        rel = str(p.relative_to(vault))
        asset_names.add(p.name)
        asset_paths.add(rel)
        if ".bak" in p.name or p.name == "tmp.md":
            warnings.append(f"[JUNK] 残留备份或临时文件: {rel}")
        suf = p.suffix.lower()
        if suf == ".md":
            md_stems.add(p.stem)
            all_md_files.append((rel, p))
        elif suf in img_exts:
            img_files.append(rel)

    # 5.2 活跃笔记断链/断图 + 无引用图片
    wikilink_re = re.compile(r"(!?)\[\[([^\[\]]+)\]\]")
    mdimg_re = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
    ref_assets = set()
    for rel, p in all_md_files:
        txt = p.read_text(encoding="utf-8", errors="replace")
        for m in mdimg_re.findall(txt):
            ref_assets.add(Path(m.split(" ")[0].strip("<>").strip()).name)
        for _, raw in wikilink_re.findall(txt):
            ref_assets.add(Path(raw.split("|")[0].split("#")[0].strip()).name)
        if rel in skip_link_files or re.match(r"^999_Meta/log-\d{4}\.md$", rel):
            continue
        txt_nc = re.sub(r"```.*?```", "", txt, flags=re.S)
        txt_nc = re.sub(r"`[^`\n]+`", "", txt_nc)
        for is_embed, raw in wikilink_re.findall(txt_nc):
            target = raw.split("|")[0].split("#")[0].strip()
            if not target:
                continue
            t_stem = Path(target).stem if target.endswith(".md") else Path(target).name
            if is_embed == "!":
                ok = Path(target).name in asset_names or target in asset_paths or target in md_stems
                if not ok:
                    errors.append(f"[LINK] 断图 {rel}: ![[{raw}]]")
            else:
                ok = target in md_stems or t_stem in md_stems or Path(target).name in asset_names or target in asset_paths
                if not ok:
                    errors.append(f"[LINK] 断链 {rel}: [[{raw}]]")

    for img_rel in img_files:
        if Path(img_rel).name not in ref_assets:
            warnings.append(f"[ASSET] 无引用图片: {img_rel}")

    # 5.3 共享记忆 MEMORY.md 行数红线（≤200 行）
    mem_path = Path.home() / ".chat/projects/Volumes-Macintosh HD_Data-obsidian/memory/MEMORY.md"
    if mem_path.is_file():
        mem_lines = len(mem_path.read_text(encoding="utf-8", errors="replace").splitlines())
        if mem_lines > 200:
            warnings.append(f"[MEMORY] 共享记忆 MEMORY.md 已达 {mem_lines} 行（超过 200 行截断红线），请归档至 changelog.md")

    # 5.4 代码逆向 90 天鲜度检查
    rev_dir = vault / "100_Projects" / "代码逆向"
    if rev_dir.is_dir():
        for n in sorted(rev_dir.glob("*.md")):
            if n.name.endswith("_Index.md"):
                continue
            fm = read_front_matter(n)
            vf = fm.get("verified", "").strip("'\"")
            m_dt = re.search(r"(\d{4}-\d{2}-\d{2})", vf) if vf else None
            if m_dt:
                age = (date.today() - datetime.strptime(m_dt.group(1), "%Y-%m-%d").date()).days
                if age > 90:
                    warnings.append(f"[STALE] 代码逆向/{n.name}: verified ({m_dt.group(1)}) 已超过 {age} 天")

    print(f"LINT SUMMARY: {len(errors)} error(s), {len(warnings)} warning(s)")
    for e in errors:
        print(f"  ERROR: {e}")
    for w in warnings:
        print(f"  WARN:  {w}")
    return 1 if errors else 0


def run_candidates(vault: Path) -> int:
    req_dir = vault / "100_Projects" / "需求分析"
    if not req_dir.is_dir():
        raise SystemExit(f"not found: {req_dir}")

    _, wiki_tag_notes, _, _ = collect(vault)
    wiki_tags_present = set()
    for p in sorted((vault / "200_Knowledge").rglob("*.md")):
        if p.parent == (vault / "200_Knowledge") or p.name.endswith("_Index.md"):
            continue
        for t in read_front_matter(p).get("_tags", []):
            if t in VALID_TAXONOMY_TAGS:
                wiki_tags_present.add(t)

    explicit_candidates = []
    req_by_tag = defaultdict(list)

    for p in sorted(req_dir.rglob("*.md")):  # 2026-12-27：递归含 2026Q2/2026Q3 等子目录（原仅顶层 43/171）
        if p.name.endswith("_Index.md"):
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        fm = read_front_matter(p)
        for line in text.splitlines():
            if "🔖 沉淀候选" in line:
                explicit_candidates.append((p.name, line.strip()))
        for t in fm.get("_tags", []):
            if t in VALID_TAXONOMY_TAGS:
                req_by_tag[t].append(p.name)

    print(f"=== 🔖 显式沉淀候选 ({len(explicit_candidates)} 条) ===")
    for fname, line in explicit_candidates:
        print(f"  {fname}: {line}")

    print(f"\n=== 🏷️ 需求文档 一级/二级 标签聚合 ({len(req_by_tag)} 类命中) ===")
    for tag, files in sorted(req_by_tag.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        status = "已有常青" if tag in wiki_tags_present else "常青空白★"
        flag = " [可评估升级 ≥2]" if len(files) >= 2 else ""
        print(f"  {tag} ({len(files)} 篇, {status}{flag}): {', '.join(files[:5])}" + (f" ...+{len(files)-5}" if len(files) > 5 else ""))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True, help="vault root path")
    ap.add_argument("--check", action="store_true", help="verify without writing")
    ap.add_argument("--lint", action="store_true", help="lint indexes, H1, tags, sources, freshness")
    ap.add_argument("--candidates", action="store_true", help="scan 需求分析 for compile candidates")
    args = ap.parse_args()

    vault = Path(args.vault).expanduser().resolve()
    if args.lint:
        return run_lint(vault)
    if args.candidates:
        return run_candidates(vault)
    target = vault / TARGET
    if not target.is_file():
        raise SystemExit(f"not found: {target}")

    domains, tag_notes, verified_count, total = collect(vault)
    block = render(domains, tag_notes, verified_count, total)
    doc = target.read_text(encoding="utf-8")

    if START in doc and END in doc:
        head, rest = doc.split(START, 1)
        _, tail = rest.split(END, 1)
        new_doc = head + block + tail
    else:
        lines = doc.splitlines()
        insert_at = next(
            (i + 1 for i, line in enumerate(lines) if line.startswith("# ")),
            len(lines),
        )
        lines[insert_at:insert_at] = ["", block, ""]
        new_doc = "\n".join(lines)

    if args.check:
        if doc != new_doc:
            print("OUTDATED: overview block needs regeneration")
            return 1
        print("OK: overview block is current")
        return 0

    if doc != new_doc:
        target.write_text(new_doc, encoding="utf-8")
        print(f"updated: {target}")
    else:
        print("unchanged: overview block already current")
    print(
        f"domains={len(domains)} notes={total} "
        f"covered={sum(1 for t in TAXONOMY if tag_notes.get(t))}/{len(TAXONOMY)} verified={verified_count}/{total}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
