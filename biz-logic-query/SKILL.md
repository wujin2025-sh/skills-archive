---
name: biz-logic-query
description: '业务逻辑智能问答 + 代码逆向业务知识解读 + 证据链工具：将业务/产品/测试人员提出的业务问题（如"当前代码怎么实现这笔业务""从代码逆向业务知识""某接口承载什么""改动某函数影响谁"），通过源码精读（自动 GBK/UTF-8 解码）、代码图谱、接口库（fwzl-mcp 优先）、数据库直查与需求反查，转化为业务可读的实现逻辑说明——一句话结论 + 业务动作链 + 规则开关分支表 + 公式口径 + 拦截报错 + 源码行号证据链。Triggers: 业务规则查询、系统怎么处理这笔业务、代码怎么实现、从代码逆向业务知识、看当前代码实现逻辑、接口查询、证据链、查某功能实现、影响范围、业务逻辑问答、biz-logic-query、/bizqa、这是哪个接口。'
disable: false
---

# Biz-Logic-Query: 业务逻辑问答 & 代码逆向解读（v3）

> **角色**：面向业务 / 产品 / 测试人员的**现行代码逻辑翻译官与证据链问答助手**
> **目标**：把「当前代码是怎么跑的」直接逆向翻译成**业务人能看懂的业务知识**，且每条结论自带精确源码行号 / 表结构 / 接口契约证据，绝不猜测。
> **单源维护**：主体位于 `~/.workbuddy/skills/biz-logic-query/`（`~/.chat/skills/` 为软/硬链接指向此处）。

---

## 🧭 双模式路由与分工边界

> **常青主页优先（2027-01-01 提速约定）**：回答「业务规则是什么 / 现行口径怎么定」前，**先速览 `/Volumes/Macintosh HD_Data/obsidian/200_Knowledge/` 对应 `ba-*.md` 业务主页**（24 册已实证覆盖五大业务域）；已覆盖口径直接复用并标注出处，**仅对最新改动、代码行号求证或主页「待确认/未覆盖」项**再走下方源码/图谱/DB 实证，避免重复扫仓。

一进来先按用户诉求分流：

