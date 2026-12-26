---
name: obsidian-karpathy-wiki
description: Operate an Obsidian knowledge base as a persistent LLM wiki using a raw-to-source-to-wiki
  pattern. Use when Codex or another agent needs to ingest raw notes, reconcile loose
  inbox material, maintain source summaries, compile formal wiki pages, write back
  valuable query outputs, run heartbeat maintenance, lint contradictions and stale
  claims, or hand off ongoing wiki operations to another agent.
disable: false
---


# Obsidian Karpathy Wiki

## Overview

Use this skill to maintain an Obsidian vault as a persistent, compounding knowledge base instead of a passive note archive.

The core pattern is:

- raw material enters the vault
- the agent summarizes it into `sources`
- stable conclusions are promoted into formal wiki pages
- valuable query results are saved into `outputs`
- outputs can later be written back into formal knowledge

This skill is designed for an agent that does recurring maintenance, not just one-off cleanup.

Read [references/object-model.md](references/object-model.md) before restructuring a vault.
Read [references/workflow.md](references/workflow.md) before ingest, query, lint, or migration work.
Read [references/adaptation-checklist.md](references/adaptation-checklist.md) before adapting this skill to a specific user's vault.
Read [references/heartbeat.md](references/heartbeat.md) before setting up recurring maintenance behavior.

## Core Idea

Do not treat the goal as organizing files.

Treat the goal as compiling knowledge once and then keeping it current.

A good vault maintained with this skill should let the agent answer questions by reading a living wiki, not by rediscovering everything directly from raw documents every time.

## Recommended Vault Shape

Prefer this logical layering, even if physical folder names follow an existing PARA or domain layout (do not superimpose a second folder hierarchy onto an existing vault; see [references/object-model.md](references/object-model.md) for the full page-type taxonomy):

- **Raw / Inbox** — source-of-truth inputs (`raw/`, `000_Inbox/`, or project folders)
- **Sources** — evidence summaries bridging raw material and formal conclusions (either a `sources/` folder or source-traceability sections inside formal notes)
- **Formal Wiki** — compiled, durable knowledge pages + domain `_Index.md` + top-level MOC (`index.md` / `知识地图.md`) + append-only `log.md`
- **Outputs** — reusable query deliverables (`outputs/` or analysis folders), which may later be written back into formal pages
- **Governance** — vault-specific rules (`AGENTS.md` / `CLAUDE.md`) and this maintenance skill

## Operating Model

### Raw

Raw material is source-of-truth input.

Do not treat raw notes as formal knowledge by default.

Loose notes in the vault root should usually be treated as temporary inbox material and moved into a raw inbox folder unless the user explicitly wants them to remain in place.

### Sources

`wiki/sources/` is the bridge between raw material and formal knowledge.

A source page should summarize:

- what the material says
- which questions it informs
- which methods it supports
- which decisions it changes
- which principles it strengthens or challenges

### Formal Pages

Promote stable knowledge into:

- `questions/`
- `methods/`
- `decisions/`
- `principles/`

Avoid creating many thin formal pages from a single source.

### Outputs

Save high-value query results into `wiki/outputs/`.

Examples:

- syntheses
- comparison tables
- structured analysis
- decision memos
- topic briefs

Outputs are not automatically formal knowledge, but they are often new source material for future write-back.

## Core Operating Loop

### 1. Ingest

When new material appears:

1. Read the source.
2. If a loose note appears in the vault root, treat it as inbox material.
3. Move loose inbox notes to a human raw inbox folder unless the user explicitly wants them to remain in place.
4. Create or update a `wiki/sources/` page.
5. Extract only the stable upgrades:
   - question
   - method
   - decision
   - principle
   - concept
   - entity
6. Update only the few formal pages that truly benefit.
7. Update `wiki/index.md`.
8. Append a record to `wiki/log.md`.

Do not explode one source into many thin pages.

### 2. Query

When answering a user question:

1. Read `wiki/index.md` first.
2. Identify which entry source fits the question (see Entry Sources).
3. Read the most relevant question, method, and decision pages.
4. If the question is about how the system actually behaves or is implemented, consult the code-reverse entry source before answering; carry its freshness signal into the answer.
5. Read principle, concept, entity, and source pages as supporting context.
6. Produce a structured answer.
7. If the answer is reusable, save it under `wiki/outputs/`.
8. Decide whether the output should later be written back into formal pages.

### 3. Weekly Compile

Use weekly compile to:

- review the last 5-7 days of source and staging material
- extract repeated questions
- promote stable methods
- update decisions if assumptions changed
- promote principles when repeated patterns explain why methods remain valid
- update domain maps, `index.md`, and `log.md`

### 4. Lint

Check for:

