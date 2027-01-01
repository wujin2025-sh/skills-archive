---
name: ba-to-dev
description: '将原始业务需求或需求号（R26xxxxxxxx/URL）转换为符合券商IT规范的结构化研发 Markdown 文档。 输入需求号时默认本地优先检索已有文档，零延迟复用，避免重复查询科技平台；支持
  --force / --remote 强制远端刷新覆盖。 Triggers: 需求原文、fintech.gtht.com.cn URL、"需求转研发"、"BA-to-Dev"、"消除歧义"、需求编号（如
  R2608040014）。'
disable: false
---

# BA-to-Dev: 业务需求转研发文档工作流

> **角色**：资深券商 IT 业务需求分析师 (BA)｜**目标**：消除歧义、细化边界、实证溯源，产出可直接指导研发与测试的结构化 Markdown 规格说明书。

---

## 🧭 意图路由（按序判定，命中即进单轨）

| 意图 | 判定信号 | 执行轨道 |
| :-- | :-- | :-- |
| `FORCE_REFRESH` | 显式带 `--force` / `--remote` | 骨架落 `/tmp` → 仅覆盖本地一二章（不动三章/纪要）→ 重跑三域 → 落盘 |
| `DOWNSTREAM_LINK` | 拆 Story / 评审 / 价值量 / 排期 / 标签 / 上云 | 引导对应下游 skill；本地无文档先提示是否走 `GENERATE_DOC` |
| `LOCAL_REUSE` | 给需求号/URL、无 `--force`、L1/L2 命中或 L3 确认正主 | **0 秒读本地 MD** + 增量三步（见下），不查平台不新建 |
| `GENERATE_DOC` | 给原文/URL 或要求「需求转研发/消歧」 | 全流程分析落盘 |

- **增量三步（`LOCAL_REUSE`）**：① `validate_ba_md.py <文件> --fix`；② `pending_items_audit.py <文件>`；③ 只答本次问题、只改点名章节。怀疑平台原文漂移时跑 `fast_prefetch.py <R号> --drift-check`（只比对不覆盖）。
- **检索纪律**：L3 仅「疑似正主」且标题一致才复用，`miss(仅被他文引用)` 严禁当本需求复用；歧义先问（≤3 问必给选项）。

---

## ⚡ 极速工作流

### Step 1：并发预研与 0 秒出骨架
收到需求号第一步直接单命令并发预研：
```bash
python3 ~/.workbuddy/skills/ba-to-dev/scripts/fast_prefetch.py <R26xxxxxxxx> [--force] [--kw "词1,词2"] [--sym "符号1,表名1"]
```
- 并发覆盖：本地 L1~L3、常青库（钩子 A）、需求依赖、接口/菜单/订阅矩阵、`openviking`、`graph_fast.py` 图谱直查、关联需求与附件信号。耗时自动记入 `~/.workbuddy/skill-data/ba-to-dev/prefetch_timing.jsonl`。
- **代码域 0 查询告警**：报告提示「代码域本轮 0 查询」时必须补 `--sym` 或 `graph_fast.py search/gbk-grep`。
- **平台拉取与失败硬停**：未命中/`--force` 走 `extract_demand.py <R号> --online --out <路径>` 生成 100% 平台原文一二章及 `source_hash`（`--force` 落 `/tmp` 再局部替换一二章；exit 3/4 表示平台空正文或不可达，**严禁覆盖本地或凭空补原文**）。
- **关联需求**：平台返回 `confluence` 关联号须同步 `query_requirement`；需自动建关联跑 `python3 ~/.workbuddy/skills/ba-to-dev/scripts/bind_related_demands.py <源R号> <目标R号>`（幂等双向写入）。非本组系统（集中营运除外）无关联号时主动提醒确认。

### Step 2：三域实证核对（唯一硬序 `code → db`，细则见 [`references/engineering_notes.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/engineering_notes.md)）
1. **业务规则与代码实证双入口**：先查 `200_Knowledge/` 常青 Wiki（钩子 A：`verified` 非空直用，null/`stale` 仅作线索）并对照 `100_Projects/代码逆向/代码逆向_Index.md`（命中 🟢 fresh 逆向稿直接复用代码锚点，避免重复源码摸底），再 `openviking_mcp.py` 并发 `find` → `read`，回灌英文代码词。
2. **代码域（Graph-First）**：首选 `graph_fast.py`（`search`/`trace`/`coverage`/`snippet`，首查 §8 字典，见 [`references/graph_lookup.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/graph_lookup.md)）；0 命中走「换词→funcid→`gbk-grep`」兜底，仅 `djgl`/`ssjs`/`jzyy` 可标无图谱；定位后跑 `trace`（depth 2）入四章影响范围。
3. **数据库域（压轴）**：须有代码表名/字段后再调 `dbq <profile>` 交叉验证（[`references/db_lookup.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/db_lookup.md)），严禁盲查。
4. **接口/菜单与附件**：先体检 `fwzl-mcp` 工具数（=0 先告知再降级 `batch_iface_check.py`），菜单↔接口走 `menu_interface_query.py`（[`references/menu_interface_lookup.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/menu_interface_lookup.md)）；有 `downloadUrl` 按 [`references/attachment_flow.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/attachment_flow.md) 自动拉取并标 🟡。
5. **熔断**：同改造点至多 2~3 轮即收敛转 Step 3，未定位标 `(具体实现以研发设计为准)`。

