# ba-to-dev × biz-logic-query 共性基线（Single Source of Truth）

> **用途**：两个技能共用的规范**只在本文件维护**。`sync_shared.py apply` 会把每个 `<!-- SHARED:<id> START/END -->` 块推送到两份 `SKILL.md`，保证技能被加载时内嵌完整规范、无外链依赖。
> **禁止**：直接在任一 `SKILL.md` 内手工编辑共性块（下次 `apply` 会被覆盖）。共性改动一律先改本文件。
> **范围**：`ba-to-dev`（BA 需求→研发文档）、`biz-logic-query`（业务逻辑问答+证据链）。其他技能可引用，但不纳入强同步。
> **版本**：v1.0 / 2026-11-13 / 维护者：吴进

---

### authority_sources｜权威源注册表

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

---

### evidence_grading｜证据可信度三态

<!-- SHARED:evidence_grading START -->
### 🔗 证据可信度三态与诚实原则

- 🟢 **已实证**：接口库 / 订阅矩阵 / `dbq` / 需求原文 / 源码文件+行号
- 🟡 **可追溯**：图谱 `search_graph` / `trace_path` / `openviking find`
- 🔴 **待确认**：熔断未命中，严禁臆断（需求文档标 `(具体实现以研发设计为准)`，问答标「需确认」）

对齐 `ba-to-dev` P0#22（DB-First）与 `biz-logic-query` 证据链规范；冲突时按权威源优先级裁决。
<!-- SHARED:evidence_grading END -->

---

### clarification｜交互澄清协议

<!-- SHARED:clarification START -->
### 🔗 交互澄清协议

仅在**歧义 / 0 命中 / 同族多义(≥4~12条) / 口径冲突**时发问；顺畅不打断，每次 **≤3 问且必给选项**，答案须立即回灌参数重跑（英文符号→检索词、功能号→`--code`、系统域→`--project`、表名→`--db-table`、需求号→重跑）。

**已确认默认**：全量并行 + 缓存（`--fast` 跳深度域）；默认多域 `jzjy,dys,jzqs`；已登记 ≥5 字明确概念豁免澄清。澄清不得阻塞 `ba-to-dev` 落盘。
<!-- SHARED:clarification END -->

---

### subscription_matrix｜订阅矩阵库

<!-- SHARED:subscription_matrix START -->
### 🔗 订阅矩阵库（`.subscription_matrix.db`）

- 脚本：`~/.workbuddy/skills/biz-logic-query/scripts/subscription_matrix.py`（`build` / `query <编号>` / `consumer <系统>` / `stats` / `sql`），数据源 `新一代文件交互接口订阅矩阵.xlsx`（只读）。
- 口径：`🟢 矩阵原样` / `🟢 多源实证` / `🔴 待确认`；一律以实时 `query` 结果为准，联动 `biz-logic-query` L1.5 与 `ba-to-dev` P0#26 数据流图方向校验。
<!-- SHARED:subscription_matrix END -->

---

### dataflow_diagram｜接口/文件数据流图

<!-- SHARED:dataflow_diagram START -->
### 🔗 接口/文件数据流图（P0#26）

- **分工**：业务时序图（`sequenceDiagram`，每份 BA 必画）看客户→系统先后；数据流图（`flowchart LR`，仅含已核对接口/文件号时画，无交互省略）看系统↔系统通道与字段承载。
- **绘制铁律**：① 节点只画 `system_list.csv` 系统中文全称（DB 表仅放注记/边标签）；② 箭头标「编号+中文名+方向+字段承载」，未经核对标 🔴，严禁编造；③ 仅置于 `ba-to-dev` 三（二），禁入评审纪要；④ **按时间尺度拆图**（联机实时 vs 日终批量，禁画跨尺度面条图）；⑤ 降级/内置逻辑画独立节点用虚线 `-.->`，禁误用自环；⑥ 线型编码交互（实线联机 / 虚线降级 / 粗线批量），≤2 色系；简单图三态标边上，复杂图三态与表名下沉图下「证据出处」。
<!-- SHARED:dataflow_diagram END -->

---

### sync_protocol｜共性同步协议（开发态规范，不注入运行态 SKILL.md）

