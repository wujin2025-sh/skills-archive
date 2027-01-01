#!/usr/bin/env python3
"""Reflow over-tall / over-flat inline Mermaid flowcharts into readable multi-row layouts.

Idea: a long chain rendered TD becomes a skinny strip, rendered LR a flat strip.
We split the graph's ranks into consecutive *bands*; each band becomes a
`subgraph ... direction LR` row, rows are stacked TD.  Mermaid draws edges that
cross a directional subgraph as cluster-to-cluster arrows, which would lose the
exact endpoint for branching edges.  Therefore a band boundary is only allowed
where EXACTLY ONE edge crosses it and that edge joins adjacent ranks
("clean cut") -- the cluster arrow then still reads correctly as "continue".

Diagrams that cannot be reflowed safely are reported as MANUAL.

Usage:
  python3 mermaid_reflow.py --all [--vault V] [--apply] [--shot DIR]
  python3 mermaid_reflow.py file.md [...] [--apply]

Without --apply it is a dry run: candidates are rendered and the result printed.
"""

from __future__ import annotations

import argparse
import itertools
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mermaid_measure as mm  # noqa: E402

BLOCK_RE = re.compile(r"```mermaid\s*\n(.*?)```", re.S)
ID_RE = re.compile(r"[A-Za-z0-9_\u4e00-\u9fff]+")
SHAPES = [  # (open, close) longest first
    ("(((", ")))"), ("((", "))"), ("([", "])"), ("[(", ")]"), ("[[", "]]"),
    ("[/", "/]"), ("[\\", "\\]"), ("{{", "}}"), ("[", "]"), ("(", ")"), ("{", "}"), (">", "]"),
]
ARROW_RE = re.compile(
    r"\s*(?:"
    r"(?P<t1>--\s+(?P<l1>[^|\n]+?)\s+-->)|"
    r"(?P<t2>-\.\s+(?P<l2>[^|\n]+?)\s+\.->)|"
    r"(?P<t3>==\s+(?P<l3>[^|\n]+?)\s+==>)|"
    r"(?P<a>-->|-\.->|==>|---|-\.-|===|~~~|--o|--x)(?:\|(?P<pl>[^|]*)\|)?"
    r")"
)
TARGET_W = 820.0      # preferred max rendered width (px)
TARGET_RATIO = 1.5


class ParseError(Exception):
    pass


def parse_node(s: str, i: int) -> Tuple[str, Optional[str], int]:
    m = ID_RE.match(s, i)
    if not m:
        raise ParseError(f"node id expected at {s[i:i+20]!r}")
    nid = m.group(0)
    j = m.end()
    shape = None
    for op, cl in SHAPES:
        if s.startswith(op, j):
            k = j + len(op)
            if k < len(s) and s[k] == '"':
                q = s.find('"', k + 1)
                if q < 0:
                    raise ParseError("unterminated quote")
                k = q + 1
                if not s.startswith(cl, k):
                    raise ParseError(f"shape close {cl!r} expected")
                end = k + len(cl)
            else:
                e = s.find(cl, k)
                if e < 0:
                    raise ParseError("unterminated shape")
                end = e + len(cl)
            shape = s[j:end]
            j = end
            break
    if s.startswith(":::", j):
        m2 = ID_RE.match(s, j + 3)
        if m2:
            shape = (shape or "") + s[j:m2.end()]
            j = m2.end()
    return nid, shape, j


def parse_statement(line: str):
    """Return (nodes:[(id,shape)], edges:[(src,arrow,dst)]) or raise ParseError."""
    s = line.strip()
    if "&" in re.sub(r'"[^"]*"', "", s):
        raise ParseError("& grouping not supported")
    nodes, edges = [], []
    i = 0
    nid, shape, i = parse_node(s, i)
    nodes.append((nid, shape))
    prev = nid
    while True:
        while i < len(s) and s[i] == " ":
            i += 1
        if i >= len(s) or s[i] == ";":
            break
        m = ARROW_RE.match(s, i)
        if not m:
            raise ParseError(f"arrow expected at {s[i:i+20]!r}")
        if m.group("t1"):
            arrow = f"-->|{m.group('l1').strip()}|"
        elif m.group("t2"):
            arrow = f"-.->|{m.group('l2').strip()}|"
        elif m.group("t3"):
            arrow = f"==>|{m.group('l3').strip()}|"
        else:
            arrow = m.group("a") + (f"|{m.group('pl')}|" if m.group("pl") is not None else "")
        i = m.end()
        while i < len(s) and s[i] == " ":
            i += 1
        nid, shape, i = parse_node(s, i)
        nodes.append((nid, shape))
        edges.append((prev, arrow, nid))
        prev = nid
    return nodes, edges