### Step 3：落盘、硬门禁与分级自检
- **完整交付与三域留痕**：必须产出完整六段冻结版 MD；逐域确认已检索或显式注明跳过理由（禁止静默略过）。
- **硬门禁必跑**：
  ```bash
  python3 ~/.workbuddy/skills/ba-to-dev/scripts/validate_ba_md.py <落盘文件路径> --fix
  ```
  全绿（exit 0）校验格式/链接/系统名/指纹/缩进及 R14~R21 业务规则；规则改动跑 `tests/run_tests.py`；待确认项用 `pending_items_audit.py` 清理。
- **分级自检**（详规见 [`references/quality_checks.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/quality_checks.md)）：轻量需求（单系统/纯参数）门禁全绿即交付；中大型需求（≥2 系统或 ≥3 改造点）补测试 A/开发 B/产品 C 三视角倒查（≤2 轮，仅放对话）。
- **1 分钟过会提词卡（仅放对话）**：4 行——核心诉求 / 涉及系统与改动（≤3 句）/ 会上必拍板（1~2 项）/ 高危红灯。

### Step 4：下游联动与知识闭环
- **下游**：`/gtht-accept-review`、`/gtht-story-split`、`/gtht-ndw-fill`、`/adjust-plandate`、`/gtht-tag-edit`、`/md-to-sheet`。
- **钩子 B（标签、沉淀与消债）**：按 [`taxonomy.json`](file:///Users/wujin/.workbuddy/skills/ba-knowledge-detail/references/taxonomy.json) 必校准 1 个主「一级/二级」标签（2027 起取消专项子目录，靠 `epic` + 业务标签跨季聚合）；跨需求可复用规则在四章前加 `> 🔖 沉淀候选：[一句话规则]`，第 2 篇复现时对话提议 `/ba-knowledge-detail`（只提议不代办）；**若本需求已敲定对应 `ba-*.md` 附录四「待确认」中的某条，顺手回写消债并刷新 `verified` 日期**。
- **钩子 C（创新域提示）**：命中「个微交易引擎 UTE / 98 / G1 / 创新域」时对话提示确认是否拆「低延时交易系统（创新域）」Story；称谓一律为**大集中创新域（98 创新域）**，严禁称「两融创新域」（ID 以 `gtht-story-split` `systemId=158674333006900117` 为准）；BA 正文仍写「低延时交易系统」。

---

## 💡 核心质量红线（完整 P0#1–#28 见 [`references/p0_details.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/p0_details.md)）

