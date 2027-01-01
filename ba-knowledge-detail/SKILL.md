---
name: ba-knowledge-detail
version: 2.9.9
description: 业务详细知识生成与知识沉淀主技能（编译层、业务权威主页）。输入业务名称（如"融资融券-融资偿还"、"债券质押式回购"）或已有 `ba-*.md` 路径（支持全量生成与增量保鲜两种模式），先查既有知识复用，再并行从多知识源检索实证，按自带模板生成或原位刷新可追溯、带鲜度信号、可对外共享的业务权威主页，输出到 `200_Knowledge/{一级大类}/ba-{一级大类}-{二级业务}.md`。内置「入站复用 → 多源实证 / 增量差量发现 → 引用吸收 / 增删修保鲜 → 自动化编译门禁 → 用户确认 → 写回不 fork → 索引/日志同步 → 来源退役 → 出站编译提议」闭环。成品硬红线：正文自包含、零本地双链/路径、零源码实现细节（文件名/目录/函数名/行号/代码片段）、零检索工具名与图谱统计，出处只写需求号/规则文档名/功能号/参数名/清算科目。触发词：业务详细知识、生成业务知识、业务知识手册、沉淀业务详细知识、业务详情文档、知识沉淀（业务级）、增量保鲜、知识更新、增量执行、引用吸收、自包含、去本地链接、对外共享、/ba-knowledge-detail
disable: false
---

# ba-knowledge-detail: 业务详细知识生成与沉淀

## 一、定位与三条铁律

生成**可长期保鲜、可对外共享、可复利的业务权威主页（Formal Wiki）**：`200_Knowledge/{一级大类}/ba-{一级大类}-{二级业务}.md`。

1. **引用即吸收**：正文引用的常青笔记须将实质规则融入对应章节，**禁止「详见某笔记」空壳引用**。
2. **自包含可共享**：正文与附录**零 `[[双链]]`、零本地路径、零源码细节（文件名/目录/函数/行号/代码）、零检索工具名与图谱统计**；出处只写需求号、规则文档名、功能号、参数名、清算科目。
3. **退役不删据**：被吸收的常青笔记仅加退役横幅并列清单请用户确认，**绝不自动移动/重命名/删除**。

---

## 二、工作区与工具索引（同会话首轮先读 vault `AGENTS.md` 与 `999_Meta/profile.md`）

| 项 | 路径 / 口径 |
|---|---|
| 工作区 / 模板 | `/Volumes/Macintosh HD_Data/obsidian`｜`templates/业务详细知识模板.md` |
| 输出 / 域索引 | `200_Knowledge/{一级大类}/ba-{一级大类}-{二级业务}.md`｜`{一级大类}_Index.md`（仅此处维护沉淀状态） |
| 总表与日志 | `知识地图.md`（脚本生成）+ `部门知识库入库视图.md`｜双写 `999_Meta/log.md` + `.workbuddy/memory/YYYY-MM-DD.md` |
| 词表与规范 | [taxonomy.json](./references/taxonomy.json)（26 条白名单）/ [taxonomy.md](./references/taxonomy.md) / [retrieval-playbook.md](./references/retrieval-playbook.md) / [diagram-guide.md](./references/diagram-guide.md) |
| 门禁与工具 | [validate_ba_knowledge.py](./scripts/validate_ba_knowledge.py)（必跑）｜[diff_scan.py](./scripts/diff_scan.py)｜[export_drawio.py](./scripts/export_drawio.py)｜[mermaid_measure.py](./scripts/mermaid_measure.py)｜[mermaid_reflow.py](./scripts/mermaid_reflow.py) |

---

## 三、主流程

### 1. 模式路由
- **全量生成**：输入业务名称（如 `融资融券-融资偿还`）→ 走步骤 2~7。
- **增量保鲜（已有主页默认）**：输入 `ba-*.md` 路径（可选带需求号/章节）→ 走下方 1.5 四步，跳过无关全库扫描。

### 1.5 增量保鲜四步（仅增量模式）
1. **读现状**：读目标 `ba-*.md` 的 `verified`/`updated`/`来源需求`/接口与待确认清单，核对域 `_Index.md` 与入库视图是否脱节。
2. **扫差量**：按指定范围或用 `diff_scan.py` 扫描 `100_Projects/需求分析/`、`代码逆向/` 中未收录或 `updated > verified` 的关联文档；变更点按需用 `graph_fast.py` / `fwzl-mcp` / `dbq` 定向复核。
3. **四分类处置 + 标签边界守卫**：
   - 🟢 **新增**新规则/接口/边界并追加 `来源需求` 与附录三；🔴 **删除/替换**已被取代或下线的旧口径并在变更记录注明；🟡 **修订**缺漏与不一致；⚪ **对齐**索引与入库视图计数。
   - **越界守卫**：跨品种/跨环节需求只提取归属本册主责 `一级/二级` 的规则（严格按 `taxonomy.md`），越界内容只写一句话划界指明归属册，禁复制相邻册正文。