- questions with no linked methods
- methods with no scenario or caveat
- decisions with stale assumptions
- principles that duplicate lower-value pages
- source pages not connected to formal knowledge
- pages that contradict each other
- stale claims superseded by newer sources
- loose notes that never entered the ingest flow
- high-value outputs that should have been written back

### 5. Backfill

Treat output folders as write-back sources.

Backfill only:

- reusable methods
- recurring questions
- strategic decisions
- principle-level lessons

Do not promote finished drafts directly into formal wiki pages.

## Habitual Compilation (Make Compounding the Default)

The skill only compounds if compilation is tied to moments that already happen — not to a manual call. Bind a minimal compile step to four existing triggers:

| Trigger | Minimal action |
|---|---|
| **After a substantive artifact** (new or heavily revised note) | Check once whether it contains a rule that transfers beyond this one case. If yes, propose one compile candidate; do not act until the user agrees. |
| **Session start** | Read the index/MOC, then note pending candidates: raw notes not yet sourced, sources not promoted, or an index lagging behind its folder. |
| **Weekly** | Batch-promote stable candidates; update decisions if assumptions changed; refresh index/MOC and log. |
| **After a reusable query answer** | Save it to outputs; flag it for later write-back, but do not promote a finished draft directly into formal pages. |

### Promotion threshold (prevents over-design)

- Promote to a formal page only when the rule **recurs in ≥2 sources/scenarios**, or the user explicitly asks.
- A single-case fact stays where it was written; do not manufacture a thin formal page for it.
- Keep source material and formal conclusions on separate pages; never collapse them.

### Proposal guardrail

- The agent proposes; the user decides. At most one or two candidates per trigger, stated in a single line.
- If the user does not respond or says no, stop. Do not auto-insert wiki links or auto-move notes.
- After any accepted compile, sync the index/MOC and append one line to the log.

> Local deployment: keep vault-specific paths, folder names, and trigger wording in a separate governance file (see Handoff Rule). Do not hardcode them here.

## Business Taxonomy Tagging (业务标签沉淀维度)

This vault has two orthogonal dimensions: **folders = system/module** (the PARA layer), **tags = trading business** (the taxonomy layer). Folders answer "where it lives"; tags answer "which business it serves". Never turn a tag into a folder — keep both dimensions.

### Tag schema (no new front-matter fields)

Encode the business taxonomy as native Obsidian hierarchical tags **inside the existing `tags` array**, using `一级大类/二级业务`:

```yaml
tags: [业务知识, 融资融券/融资偿还, 融资融券/融券偿还]
```

A note may carry more than one taxonomy tag. Free-form tags (e.g. `直接还款`, `QFII`) stay as they are — the taxonomy tag is additive, not a replacement. **Always use 一级 + 二级 as a pair** — the same 二级 (`保证金`, `违约处置`) appears under two different 一级, so a bare 二级 name is ambiguous.

### Vault taxonomy (5 一级 × 24 组合)

> Authoritative table, superseding all earlier taxonomies (including the former 8 一级 × 16 二级 table, the 5 × 18 revision and the 5 × 25 revision of 2026-12-18 morning). Do not use legacy values — the self-nested `股票质押/股票质押` and `约定购回/约定购回` values are retired, and 融资融券's 10-value action list was restructured to 9 lifecycle values on 2026-12-18.

| 一级大类 | 二级业务 | 条数 |
|---|---|:-:|
| 融资融券 | 融资交易 / 融资偿还 / 融券交易 / 融券偿还 / 担保品与保证金 / 券源管理 / 履约管理 / 额度与集中度 / 违约处置 | 9 |
| 转融通 | 转融资 / 转融券 / 保证金 | 3 |
| 股票质押 | 初始交易 / 购回交易 / 履约管理 / 额度与集中度 / 违约处置 / 数据报送 | 6 |
| 约定购回 | 初始交易 / 购回交易 / 履约管理 / 额度与集中度 / 违约处置 | 5 |
| 股权激励 | 自主行权 / 行权融资 | 2 |

The 25 valid `一级/二级` combinations:

```text
融资融券/融资交易  融资融券/融资偿还  融资融券/融券交易  融资融券/融券偿还
融资融券/担保品与保证金  融资融券/券源管理  融资融券/履约管理
融资融券/额度与集中度    融资融券/违约处置
转融通/转融资      转融通/转融券      转融通/保证金
股票质押/初始交易  股票质押/购回交易  股票质押/履约管理  股票质押/额度与集中度
股票质押/违约处置  股票质押/数据报送
约定购回/初始交易  约定购回/购回交易  约定购回/履约管理  约定购回/额度与集中度
约定购回/违约处置
股权激励/自主行权  股权激励/行权融资
```

> **Boundary rules that decide ambiguous cases** (mirror of `ba-knowledge-detail` tagging rules 8–11): no settlement → `履约管理` (so 展期 and 延期购回 go here, never 购回交易); passive closure / penalty / overdue → `违约处置` only; anything changing available margin or eligible collateral → `担保品与保证金`; supply side (`券源管理`) is separate from the client-side `融券交易`.