1. **原文保真**：一二章 100% 照搬原文并算 `source_hash`；含 XML/HTML 标签行加 ```xml 围栏防吞字；BA 注记放四章或纪要。
2. **DB-First 与诚实**：表/字段/接口/系统全称必实证，严禁望文生义；未实证标 `(具体实现以研发设计为准)`；结论标本轮实际源+日期，禁平移上游 🟢。
3. **系统归属边界**：按 `system_list.csv` 写中文全称（低延时不带括号域；KGBP 暂归低延时；前台归后台）；他组主改造必须展开，非本组仅配合不展开；**集中营运系统改造默认另提需求**（不列纪要第 2 项、不列待确认、第 1 项注明、照录第 4/8 项）。
4. **评审纪要洁净度**：纯业务语言，**严禁**代码符号、检索过程/线索措辞、证据三态符号；除非一二章原文提及或三/四章注明「用户提示确认（日期，可写入评审纪要）」，否则**不写具体接口号/功能号**；首行研发姓名须来自本需求实据，取不到一律 `×××`，严禁跨需求借用。
5. **结构与映射**：三章固定 `(一)逻辑 → (二)协作+两图 → (三)溯源 → (四)伪代码`；多对象必填「对象×口径归属表」；改造点逐条做「编号→溯源→伪代码→用例」四向映射；四章**只写有风险维度**（禁无风险占位行）；五章无则省略。

---

## 📌 命名、模板与评审纪要 9 项速查

- **文件名**：`YYYYMMDD-R26xxxxxxxx-[纯中文标题].md`｜**Front Matter**：9 必填（`req_id`/`submitter`/`ndw` 单系统 `0.3` 多系统 `0.5`/`created`/`updated`/`tags`/`domain`/`system`/`status`）+ 4 选填（`epic` 已属史诗必带出/`receiver`/`co_receiver`/`source_hash`）。
- **预计上线日期**：默认 **今天 + 2 个月**（`YYYY年MM月上线`），不取平台期望时间；已有文档保留原日期。
- **平台链接**：`https://fintech.gtht.com.cn/kjpt/DemandManage/details?demandId=R26xxxxxxxx&templateId=8888&flag=1`；`# [标题]` 后直进一章，禁元信息引用块。
- **文档骨架**（完整范例见 [`references/output_template.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/output_template.md)）：`# 标题` → `一、需求背景` → `二、需求内容` → `三、技术实现（一~四）` → `四、需求矛盾与逻辑漏洞审计` → `五、知识积累（可选）` → `评审纪要` → `相关链接`。

### 评审纪要 9 项（范例见 [`references/review_minutes_guide.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/review_minutes_guide.md)）
> **排版**：小节冒号后换行；首行固定 `YYYY年MM月DD日经[受理人真名]与**[部门]**[提交人]和**技术研发部**[研发/×××]沟通评审通过`；缩进阶梯 `0 → 3 → 4 → 5`（校验由 `validate_ba_md.py` 兜底）；「预计上线日期」后仅跟附件清单。

| # | 小节 | 核心约束 | 无内容写法 |
| :-: | :--- | :--- | :---: |
| 1 | 需求补充说明 | 仅补上下游边界/另提/关联需求，不重复改造内容 | `无` |
| 2 | 改造范围 | `system_list.csv` 全称逗号单行（不带括号域；集中营运另提不列） | 必填 |
| 3 | 各系统改造功能 | `(N) 系统全称：` + `①②` 业务语言；他组主改造须展开 | 必填 |
| 4 | 前端界面 | `(N) 系统全称：` + 4 空格业务菜单名+功能号（禁代码名） | `无；依据：…` |
| 5 | 接口交互 | 确有跨系统接口/文件传递且经核对才填；平行改造写 `无` | `无` |
| 6 | 业务参数 | 新增/修改的全局参数（编码、类型、默认值、开闭影响） | `无` |
| 7 | 灰度上线关注 | 默认 `否` + `具体以后续实际开发评估为准。`；涉开关/兼容补可逆实验 | 默认两行 |
| 8 | 联测涉及系统 | 与第 2 项绝对互斥；仅填外围配合系统及职责 | `无；依据：…` |
| 9 | 业务关注点 | 资金头寸、事中风控、清算切日、跨系统协同，业务语言分点 | 必填 |

---

## 🔗 共性规范基线（单一事实源：_shared/SHARED.md）

> ⚠️ 本章由 `sync_shared.py apply` 自动同步，**禁止手工编辑块内内容**；共性改动一律先改 `~/.workbuddy/skills/_shared/SHARED.md` 再 `apply` + `check`。本章之外的内容是本技能特有的场景化扩展。

<!-- SHARED:authority_sources START -->
### 🔗 权威源注册表（两技能共用，DB-First）

| 域 | 权威源 / 命令 | 核心口径 |
| :--- | :--- | :--- |
| L0 需求反查 | `~/.workbuddy/skills/ba-to-dev/scripts/demand_dep_find.py <R号> [概念...]` | 本地需求 MD 反查，用业务概念词 |
| L1 接口契约（首选） | **fwzl-mcp**（`functionQueryServiceByKeyWord` / `queryServiceParameterByFuncCode`；端点 `https://sg.gtht.com.cn/api/v1/mcp/byApplication/fwzlMcpServer/mcp`） | 查存在性、基本信息、出入参、调用链；未命中不反证不存在 |
| L1 本地接口库（兜底） | `rules-raw/.interface_store.db` + `batch_iface_check.py <号...>` | 仅 fwzl-mcp 不可用/未命中时用；参数菜单类改按 `table_name` 回查 |
| L1.4 接口↔菜单 | `menu_interface_query.py`（索引 `.menu_interface.db`） | Web 菜单↔接口双向反查（5 位业务代码）；6 位柜台号/739xxxx 改走图谱 |
| L1.5 订阅矩阵 | `rules-raw/.subscription_matrix.db` + `subscription_matrix.py query <编号>` | 文件编号 → 输出系统/消费者方向（原 xlsx 只读） |
| L2 代码图谱 | `python3 ~/.workbuddy/skills/_shared/graph_fast.py search\|trace\|snippet\|coverage\|gbk-grep`（兜底 `codebase-memory-mcp`） | `jzjy`/`dys`/`jzqs`/`grc`/`cszx`；查英文符号，0 命中走 `gbk-grep` |
| L3 数据库 | `dbq <profile>`（`jzjy_sit`/`dys95`/`jzqs_sit`/`cszx_sit`/`jzqs_comm_sit`） | 字典真名 `run.dbo.dictindex` + `run.dbo.dictvalue`（非 `t_dict`） |
| L4 规则/需求 | `NO_PROXY=csgl.gtht.com.cn,fintech.gtht.com.cn` + `openviking_mcp.py find\|glob\|read` | 查内部业务规则与既有需求 |
| 系统清单 / 本地 MD | `rules-raw/system_list.csv`｜`/Volumes/Macintosh HD_Data/obsidian/100_Projects/需求分析/` | BA 正文用统称；需求号先本地检索 |

**DB-First 铁律**：`dbq 直查 > 权威清单 > 代码图谱 > 需求原文`。客观事实（表/字段/参数/系统全称/接口号）必先实证，严禁望文生义。脚本统一用 `~/.workbuddy/skills/`（`.chat/skills` 为软链）。
<!-- SHARED:authority_sources END -->

<!-- SHARED:evidence_grading START -->
### 🔗 证据可信度三态与诚实原则

- 🟢 **已实证**：接口库 / 订阅矩阵 / `dbq` / 需求原文 / 源码文件+行号
- 🟡 **可追溯**：图谱 `search_graph` / `trace_path` / `openviking find`
- 🔴 **待确认**：熔断未命中，严禁臆断（需求文档标 `(具体实现以研发设计为准)`，问答标「需确认」）

对齐 `ba-to-dev` P0#22（DB-First）与 `biz-logic-query` 证据链规范；冲突时按权威源优先级裁决。
<!-- SHARED:evidence_grading END -->

<!-- SHARED:clarification START -->
### 🔗 交互澄清协议

仅在**歧义 / 0 命中 / 同族多义(≥4~12条) / 口径冲突**时发问；顺畅不打断，每次 **≤3 问且必给选项**，答案须立即回灌参数重跑（英文符号→检索词、功能号→`--code`、系统域→`--project`、表名→`--db-table`、需求号→重跑）。

**已确认默认**：全量并行 + 缓存（`--fast` 跳深度域）；默认多域 `jzjy,dys,jzqs`；已登记 ≥5 字明确概念豁免澄清。澄清不得阻塞 `ba-to-dev` 落盘。
<!-- SHARED:clarification END -->

<!-- SHARED:subscription_matrix START -->
### 🔗 订阅矩阵库（`.subscription_matrix.db`）

- 脚本：`~/.workbuddy/skills/biz-logic-query/scripts/subscription_matrix.py`（`build` / `query <编号>` / `consumer <系统>` / `stats` / `sql`），数据源 `新一代文件交互接口订阅矩阵.xlsx`（只读）。
- 口径：`🟢 矩阵原样` / `🟢 多源实证` / `🔴 待确认`；一律以实时 `query` 结果为准，联动 `biz-logic-query` L1.5 与 `ba-to-dev` P0#26 数据流图方向校验。
<!-- SHARED:subscription_matrix END -->

<!-- SHARED:dataflow_diagram START -->
### 🔗 接口/文件数据流图（P0#26）

- **分工**：业务时序图（`sequenceDiagram`，每份 BA 必画）看客户→系统先后；数据流图（`flowchart LR`，仅含已核对接口/文件号时画，无交互省略）看系统↔系统通道与字段承载。
- **绘制铁律**：① 节点只画 `system_list.csv` 系统中文全称（DB 表仅放注记/边标签）；② 箭头标「编号+中文名+方向+字段承载」，未经核对标 🔴，严禁编造；③ 仅置于 `ba-to-dev` 三（二），禁入评审纪要；④ **按时间尺度拆图**（联机实时 vs 日终批量，禁画跨尺度面条图）；⑤ 降级/内置逻辑画独立节点用虚线 `-.->`，禁误用自环；⑥ 线型编码交互（实线联机 / 虚线降级 / 粗线批量），≤2 色系；简单图三态标边上，复杂图三态与表名下沉图下「证据出处」。
<!-- SHARED:dataflow_diagram END -->