4. **写回与门禁**：更新 `updated`（实质核验同步更新 `verified`/`code_anchor`，保持 `staleness: fresh`），追加变更记录，跑步骤 5 门禁与步骤 7 同步。

### 2. 模板与入站复用
- 读 `templates/业务详细知识模板.md`（跨多交易所启用第六章，无文本标「**未覆盖**」禁臆断「不支持」；单一市场省略并在 1.1 注明）。
- 先查 `200_Knowledge/{一级大类}/` 复用已有 `ba-*.md` 或常青笔记；`verified: null` 或 `stale` 仅作线索须回实证。

### 3. 多源并发检索 & 引用吸收
- **检索纪律**（详规见 [retrieval-playbook.md](./references/retrieval-playbook.md)）：代码核验首选 `python3 ~/.workbuddy/skills/_shared/graph_fast.py`，复杂查询再调 `codebase-memory-mcp`，0 命中走 `gbk-grep`；独立源同轮并行，同问题 ≤2~3 轮熔断；无命中标「未检索到，需人工补充」。
- **引用吸收**：将被引用常青笔记的业务事实融入正文、删尽 `[[双链]]`、改可共享出处，并将该笔记记入步骤 6 退役候选。

### 4. 编译、作图与合规红线
- **三层作图分工（像素/排布/六要素细则按需读 [diagram-guide.md](./references/diagram-guide.md)）**：
  - 顶部一图速览 / 多分支复杂流程 → **Draw.io**（`.svg`+`.drawio` 存同级 `png/`，`export_drawio.py` 导出并强检比例与 `rounded=0`）；
  - 结构化漏斗/上下分组（≤10 节点）→ **D2 + ELK**；
  - 时序图/状态机/简洁流程图 → **Mermaid**（`validate_ba_knowledge.py` 实渲不达标先 `mermaid_reflow.py --apply`，仍不达标改 Draw.io，禁仅改 `LR↔TD` 躲门禁）；
  - **Agent 可检索**：每张外置图下方必附 `> [!abstract]- 结构化语义摘要（供检索）`（禁 HTML `<details>`），附录不重复画正文已有图。
- **合规与 Front Matter 红线**：
  - 正文放结论，附录三 A~F 为可共享证据桥接（不设「检索方式」列）；严禁 `[[双链]]`、本地路径、源码实现细节、检索工具名及纠错过程叙事。
  - 必填字段：`created`、`updated`、`verified`、`confidence`（`verified`/`inherited`/`draft`）、`code_anchor`（纯业务可读格式）、`staleness`（`fresh`/`stale`/`unknown`）、`来源需求`、`tags`（严格取自 `taxonomy.json` 白名单）。

### 5. 编译门禁（exit 非 0 禁交付）
```bash
python3 /Users/wujin/.workbuddy/skills/ba-knowledge-detail/scripts/validate_ba_knowledge.py "<目标md路径>"
```
- error 必清零，warning 逐条处理或说明；人工复核两项：① 与既有结论是否冲突（冲突须写回降级不建平行新版）；② 跨市场未检索项是否标「未覆盖」。

### 6. 摘要确认、写回与来源退役
- **写前确认**：向用户输出精炼摘要（路径、涉及系统、来源鲜度、待补项、吸收与退役清单，可附 ≤2 条出站编译提议）。
- **写回不 fork**：已有目标则融合写回并追加变更记录（矛盾处标 `> ⚠️ 注意` 并降级），不建 `-v2` 平行文件。
- **来源退役**：被吸收笔记顶部自动加纯文本退役横幅（`> ♻️ 已并入 ba-{一级}-{二级}（{章节}），权威内容以主页为准；本篇保留作历史溯源，待确认后清理。`），仅用户明确同意后才精简或移入废纸篓。

### 7. 索引、日志同步与保鲜闸门
1. 更新域 `_Index.md`（🟢/🟡/🔴）与 `部门知识库入库视图.md`（跨多槽位仅主槽位计覆盖）。
2. 校验知识地图：`python3 ~/.workbuddy/skills/obsidian-karpathy-wiki__skillhub/scripts/build_overview.py --vault "/Volumes/Macintosh HD_Data/obsidian" --check --lint`（过期则提示用户确认重生成）。
3. 双写日志 `999_Meta/log.md` + `.workbuddy/memory/YYYY-MM-DD.md`；涉具体需求同步更新其 front matter。
4. **保鲜闸门**：代码/接口变更核对 `code_anchor`（落后标 `stale`）；规则推翻写回降级；仅 `fresh` 且门禁通过的手册可对外导出；同一规则 ≥2 需求复现时提议升级。