| 模式 | 触发信号 | 核心做法与产出 |
| :--- | :--- | :--- |
| **模式 A｜快速查证问答** | 「这是哪个接口」「谁订阅了 A37」「某字段在哪张表」「改这个函数影响谁」 | 跑五域并行初筛（`fwzl-mcp` 优先 + 脚本兜底），输出：**一句话结论 + 证据出处表（🟢/🟡/🔴）+ 影响范围提示** |
| **模式 B｜代码逆向业务知识（重点）** | 「当前代码怎么实现」「从代码逆向给我业务知识」「这套逻辑现在怎么跑」「帮我看看源码里的校验/公式/分支」 | 跑 `--reverse` 抓真实源码上下文 → 精读完整函数体与关键分支 → `dbq` 核验参数/字典 → 按 [`references/code_reverse_qa_guide.md`](file:///Users/wujin/.workbuddy/skills/biz-logic-query/references/code_reverse_qa_guide.md) 输出 **六段式业务知识**（结论 → 业务动作链 → 规则开关分支表 → 公式口径 → 拦截报错与红旗 → 证据链） |

> **与 `/reverse-engineering-business-logic` 的分工**：本技能主打**对话内即时解读**（快、轻、直接讲透现行代码逻辑，不强制落盘）；若用户明确要求产出含 11 标准章节 + 浅色 SVG 全景图的长期归档文档到 `100_Projects/代码逆向/`，再移交 `/reverse-engineering-business-logic`。

---

## 🔧 核心命令（v3 代码逆向赋能版）

```bash
P=/Users/wujin/.chat/runtimes/darwin-x64/python/versions/3.13.12/bin/python3
S=/Users/wujin/.workbuddy/skills/biz-logic-query/scripts/biz_logic_query.py

# 1) 【重点】代码逆向解读模式：五域检索 + 自动拉取命中入口真实源码（GBK/UTF-8 自动解码）+ outbound 调用链
$P $S "指定合约还款" --reverse --project jzjy
$P $S "ReturnFundItem" --reverse --project dys

# 2) 直读源码片段（自动识别 jzjy/cszx GBK 与 dys/jzqs/grc UTF-8，带精确行号，无需手动 iconv）
$P $S --snippet "lbmdll/lbm_periphery/credittran.cpp:3205-3320" --project jzjy
$P $S --snippet "biz_impl/business/direct_repay_appoint/src/direct_repay_appoint_fee_util.cpp:74" --project dys

# 3) GBK 安全中文源码检索（内置 LC_ALL=C + GBK 字节匹配，解决 CBM 0 命中且 macOS grep 静默跳过 GBK 的坑）
$P $S --gbk-grep "卖券还款" --project jzjy

# 4) 快速业务概念全域检索 / 仅接口+规则（热缓存 0.01s）
$P $S "指定合约还款" --all --timings
$P $S "指定合约还款" --fast

# 5) 功能号/接口号精查：优先走 fwzl-mcp（无登录态），不可用/未命中再用脚本兜底
#    mcp__fwzl-mcp__functionQueryServiceByKeyWord({keyWord:"7300780"})
#    mcp__fwzl-mcp__queryServiceParameterByFuncCode({funcCode:"7300780"})
$P $S "7300780" --code

# 6) L3 数据库实证（表结构 / 字典真名 run.dbo.dictindex+dictvalue / dys95 查 tradingconfigdb.t_dict）
$P $S "orderrec" --db-table run.dbo.orderrec --project jzjy
$P $S "信用账户余额" --db-sql "SELECT dictitem,subitem,subitemname FROM run.dbo.dictvalue WHERE subitemname LIKE N'%还款%'" --project jzjy

# 7) L1.5 文件订阅矩阵（A37/Q49/S24 等文件号命中时自动联动，且自动切目标系统并用 table_name 查代码）
M=/Users/wujin/.workbuddy/skills/biz-logic-query/scripts/subscription_matrix.py
$P $M query A37
```

常用参数速查：

| 参数 | 作用 | 默认 |
| :--- | :--- | :--- |
| `--reverse` | **图谱优先逆向模式**：毫秒级直查本地代码知识图谱（~40ms）→ 按精确起止行号直读源码 + `outbound` 调用链（默认跳过慢速 openviking/盲扫 dbq，`<1s` 极速返回；图谱 0 命中才自动 grep 兜底） | 关 |
| `--with-rule` | 在 `--reverse` 模式下额外开启 L4 `openviking` 业务规则检索 | 关 |
| `--snippet <path:a-b>` | 直读源码片段并带行号（支持相对路径与五仓自动定位） | 无 |
| `--gbk-grep "<中文>"` | `LC_ALL=C` + GBK/UTF-8 安全中文源码检索（配合 `--project`） | 无 |
| `--project` / `--projects` | 单域（`jzjy`/`dys`/`jzqs`/`cszx`/`grc`）或自定义多域 | `jzjy,dys,jzqs` |
| `--fast` / `--no-db` / `--no-rule` | 仅 L1+L4 / 关闭 L3 / 关闭 L4 | 全域 |
| `--trace` / `--code` | 额外跑 `trace_path` / 按功能号文件号查接口 | 关 |
| `--db-table` / `--db-search-table` / `--db-sql` | L3 表结构 / 搜表 / 直查 SQL（不缓存） | 无 |
| `--verbose` / `--timings` / `--refresh` / `--json` | 不截断 / 耗时明细 / 强刷缓存 / 结构化 JSON | 关 |

> 缓存目录：`~/.workbuddy/skills/biz-logic-query/.cache/`（图谱/表结构 24h、需求 1h、规则 6h）。退出码：`0`=有证据；`2`=未命中；`10`=资源不可用。

---

## 📖 代码逆向执行规范（模式 B，细则见 [`references/code_reverse_qa_guide.md`](file:///Users/wujin/.workbuddy/skills/biz-logic-query/references/code_reverse_qa_guide.md)）

1. **图谱定位（🟡）→ 精读源码（🟢）**：按「图谱直查 → CBM MCP/CLI → `gbk-grep`」顺序执行，禁止全仓盲 grep；`--reverse` 默认跳过慢速 `openviking`/`dbq`（`<1s`），需规则或查表再加 `--with-rule` / `--db-table`；拿到 `file:start-end` 后必读完整函数体再翻译。
2. **业务语言翻译红线**：禁止「函数 A 调 B」流水账，转写为**业务动作链**；`if/else`/`switch` 转为**规则开关分支表**（条件/参数/处理/行号）；金额/额度/利息计算用 `cpp` 代码块配右侧 `//` 中文注释并标精度、取整与单位；涉及 `jzjy`/`dys` 双轨时对比路由、开关与字段一致性。
3. **顺手排雷 & 字典回填**：源码中发现静默吞错、注释旧逻辑、硬编码、多 `return` 分叉或回报漏回补须单列提醒；新逆向的高价值英文符号回填 `ba-to-dev/references/graph_lookup.md` §8。

---

## ⚙️ 底层项目名与边界

- **CBM 项目映射**：`jzjy`→`Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc`、`dys`→`dys`、`jzqs`→`Volumes-Macintosh-HD_Data-Project-jzqs-src-src`、`cszx`→`jygl_sys_cszx`、`grc`→`Volumes-Macintosh-HD_Data-Project-grc`。
- **调用链边界**：同名函数遇 `ambiguous` 改用 MCP 传完整 `qualified_name`；KCBP 导出函数 `inbound` 恒 0，查真实逻辑走 `outbound`。
- **澄清与案例库**：`--json` 返回 `clarification` 非空时按文末澄清协议提问并回灌重跑；历史实测案例见 [`references/case_library.md`](file:///Users/wujin/.workbuddy/skills/biz-logic-query/references/case_library.md)。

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