### Tagging rules

1. **Use only the 25 combinations above.** Never invent a 一级/二级 value. If a note fits none, add no taxonomy tag and log the gap — do not force-fit or downgrade to a near match.
2. Multi-tag when a note spans products (e.g. a repayment rule covering both financing and securities lending gets `融资融券/融资偿还` + `融资融券/融券偿还`; a product homepage covering the whole contract lifecycle tags each covered stage, e.g. `股票质押/初始交易` + `股票质押/购回交易` + `股票质押/履约管理` + `股票质押/额度与集中度` + `股票质押/违约处置`).
3. Cross-business knowledge (风控 / 清算 / 接口架构 / 报送 / 查询) that fits no trading product: no taxonomy tag; it stays discoverable via folder + existing tags. A note whose subject is reporting, reconciliation, querying or migration must not borrow a product tag even when it mentions that product.
   - **Product-specific vs cross-product (added 2026-12-18)**: the test is "would this rule still hold if you swap the product?". If not, it is product-specific → tag `数据报送` under that product (e.g. the 沪/深 fallback-value difference in the Shenzhen margining report only holds for 股票质押). If it still holds, it is cross-product → no taxonomy tag, file under `接口与报送/` (e.g. `中证报送信创化与柜台接口扩位规范`).
   - **No tense or subject-matter 二级 (settled 2026-12-18)**: a 二级 slot holds a business action or a step in the contract lifecycle — not a phase of time ("migration / evolution") and not an account or settlement subject ("special account and fund ownership"). Phase-based content retires when the project ships, so it must not consume a taxonomy slot; it lives in its own project domain, and only its evergreen rules are promoted into `200_Knowledge/`. Subject-matter content goes to `接口与报送/` with free tags only. A 26th combination `股票质押/迁移演进` existed for a few hours on 2026-12-18 and was withdrawn the same day for exactly this reason.
4. Tag at **ingest** (source summary) and re-check at **promotion** (formal wiki page). Lint flags formal pages with invalid or missing taxonomy tags.
5. Never use taxonomy tags to rename or replace the domain folders.

> Operator data: the table above is this vault's authoritative taxonomy; keep it in sync with the generator's whitelist (`scripts/build_overview.py`) and the knowledge-sedimentation skill (`ba-knowledge-detail`). When adapting the skill to another vault, replace the table only — keep the schema and rules.

## Visual Overviews (一图速览)

A MOC that is only tables is scanned late. Put one generated Mermaid overview at the very top of the MOC, before the domain tables, so a reader sees the whole shape in one glance.

### Generation rule (single source of truth)

- The diagram is **generated**, never hand-edited. Its only inputs are note front matter (`tags`) and folder layout (`200_Knowledge/<domain>/`).
- Wrap it in `<!-- OVERVIEW:START -->` / `<!-- OVERVIEW:END -->` markers. The generator replaces only the marked block and leaves the rest of the MOC untouched.
- The generator must be idempotent: same inputs → same output, no timestamp churn.
- Coverage counts come strictly from hierarchical taxonomy tags (`一级/二级`) in `tags`. Free-form tags do not count — if a note is claimed in a view but lacks the taxonomy tag, the diagram reports the gap rather than the claim. Surface such mismatches to the user for decision; do not silently patch note front matter.
- Show two axes in one diagram: **domain folders** (system/module) and **business tags** (trading product), because they are orthogonal. Mark covered vs uncovered with text symbols (● / ○), not color alone.

### Refresh trigger

Bind regeneration to the existing compile moments, not to a manual call:

| Trigger | Action |
|---|---|
| After a note is promoted/updated with new tags | Regenerate the overview in the same pass; if it changed, append one line to the log. |
| Session start (startup check) | Run the generator in `--check` mode; if it reports OUTDATED, regenerate and mention it. |
| Weekly compile | Regenerate after batch promotions; verify the diagram matches the domain tables below it. |

> Local deployment: the generator script path, vault path, and target MOC filename belong in the operator layer (governance file), not here. Keep this section path-free.

## Export to Department Knowledge Base (入部门库)

When a formal wiki page is destined for an external/department knowledge base, apply three rules at compile time:

1. **Taxonomy alignment** — use only the exact 一级/二级 values from the vault taxonomy. The department KB may require additional metadata (owner, source demand id, review status); fill it at compile time, not at export time.
2. **Self-contained source** — the note must stand alone without Obsidian wiki links. Write source demand ids (e.g. `R26xxxxxxxx`) and origin references into the body text, not only in `[[双链]]`. Wiki links break on export; explicit ids do not.
3. **Ready-state tracking** — track export readiness (e.g. `🟢 已沉淀` / `🟡 待补来源` / `🔴 业务空白`) in a single department-KB view note listing notes + source ids + status, so the department KB can be filled category by category without duplicating state fields in every note's front matter.