> 2026-11-21 瘦身：本节仅在修改共性块时由开发者/维护者查阅，不再作为 `SHARED` 块同步注入两份运行态 `SKILL.md`（两份 `SKILL.md` 的章首提示已保留 `_shared/SHARED.md` 与 `sync_shared.py` 指针）。

### 🔄 共性同步协议（后续优化 SKILL 时必执行）

**共性项清单**（改动任一即视为「共性改动」，必须双技能同步）：

| # | 共性项 | 块 ID |
| :--- | :--- | :--- |
| 1 | 权威源路径 / profile / CBM 项目名 / 字典表真名 / DB-First 优先级 / 软链接约定 | `authority_sources` |
| 2 | 证据可信度三态与诚实原则 | `evidence_grading` |
| 3 | 交互澄清协议与已确认字典 | `clarification` |
| 4 | 订阅矩阵库路径 / 命令 / A37 结论 / 联动方式 | `subscription_matrix` |
| 5 | 接口/文件数据流图两图分工与 6 铁律 | `dataflow_diagram` |
| 6 | 业务概念 → 英文标识符 / 表名词映射、实测字典中的**跨技能通用结论**、共享脚本路径、复盘固化机制 | 见 `shared_registry.json` 的 `constants` |

**执行动作（智能体在任一次技能优化收尾时必做）**：

1. **判定**：本次优化是否触及上表任一项或 `constants` 中的共享常量？否 → 只改本技能，无需同步。
2. **改源**：改 `~/.workbuddy/skills/_shared/SHARED.md` 对应块（必要时同步 `shared_registry.json` 的 `constants`）。**不要直接改两份 SKILL.md 的共性块**。
3. **推送 + 校验**：
   ```bash
   P=/Users/wujin/.chat/runtimes/darwin-x64/python/versions/3.13.12/bin/python3
   S=~/.workbuddy/skills/_shared/sync_shared.py
   $P $S apply && $P $S check
   ```
   `apply` 自动备份并把块推送到两份 `SKILL.md`；`check` 有任何漂移返回退出码 1，**未通过不得结束本轮**。
4. **复盘留痕**：按「技能完成复盘机制」输出稳定性 / 质量 / 速度三维优化点，并把共性改动记入当天工作日志；单边特有改动（如 P0 编号、性能基线、实测映射细节）只记本技能，不推送。

**规则**：① 共性块内容两边**严格一致**（由 `check` 哈希比对保证），场景差异写在块外的本技能章节；② 单边新增的权威结论若对另一技能有价值（如新的文件编号消费者、新的字典真名），须提升为共性项并写进 SHARED.md；③ 新增第三个共用技能时，在 `shared_registry.json` 的 `targets` 追加后重跑 `apply --init`；④ 禁止用「复制粘贴」代替同步，禁止手工删改 `<!-- SHARED:... -->` 标记；⑤ **副本镜像**：`.chat/skills/biz-logic-query` 是独立真实目录（非软链接），其 `SKILL.md` 为独立副本 —— `apply` 自动把权威版镜像过去、`check` 校验逐字一致；`ba-to-dev` 已是软链接、`scripts/` 为硬链接，均无需处理；新增独立副本时登记到 registry 的 `mirrors`。

---

## 维护记录

| 日期 | 版本 | 变更 |
| :--- | :--- | :--- |
| 2026-11-13 | v1.0 | 初建：从 ba-to-dev / biz-logic-query 抽取 6 个共性块，建立 apply/check 机制；首次全量同步补齐 4 处漂移（澄清协议、订阅矩阵、数据流图、权威源/可信度分级） |
| 2026-11-13 | v1.1 | 发现 `.chat/skills/biz-logic-query/SKILL.md` 是独立旧副本（非软链接），新增 `mirrors` 镜像同步与逐字一致性校验；`scripts/` 为硬链接无需处理 |
| 2026-11-27 | v1.2 | `dataflow_diagram` 块新增「结构四原则」：按时间尺度拆图 / 消除自环 / 线型编码+≤2 色 / 三态与表名在复杂图下沉注记（铁律④场景化分支）；渲染参数分流到 `mermaid-skill` |