def parse_block(code: str) -> Dict:
    lines = code.splitlines()
    head, classdefs, tail, = [], [], []
    shapes: Dict[str, str] = {}
    order: List[str] = []
    edges: List[Tuple[str, str, str]] = []
    group_of: Dict[str, int] = {}
    groups: List[Dict] = []          # [{"id","title","explicit"}]
    cur_group: Optional[int] = None
    direction = None
    for raw in lines:
        st = raw.strip()
        if not st:
            continue
        if st.startswith("%%"):
            head.append(st)
            continue
        m = re.match(r"^(flowchart|graph)\s+(TD|TB|LR|RL|BT)\b", st)
        if m:
            direction = m.group(2)
            continue
        if st.startswith("classDef "):
            classdefs.append(st)
            continue
        if re.match(r"^(class|style|linkStyle|click)\s", st):
            tail.append(st)
            continue
        m = re.match(r"^subgraph\s+(.+)$", st)
        if m:
            if cur_group is not None:
                raise ParseError("nested subgraph")
            spec = m.group(1).strip()
            mm_ = re.match(r'^([A-Za-z0-9_\u4e00-\u9fff]+)\s*\[\s*"?(.*?)"?\s*\]$', spec)
            if mm_:
                gid, title = mm_.group(1), mm_.group(2)
            else:
                gid, title = None, spec.strip('"')
            groups.append({"id": gid, "title": title, "explicit": True})
            cur_group = len(groups) - 1
            continue
        if st == "end":
            cur_group = None
            continue
        if st.startswith("direction "):
            raise ParseError("subgraph already has direction")
        nodes, es = parse_statement(st)
        for nid, shp in nodes:
            if nid not in shapes or (shp and not shapes[nid]):
                shapes[nid] = shp or shapes.get(nid)
            if nid not in order:
                order.append(nid)
            if nid not in group_of:
                if cur_group is None:
                    # implicit group: reuse trailing implicit group or create one
                    if not groups or groups[-1]["explicit"]:
                        groups.append({"id": None, "title": " ", "explicit": False})
                    group_of[nid] = len(groups) - 1
                else:
                    group_of[nid] = cur_group
        edges.extend(es)
    if direction is None:
        raise ParseError("not a flowchart")
    return {"head": head, "classdefs": classdefs, "tail": tail, "shapes": shapes,
            "order": order, "edges": edges, "group_of": group_of, "groups": groups}


def text_width(label: str) -> float:
    label = re.sub(r"<[^>]+>", "\n", label.replace("<br/>", "\n").replace("<br>", "\n"))
    best = 0.0
    for ln in label.split("\n"):
        w = sum(13.5 if ord(ch) > 0x2E80 else 7.6 for ch in ln)
        best = max(best, w)
    return best


def node_box(shape: Optional[str]) -> Tuple[float, float]:
    if not shape:
        return 60.0, 42.0
    inner = re.sub(r":::\w+$", "", shape)
    lab = inner.strip("[](){}<>/\\\"")
    nl = lab.count("<br") + 1
    w = text_width(lab) + 34
    h = 18 * nl + 26
    if inner.startswith("{"):
        side = max(w, h) * 1.15
        return side, side
    return max(w, 60.0), h


def ranks_of(nodes: List[str], edges: List[Tuple[str, str, str]]) -> Dict[str, int]:
    succ: Dict[str, List[str]] = {n: [] for n in nodes}
    for a, _, b in edges:
        if a in succ and b in succ:
            succ[a].append(b)
    # remove back edges via DFS
    state: Dict[str, int] = {}
    fwd: Dict[str, List[str]] = {n: [] for n in nodes}

    def dfs(u):
        state[u] = 1
        for v in succ[u]:
            if state.get(v) == 1:
                continue  # back edge
            fwd[u].append(v)
            if v not in state:
                dfs(v)
        state[u] = 2

    for n in nodes:
        if n not in state:
            dfs(n)
    rank = {n: 0 for n in nodes}
    topo, seen = [], set()

    def visit(u):
        seen.add(u)
        for v in fwd[u]:
            if v not in seen:
                visit(v)
        topo.append(u)

    for n in nodes:
        if n not in seen:
            visit(n)
    for u in reversed(topo):
        for v in fwd[u]:
            rank[v] = max(rank[v], rank[u] + 1)
    return rank