> Do not bulk-export automatically. The agent maintains the view and the per-note metadata; the user decides what and when to submit.

## Code-Reverse Freshness (代码逆向保鲜)

Reverse-engineered notes are point-in-time snapshots of a codebase, not durable knowledge. Treat them as source material: a snapshot may feed a formal wiki page, but must never be exported as-is. A note that cannot answer "which code version is this about?" is unverifiable and must not be used as evidence.

### Three required metadata fields

| Field | Meaning | Update rule |
|---|---|---|
| `code_anchor` | codebase + branch/snapshot + anchor date, e.g. `repo@branch/YYYY-MM-DD` | Set at generation; only a re-reverse against a newer snapshot may change it |
| `verified` | date the knowledge content was last evidence-checked | Update only on real content verification — never on tag edits or formatting changes |
| `staleness` | `fresh` / `stale` / `unknown` | `stale` when the anchor lags the current graph snapshot beyond the freshness window; `unknown` when no anchor exists |

> `updated` tracks any file edit (including tagging) and must not be used as a proxy for knowledge freshness. `verified` is the trustworthy signal.

### Three gates

1. **Change gate** — after a code merge or graph rebuild, compare each note's `code_anchor` against the new snapshot. Lagging → mark `stale` → re-reverse → write the result back into the original note; never create a parallel "new version" note.
2. **Requirement gate** — when a review minute or requirement text changes, check linked knowledge. If a conclusion is overturned, write it back into the original note and downgrade evidence state (🟢 → 🟡) pending re-verification.
3. **Export gate** — only `fresh` + evidence-backed notes may enter the department KB. Notes with `unknown` anchors are excluded until anchored.

> Local deployment: keep the freshness window, graph-snapshot lookup, and vault-specific field spellings in the operator layer. Do not hardcode local paths or project names here.

## Entry Sources (知识库入口来源)

A vault can have more than one legitimate entry point. Do not assume the formal wiki is the only way in: a question about how code actually behaves is better answered from a code-reverse note than from a compiled summary — provided the note's freshness is checked first.

### Source hierarchy

| Entry source | Best for | Authority | Freshness signal |
|---|---|---|---|
| Formal wiki (domain indexes / MOC) | Compiled, cross-case conclusions | High for stable rules | `verified` |
| Code-reverse notes | What the code actually does at a point in time | High for implementation detail, **only within its anchor** | `code_anchor` + `staleness` |
| Raw notes / query outputs | Uncompiled material and reusable artifacts | Low until promoted | none |

### Query rules

1. **Match the question to the source** — "what is the rule" → formal wiki; "how is it implemented / where is the code / what does the code do" → code-reverse entry first, then cross-check the formal wiki.
2. **Carry freshness into the answer** — when citing a code-reverse note, state its anchor date and staleness. A `stale` snapshot must be labelled as possibly outdated, never presented as current truth.
3. **Snapshots are source material, not conclusions** — promote a verified reverse-engineering finding into the formal wiki; do not treat the snapshot as durable knowledge or export it directly.
4. **Write back, don't fork** — if a reverse-engineering run overturns a formal conclusion, edit the original formal page; never create a parallel "new version" note.
5. **Maintain an entry index** — keep one index per code-reverse source directory listing each note, its anchor, freshness, and business tag, so queries can locate the right note without reading every file.

> Local deployment: register the actual vault directories and their index files in the operator layer. Do not hardcode local paths here.

## Heartbeat Rule

Heartbeat means recurring maintenance bound to the four triggers above (not empty status pings), plus periodic lint checks (`--check` / `--lint`) for orphan pages, missing tags, stale assumptions, contradictions, and un-promoted outputs. Heartbeat should lead to direct maintenance work or a concrete findings note (see [references/heartbeat.md](references/heartbeat.md)).

## Publishing Safety

When publishing or sharing this skill:

- do not hardcode a specific local path
- do not include private automation ids
- do not include personal account names or bot nicknames
- do not assume the output folder must use one particular language name
- keep user-specific rules in a separate private operator layer if needed

## Writing Rules

- Use Markdown only.
- Use YAML frontmatter on formal pages.
- Use Obsidian wiki links.
- Keep source material distinct from formal conclusions.
- Prefer durable formal page titles over date-based titles.
- Treat loose root notes as temporary inbox material.

## Handoff Rule

This skill is suitable as a public foundation for persistent Obsidian wiki maintenance.

For a private deployment, pair it with a separate vault-specific governance file that defines:

- the actual vault path
- exact folder names
- any automations or heartbeat schedule
- user-specific output folders
- domain-specific operating rules
