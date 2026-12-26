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

## 📖 代码逆向 → 业务知识执行规范（模式 B 必读）

> 完整五步取证链路、六段式输出模板、翻译红线与红旗检查项见 [`references/code_reverse_qa_guide.md`](file:///Users/wujin/.workbuddy/skills/biz-logic-query/references/code_reverse_qa_guide.md)。

1. **代码知识图谱优先（Graph-First 极速铁律）**：
   - **L2 检索严格按「本地代码知识图谱只读直查（~40ms）→ CBM MCP/CLI `search_graph` / `trace_path` → 源码 `grep` 兜底」顺序执行**，严禁绕过图谱直接全仓 `grep`；
   - `--reverse` 默认聚焦代码图谱 + 精准源码读取（跳过 7.5s 的 `openviking` 冷启动与全库 `dbq` 盲扫，冷启动压至 `<1s`），需规则或查表时再按需加 `--with-rule` / `--db-table`；
   - **图谱只做定位（🟡），结论必须读源码（🟢）**：拿到图谱精确 `file:start-end` 后，自动或经 `--snippet` 读完完整函数体再翻译业务规则。
2. **代码结构 → 业务语言翻译红线**：
   - 禁止输出「函数 A 调函数 B 再调函数 C」的代码流水账；必须翻译成**业务动作链**（如「校验资格 → 查盘后白名单 → 判是否低延时转发 → 扣减资金与冲减负债」）；
   - `if/else` 与 `switch` 统一整理为**业务条件分支表**（条件 / 依赖参数或字段 / 现行处理 / 源码行号）；
   - 涉及金额/额度/比例/利息计算，用 `cpp` 代码块逐行右侧 `//` 对齐中文注释，并点明**精度、取整时机、单位**；
   - 涉及 `jzjy` 与 `dys` 双轨时，主动对比两套系统的入口路由、开关口径与字段复用是否一致。
3. **顺手排雷（代码红旗）**：读源码时发现静默吞错、注释掉的旧逻辑、硬编码常量、多 `return` 分叉或回报侧漏回补，单独列出提醒用户。
4. **字典联动**：脚本已自动吸收 `ba-to-dev/references/graph_lookup.md` §8 预映射字典；新逆向出的高价值英文符号/表名可同步回填该字典，供两技能共同复用。

---

## ⚙️ 底层复用、性能与边界

- **五系统真实 CBM 项目名**（已与 `list_projects` 实测对齐）：`jzjy`→`Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc`、`dys`→`dys`（2026-12-16 重建已修复）、`jzqs`→`Volumes-Macintosh-HD_Data-Project-jzqs-src-src`、`cszx`→`jygl_sys_cszx`、`grc`→`Volumes-Macintosh-HD_Data-Project-grc`。
- **L1 优先级**：功能号/接口号精查首选 `fwzl-mcp`，不可用或未命中再降级 `.interface_store.db`（L1.5 订阅矩阵自动联动；文件接口命中时自动切换主代码域并用 `table_name` 查代码）。
- **同名函数与影响范围**：CBM CLI `trace_path` 遇同名函数会报 `ambiguous`，批量/精确调用链建议改走 MCP 常驻工具传完整 `qualified_name`；KCBP 导出型函数 `inbound` 恒 0，查真实逻辑走 `outbound`。
- **交互澄清**：当 `--json` 返回的 `clarification` 非空时（0 命中 / 同族 ≥12 条多义 / 缺英文符号 / 超时），按文末共性基线「交互澄清协议」提问（≤3 问必给选项）并把答案回灌重跑。
- **历史实测映射案例库**（指定合约还款 / 直接还款 / A37 / 融资规模设置及性能基线）：已归档至 [`references/case_library.md`](file:///Users/wujin/.workbuddy/skills/biz-logic-query/references/case_library.md) 供按需复用。

---

## 🔗 共性规范基线（单一事实源：_shared/SHARED.md）

> ⚠️ 本章由 `sync_shared.py apply` 自动同步，**禁止手工编辑块内内容**；共性改动一律先改 `~/.workbuddy/skills/_shared/SHARED.md` 再 `apply` + `check`。本章之外的内容是本技能特有的场景化扩展。

<!-- SHARED:authority_sources START -->
### 🔗 权威源注册表（两技能共用，DB-First）

| 检索域 | 权威源 | 路径 / 命令 | 口径 |
| :--- | :--- | :--- | :--- |
| L0 需求依赖反查 | `demand_dep_find.py` | `~/.workbuddy/skills/ba-to-dev/scripts/demand_dep_find.py <需求号> [概念...]` | 本地需求 MD 全库反查；反查词用**业务概念**，禁用 `ipoavl` 等特化字段名 |
| L1 接口/功能号契约（**首选**） | **fwzl-mcp**（服务治理 MCP） | `mcp__fwzl-mcp__functionQueryServiceByKeyWord` / `queryServiceParameterByFuncCode` / `queryParentFunction` / `queryChildFunction`；端点为 `https://sg.gtht.com.cn/api/v1/mcp/byApplication/fwzlMcpServer/mcp`（streamable_http，无需浏览器/登录态） | **默认首选**：按功能号/关键字查存在性、基本信息（功能号/名称/类型/所属系统/负责人）、出入参(IN/OT/HD)、调用链；本地库未收录的纯数字功能号也可命中；判定存在只用 `functionQueryServiceByKeyWord`（查不到仅=未收录，不反证不存在） |
| L1 本地接口知识库（**兜底**） | SQLite + `batch_iface_check.py` | `/Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/.interface_store.db`（`interfaces` / `interface_fields`）；批量脚本 `~/.workbuddy/skills/ba-to-dev/scripts/batch_iface_check.py <号1> <号2> ...` | **仅当 fwzl-mcp 不可用（工具数=0 / 401/403 / 未命中）或未命中时**：毫秒级 3257 接口/82421 字段明细；**优先用 batch_iface_check.py 一条命令核完全部号**（输出即文档表格，`--search "高流通"` 反查口径字段是否存在）；**参数/菜单类概念**（如「融资规模设置」「净资本比例」）在 `name/code/description` 常 0 命中，须改按 `table_name` 回查（→ S24 信用交易规模参数 `creditscale`），不得退化成「融资」等泛词做同族扩展 |
| L1.4 接口号↔菜单双向反查库（**2026-11-20 新增**） | `menu_interface_query.py` + SQLite | 脚本 `~/.workbuddy/skills/ba-to-dev/scripts/menu_interface_query.py`；源 `/Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/菜单调用接口汇总.md`；索引 `.menu_interface.db`（首次自动建，源更新自动重建） | **接口↔前台菜单双向反查**：①接口→菜单（`--code`/`--extract`，供 ba-to-dev 评审纪要第 4 项「前端界面」）；②菜单→接口（`--menu <名>` / `--menu-extract "<原文>"` 出完整去重接口号清单，供后续 fwzl-mcp 检索/第 5 项接口交互）。718 Web 平台菜单/1.1 万调用，毫秒级。**体系边界**：仅覆盖 qyyx/Web 平台菜单（5 位业务代码）；集中清算/营运 C++ 柜台菜单（6 位功能号如 504015）、低延时功能号（739xxxx）属另一体系、无 ESB 接口号，改走 CBM；8 位综合理财号+外围号可反查，公共接口命中多菜单按业务语义筛选、泛词多命中用 `--menu <精确名>` 收敛。与 L1 fwzl-mcp **互补**（前者答"接口↔前台菜单功能号"，fwzl-mcp 答"接口入参出参/所属系统"） |
| L1.5 订阅矩阵库 | SQLite | 同目录 `.subscription_matrix.db`，见下方「订阅矩阵库」块 | 文件编号 → 输出系统 / 消费者方向 |
| L2 代码知识图谱 | `codebase-memory-mcp` | `~/.local/bin/codebase-memory-mcp cli` 或 MCP `search_code` / `get_code_snippet` / `trace_path` | 项目 `jzjy` / `dys` / `jzqs` / `grc` / `cszx`；**中文业务词 0 命中是常态**，改英文符号 + `--path-filter` |
| L3 数据库实证 | `dbq <profile>` | `/usr/local/bin/dbq`；profile `jzjy_sit` / `dys95` / `jzqs_sit` / `cszx_sit` / `jzqs_comm_sit` | `--table` / `--search-table` / `--sql`；**字典表真名 `run.dbo.dictindex` + `run.dbo.dictvalue`，不是 `t_dict`** |
| L4 业务规则 / 既有需求 | `openviking_mcp.py` | `~/.workbuddy/skills/openviking-query/openviking_mcp.py find\|glob\|read` | 必须 `NO_PROXY=csgl.gtht.com.cn,fintech.gtht.com.cn` |
| 系统名称清单 | `system_list.csv` | `/Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/system_list.csv` | 中文全称；BA 正文写统称，括号域归属留给拆 Story 阶段 |
| 本地需求 MD | Obsidian | `/Volumes/Macintosh HD_Data/obsidian/100_Projects/需求分析/` | 需求号优先本地三级检索，命中即 0 秒复用 |

**DB-First 优先级（P0）**：`dbq 直查 > 权威清单(system_list.csv / 接口库 / 订阅矩阵) > 代码图谱符号级溯源 > 需求原文`。凡**客观事实**（表名 / 字段名 / 字段类型 / 参数编码 / 系统中文全称 / 接口号 / 规则条文编号）必须先实证再落盘，**严禁「名字像 / 关键词像 / 函数名像」推断语义**。典型反例：`comm_secuid_total` 实为计数表（标准名称源是 `comm_stock.stkname`）、`zy_debts` 实为股票质押（非两融负债表）。

**路径约定**：`.chat/skills` 是指向 `.workbuddy/skills` 的软链接，改一处即生效；所有脚本一律只用 `~/.workbuddy/skills/` 下的版本，不用临时副本。
<!-- SHARED:authority_sources END -->

<!-- SHARED:evidence_grading START -->
### 🔗 证据可信度三态与诚实原则（两技能共用）

每条结论 / 每条证据必须标注三态之一，**严禁混为一谈、严禁凭记忆编造**：

| 分级 | 含义 | 权威来源 |
| :--- | :--- | :--- |
| 🟢 **已实证** | 客观可查、可直接引用 | 接口库 / 订阅矩阵库 / `dbq` 表结构与 SQL / 需求 MD 原文 / 源码文件+行号 |
| 🟡 **可追溯** | 索引或语义命中，次可靠 | CBM `search_graph` / `trace_path` 调用链 / openviking `find` 命中 |
| 🔴 **待确认** | 未命中，需人工 / 研发确认 | 熔断结果，**严禁臆断补全** |

**诚实原则**：未检索到证据就如实标注「待确认」，绝不猜测系统行为；需求文档写「(具体实现以研发设计为准)」，问答结论写「未命中 / 需确认」。对齐 `ba-to-dev` P0#22 DB-First 与 P0#1 绝对忠于事实、`biz-logic-query`「证据链可信度分级（P0 铁律）」。

**落点**：`ba-to-dev` → 第四章审计「待确认事项」+ P0#26 数据流图箭头三态标注 + 图下「证据出处」；`biz-logic-query` → 证据链表格 `confidence` 列 + 结论段「仍待确认」清单。二者对同一事实的三态判定必须一致，出现冲突时以上表权威源优先级裁决。
<!-- SHARED:evidence_grading END -->

<!-- SHARED:clarification START -->
### 🔗 交互澄清协议（用户 2026-11-13 明确要求，两技能共用）

> 用户原话：「如遇到疑惑，可以随时向我咨询，以补充确认项，以便使得搜索关键词更精准」。
> **原则：仅在歧义 / 未命中时问，顺畅查询不打断；一次最多 3 问且必须给候选选项；答案必须回灌成检索参数，不得只记在对话里。**

**触发信号（任一命中即问）**：概念 0 命中 / 同族接口 ≥4 条或自动扩展 ≥12 条（短词多义）/ 中文概念未映射出英文标识符 / 代码层多域 0 命中或超时 / 本地需求库未命中 / 需求原文出现未核对的接口号或文件编号 / 业务规则口径冲突。

**回灌映射（拿到答案后必做）**：

| 用户补充的信息 | 回灌为 |
| :--- | :--- |
| 英文函数名 / 字段名 | 作为检索词重跑；补进 `KEYWORD_MAP` / `DB_KEYWORD_MAP` |
| 功能号 / 文件编号 | `biz_logic_query.py "<编号>" --code` 或 `interface_query.py <编号>` 核对 |
| 系统域 | `--project <域>` / `--projects a,b`；BA 侧写进改造范围 |
| 表名 / 搜表词 | `--db-table` / `--db-search-table "%xxx%"` |
| 需求号 | 作为 `question` 重跑 + `openviking glob "*<需求号>*"` |
| 「只要快」/「数据刚更新」 | `--fast` / `--refresh`（BA 侧 `--force` / `--remote` 强制平台原文覆盖） |

**已确认字典（用户当场确认，勿重复问）**：① 默认策略＝全量并行 + 缓存（证据链不打折，`--fast` 手动跳过深度域）；② 澄清时机＝仅歧义 / 未命中时；③ 默认系统域＝自动多域并行 `jzjy,dys,jzqs`。

**豁免**：`question` 精确等于已登记的 ≥5 字明确概念（如「指定合约还款」）时视为明确，展示同族概览但不触发澄清。

**场景差异（各自在本技能内展开，不属于共享块）**：`biz-logic-query` 以脚本 `--json` 的 `clarification` 数组非空为准；`ba-to-dev` 在需求原文歧义、系统域/编号未核对、业务规则口径冲突、评审纪要「无」判定无依据时发起，且澄清不得阻塞 Step 3 落盘（P0#16）。
<!-- SHARED:clarification END -->

<!-- SHARED:subscription_matrix START -->
### 🔗 订阅矩阵库（文件编号 → 消费者，两技能共用权威源）

- **库**：`/Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/.subscription_matrix.db`（与 `.interface_store.db` 并列）
- **脚本**：`~/.workbuddy/skills/biz-logic-query/scripts/subscription_matrix.py`
- **唯一数据源**：`文件接口明细/新一代文件交互接口订阅矩阵.xlsx`（Sheet1，文件 × 系统打勾矩阵，`√` = 订阅）。**原 xlsx 只读，绝不回写**；库可随时 `build` 重建（temp + 原子替换）。
- **命令**：`build` 重建｜`query <编号>` 消费者 + 实证｜`consumer <系统>` 反查｜`stats` 总览｜`sql "<SQL>"` 自由查询。
- **规模**：`files` 498 / `consumers` 18 / `subscriptions` 743 条 / `evidence` 14 条；接口库关联 492/498（98.8%）。视图 `v_file_consumers` / `v_a37_consumers`。
- **状态口径**：`🟢 矩阵原样`＝仅来自矩阵；`🟢 多源实证`＝另有接口库 / 源码 / dbq / 需求佐证；`🔴待确认`＝见 `evidence` 表。
- **A37 权威结论**：**唯一消费者 = 低延时交易系统(虚拟)**，输出系统 = 集中清算系统；反向 **Q49** 输出 = 低延时，消费者 = 集中清算系统 + 集中交易系统。已核销「源码注释接收方是集中交易」的口径差异。
- **联动**：`biz-logic-query` L1.5 `query_subscription()` 在命中文件编号时自动附加消费者证据；`ba-to-dev` P0#26 数据流图铁律⑥ 以本库判定**输出系统 / 消费者方向**，与 P0#9 接口核对、P0#22 DB-First 共同构成编号与方向的三重实证，不照抄需求原文。
<!-- SHARED:subscription_matrix END -->

<!-- SHARED:dataflow_diagram START -->
### 🔗 接口/文件数据流图（两图分工，两技能共用口径）

| | 业务时序图 | 接口/文件数据流图 |
| :--- | :--- | :--- |
| 语法 | `sequenceDiagram` | `flowchart LR` |
| 视角 | 客户 → 系统，谁先谁后 | 系统 ↔ 系统通道 |
| 回答 | 各系统改了什么 | 走哪条接口/文件、承载什么字段、落在哪张表 |
| 触发 | 每份 BA 需求（`ba-to-dev` P0#6） | **仅含接口号 / 文件编号且已核对**（`ba-to-dev` P0#26）；无交互整节省略 |

**6 条绘制铁律**：① 节点**只画业务系统中文全称**（`system_list.csv`），DB 表 / 内存表 / 缓存只能写成节点内注记或箭头标签，严禁画成外部节点；② 每条箭头带**编号 + 中文名 + 方向（下发/回流/调用）**，编号必须经接口核对，未核对标 🔴 并写入第四章，**严禁编造编号与方向**；③ 标签补**字段承载**（如 `extstr 承载对手方股东账户`）与是否下发口径，「不下场」用图下文字注记、不画箭头；④ 三态标注 🟢/🟡/🔴，图下附「证据出处」（接口库 / 源码文件:行号 / dbq 库表 / 需求号）——**场景化分支见下方「结构四原则」第 4 条**；⑤ `ba-to-dev` 中**只置于三（二）系统间协作段**，严禁进评审纪要（P0#4），不与五章「知识积累」重复；⑥ 编号、方向、字段以 **接口核对 + DB-First + 订阅矩阵库** 三重实证为准。

**结构四原则（2026-11-27 固化，R2610270071 实测）**：
1. **按时间尺度拆图**：一张图混入联机实时 / 日终 T+1 / 偶发配置三种时间尺度必然交叉成「面条图」，调间距无解；拆成「联机链路图」+「日终文件链路图」，**一图一尺度一主题**，图题标尺度。判据：出现跨尺度三角回路（如 `T↔G + G→C→T`）即拆图，不靠改布局硬塞。
2. **消除自环语义错误**：`A→A` 不能表达「回切/回退到内置逻辑」——被调用的内置逻辑（如全局 90 核心）必须画成**独立节点**，用 `T -.-> R` 表达降级路径；真自环只表示系统内部处理，且应在时序图而非数据流图表达。
3. **线型编码交互性质**：实线 `-->`=联机实时、点线 `-.->`=应急/降级、粗线 `==>`=文件/批量，配图例；**配色克制**，数据流图 ≤2 色系，颜色**不编码系统归属**（对理解数据流零增益，反增阅读负担）。
4. **证据元数据归位（铁律④的场景化分支，不推翻通用规则）**：简单图（少量短边标签）→ 三态仍标箭头上；复杂图（已按时间尺度拆图 / 边标签带表名与说明 / 长标签撑宽画布）→ **三态与表名字段下沉图下注记**，图本体只留业务语义，图下另附「证据出处」（订阅矩阵编号 / 接口库 / 源码文件:行号 / dbq 库表 / 需求号）。两分支的三态判定必须一致，均遵守 SHARED「证据可信度三态」。

**落点**：`ba-to-dev` → 三（二）模板与 A37/Q49 范例（`validate_ba_md.py` R1–R9 不校验 Mermaid，加图不改变门禁）；`biz-logic-query` → 查到文件编号 / 接口族时，用会话可视化卡片呈现同一张图，编号与方向直接取订阅矩阵与接口核对结论。渲染参数（Obsidian 围栏、宽高比、字号/间距、渲染链降级）归 `mermaid-skill`，不写进本块。
<!-- SHARED:dataflow_diagram END -->