def plan_bands(g: Dict) -> List[List[List[str]]]:
    """Return candidate band partitions: list of candidates, each = list of bands (node lists),
    already ordered across groups. Empty list if no safe reflow exists."""
    groups = g["groups"]
    per_group_options = []
    for gi in range(len(groups)):
        nodes = [n for n in g["order"] if g["group_of"][n] == gi]
        es = [e for e in g["edges"] if e[0] in nodes and e[2] in nodes]
        rk = ranks_of(nodes, es)
        maxr = max(rk.values()) if rk else 0
        by_rank = [[n for n in nodes if rk[n] == r] for r in range(maxr + 1)]
        rank_w = []
        rank_h = []
        for r in range(maxr + 1):
            boxes = [node_box(g["shapes"].get(n)) for n in by_rank[r]]
            rank_w.append(max(b[0] for b in boxes) + 50)
            rank_h.append(sum(b[1] for b in boxes) + 45 * (len(boxes) - 1))
        clean = []
        for r in range(maxr):
            crossing = [e for e in es if (rk[e[0]] <= r < rk[e[2]]) or (rk[e[2]] <= r < rk[e[0]])]
            if len(crossing) == 1 and rk[crossing[0][2]] == rk[crossing[0][0]] + 1 \
                    and "~~~" not in crossing[0][1]:
                clean.append(r)
        opts = []
        for k in range(0, min(len(clean), 7) + 1):
            for cuts in itertools.combinations(clean, k):
                bands, start = [], 0
                for c in list(cuts) + [maxr]:
                    bands.append(list(range(start, c + 1)))
                    start = c + 1
                w = max(sum(rank_w[r] for r in b) for b in bands) + 40
                h = sum(max(rank_h[r] for r in b) + 70 for b in bands) + 40 * (len(bands) - 1)
                opts.append(([[n for r in b for n in by_rank[r]] for b in bands], w, h))
        per_group_options.append(opts)
    # combine groups (stacked TD): limit combinations
    cands = []
    for combo in itertools.islice(itertools.product(*per_group_options), 20000):
        w = max(o[1] for o in combo)
        h = sum(o[2] for o in combo) + 50 * (len(combo) - 1)
        bands = [b for o in combo for b in o[0]]
        if len(bands) < 2 and not any(groups[i]["explicit"] for i in range(len(groups))):
            continue
        ratio = w / h if h else 9
        lonely = sum(1 for b in bands if len(b) == 1) if len(g["order"]) >= 4 else 0
        score = (abs(math.log(ratio / TARGET_RATIO)) + (3.0 * max(0.0, w - TARGET_W) / TARGET_W)
                 + 0.04 * len(bands) + 0.30 * lonely)
        cands.append((score, bands, combo))
    cands.sort(key=lambda x: x[0])
    out, seen = [], set()
    for _, bands, combo in cands:
        key = tuple(tuple(b) for b in bands)
        if key in seen:
            continue
        seen.add(key)
        out.append(bands)
        if len(out) >= 6:
            break
    return out


def valid_cross(g: Dict, bands: List[List[str]]) -> bool:
    band_of = {n: i for i, b in enumerate(bands) for n in b}
    per_boundary: Dict[int, int] = {}
    for a, arrow, b in g["edges"]:
        ia, ib = band_of[a], band_of[b]
        if ia == ib:
            continue
        if abs(ia - ib) != 1 or "~~~" in arrow:
            return False
        key = min(ia, ib)
        per_boundary[key] = per_boundary.get(key, 0) + 1
        if per_boundary[key] > 1:
            return False
    return True


def emit(g: Dict, bands: List[List[str]]) -> str:
    groups = g["groups"]
    band_of = {n: i for i, b in enumerate(bands) for n in b}
    out = list(g["head"]) + ["flowchart TD"]
    out += ["    " + c for c in g["classdefs"]]
    seen_group_title: Dict[int, int] = {}
    styles = []
    used_ids = set(g["shapes"].keys()) | {gr["id"] for gr in groups if gr["id"]}
    for bi, band in enumerate(bands):
        gi = g["group_of"][band[0]]
        gr = groups[gi]
        cnt = seen_group_title.get(gi, 0)
        seen_group_title[gi] = cnt + 1
        if gr["explicit"]:
            title = gr["title"] if cnt == 0 else f"{gr['title']}（续）"
            sid = (gr["id"] if cnt == 0 and gr["id"] else None)
        else:
            title = " "
            sid = None
        if not sid:
            k = 1
            while f"ROW{bi+1}_{k}" in used_ids:
                k += 1
            sid = f"ROW{bi+1}_{k}"
            used_ids.add(sid)
        out.append(f'    subgraph {sid}["{title}"]')
        out.append("        direction LR")
        for n in band:
            shp = g["shapes"].get(n)
            out.append(f"        {n}{shp or ''}")
        for a, arrow, b in g["edges"]:
            if band_of[a] == bi and band_of[b] == bi:
                out.append(f"        {a} {arrow} {b}")
        out.append("    end")
        if not gr["explicit"]:
            styles.append(f"    style {sid} fill:#f8fafc,stroke:#cbd5e1,stroke-width:1px,stroke-dasharray:4 3")
    for a, arrow, b in g["edges"]:
        if band_of[a] != band_of[b]:
            out.append(f"    {a} {arrow} {b}")
    out += styles
    out += ["    " + t for t in g["tail"]]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--vault", default="/Volumes/Macintosh HD_Data/obsidian")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--shot", help="write PNG screenshots of chosen reflowed diagrams")
    a = ap.parse_args()
    files = sorted((Path(a.vault) / "200_Knowledge").rglob("ba-*.md")) if a.all else [Path(f) for f in a.files]

    items = mm.collect(files)
    base = mm.render_all([it["code"] for it in items])
    jobs = []  # (item, [candidate codes])
    manual = []
    for it, r in zip(items, base):
        if not r.get("ok"):
            continue
        j = mm.judge(r["w"], r["h"])
        if not j["issues"]:
            continue
        it["before"] = (int(r["w"]), int(r["h"]), j)
        try:
            g = parse_block(it["code"])
            cands = [b for b in plan_bands(g) if valid_cross(g, b)]
        except ParseError as e:
            manual.append((it, f"parse: {e}"))
            continue
        if not cands:
            manual.append((it, "no clean cut"))
            continue
        jobs.append((it, [emit(g, b) for b in cands]))

    flat = [c for _, cs in jobs for c in cs]
    res = mm.render_all(flat, keep_svg=bool(a.shot)) if flat else []
    pos = 0
    chosen = []
    for it, cs in jobs:
        best = None
        for c in cs:
            r = res[pos]
            pos += 1
            if not r.get("ok"):
                continue
            j = mm.judge(r["w"], r["h"])
            lonely = c.count("direction LR") and sum(
                1 for blk in re.findall(r"direction LR\n(.*?)\n    end", c, re.S)
                if len([ln for ln in blk.splitlines() if ln.strip() and "-->" not in ln and "-.->" not in ln and "==>" not in ln]) == 1)
            score = (len(j["issues"]), 0.3 * lonely + abs(math.log((j["ratio"] or 0.01) / TARGET_RATIO)) - 0.5 * j["scale"])
            if best is None or score < best[0]:
                best = (score, c, r, j)
        if best is None or best[3]["issues"]:
            manual.append((it, f"best still {best[3]['issues'] if best else 'render-fail'}"
                               + (f" {int(best[2]['w'])}x{int(best[2]['h'])}" if best else "")))
            continue
        chosen.append((it, best))

    if a.shot and chosen:
        mm.screenshot([b[2] for _, b in chosen],
                      [f"{Path(it['file']).stem}-L{it['line']}" for it, _ in chosen], Path(a.shot))

    for it, (_, code, r, j) in chosen:
        bw, bh, bj = it["before"]
        print(f"FIX   {Path(it['file']).name} L{it['line']} {bw}x{bh}({bj['ratio']}) -> "
              f"{int(r['w'])}x{int(r['h'])}({j['ratio']}, s={j['scale']})")
    for it, why in manual:
        bw, bh, bj = it["before"]
        print(f"MANUAL {Path(it['file']).name} L{it['line']} {bw}x{bh} {','.join(bj['issues'])} | {why}")

    if a.apply and chosen:
        by_file: Dict[str, List] = {}
        for it, b in chosen:
            by_file.setdefault(it["file"], []).append((it["idx"], b[1]))
        for f, reps in by_file.items():
            p = Path(f)
            text = p.read_text(encoding="utf-8")
            rep_map = dict(reps)
            k = -1

            def sub(m):
                nonlocal k
                k += 1
                if k in rep_map:
                    return "```mermaid\n" + rep_map[k] + "```"
                return m.group(0)

            text = BLOCK_RE.sub(sub, text)
            p.write_text(text, encoding="utf-8")
    print(f"\nSummary: {len(chosen)} reflowed{' (applied)' if a.apply else ' (dry-run)'} | {len(manual)} need manual redesign")
    return 0


if __name__ == "__main__":
    sys.exit(main())
