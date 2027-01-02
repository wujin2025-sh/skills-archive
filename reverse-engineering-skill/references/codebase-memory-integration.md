# 接入 Codebase Memory 知识图谱（逆向加速层）

*Last updated: 2026-12-26*
*适用引擎: **首选 `_shared/graph_fast.py` 毫秒级 SQLite 图谱直查引擎（~40~80ms）** + codebase-memory-mcp 常驻 MCP（复杂 Cypher/架构聚类）*

---

## 0.1 毫秒级代码知识图谱引擎（Graph-First 第一入口，2026-12-26 新增）

直接只读查询本机 `~/.cache/codebase-memory-mcp/*.db`（与 `biz-logic-query` 共享同一引擎），将常规 `search_graph` / `trace_path` / `check_index_coverage` 从 **3~12s 压至 40~80ms**（提速 **50×~200×**），并内置 GBK/UTF-8 自动解码：

```bash
G=~/.workbuddy/skills/_shared/graph_fast.py
python3 $G status                                                              # 五系统图谱鲜度与规模
python3 $G search "ReturnFundItem" --project dys                               # ~40ms 精准定位 file:start-end + qn
python3 $G trace "ReturnFundItem" --project dys --direction outbound --depth 2 # ~70ms 1~2 跳调用链
python3 $G coverage dys biz_impl/business/direct_repay_appoint/src/direct_repay_appoint_fee_util.cpp
python3 $G snippet "lbmdll/lbm_periphery/credittran.cpp:3205-3320" --project jzjy  # 自动 GBK 解码
python3 $G gbk-grep "卖券还款" --project jzjy                                   # 仅图谱 0 命中时兜底
```

> **分工**：常规符号定位、1~2 跳调用链、覆盖率检查与源码读取一律走 `graph_fast.py`（亚秒级）；仅做复杂 Cypher 图查询（`query_graph`）、跨服务路由（`cross_service`）或架构聚类（`get_architecture`）时再调常驻 MCP 工具。

---

## 0. 核心定位：图谱是「导航仪」，不是「自动驾驶」

本技能的根本价值是**从代码提取业务真相**，而非描述代码结构。codebase-memory 知识图谱是达成这一目标的**加速层**——它把"大海捞针式的 grep"变成"带索引的精确制导"，但**绝不替代对条件分支、边界、计费逻辑的精读**。

**三层证据，由弱到强，不可混淆：**

| 证据层 | 来源 | 能回答什么 | 不能回答什么 |
|--------|------|-----------|-------------|
| ① 图谱证据（静态） | `search_graph` / `trace_path` / `query_graph` | "这个函数在哪""谁调用了它""依赖面多大" | 条件分支的真实取值、运行时是否真的走到 |
| ② 源码证据（ground truth） | `get_code_snippet` / Read 带行号读取 | "这段逻辑到底怎么算的""if/else 各做什么" | 生产环境实际执行路径 |
| ③ 运行时证据（可选） | `ingest_traces` 注入的实测调用关系 | "线上真实调用链" | —— |

**铁律：图谱负责"快速定位 + 依赖追踪 + 影响面"，源码负责"逻辑真相 + 行号引用"。** 最终写入 11 章节文档的每一条决策规则、状态转移、计费逻辑，都必须落到 ② 源码证据（精确行号），而非止步于图谱节点。

---

## 1. 环境前置检查（每次逆向任务开始前，先做这 3 步）

### 1.1 确认引擎与项目清单

所有图谱工具都**必须传 `project` 参数**——它不是可选的。先用 `list_projects`（无参数）拿到真实项目名，**不要凭直觉猜**。

```jsonc
// list_projects —— 无参数，返回已索引项目
{}
```

**本机实测项目名映射表（2026-12-26，直接复制使用）：**

| 项目名（`project` 参数值） | 代码库根路径 | 规模 |
|---------------------------|-------------|------|
| `Volumes-Macintosh-HD_Data-Project-jzqs-src-src` | `/Volumes/Macintosh HD_Data/Project/jzqs/src/src` | 435K nodes / 1.96M edges |
| `Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc` | `/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc` | 373K nodes / 1.40M edges |
| `jygl_sys_cszx` | `/Volumes/Macintosh HD_Data/Project/jygl/jygl_sys` | 276K nodes / 985K edges |
| `dys` | `/Volumes/Macintosh HD_Data/Project/dys/branches/master/tree` | 64.5K nodes / 188K edges |
| `Volumes-Macintosh-HD_Data-Project-grc` | `/Volumes/Macintosh HD_Data/Project/grc` | 18.5K nodes / 124K edges |

> 项目名可能随重新索引变化。**每次任务先 `list_projects` 确认**，不要硬编码上表。

### 1.2 检查索引覆盖率（防止"未索引"被误判为"代码里不存在"）

裸的图谱"查不到"有两种可能：**代码里真的没有**，或**索引没覆盖到**。下结论前必须区分。

```jsonc
// index_status —— 看整体节点/边数、未覆盖文件（parse_partial / skipped）
{ "project": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src" }

// check_index_coverage —— 对具体要引用的文件做精确覆盖检查（引用前必做）
{
  "project": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src",
  "paths": ["lbm/lbm_book/exp_calculate.h", "lbmdll/GeneralBus/GeneralBus.cpp"]
}
```

- `parse_partial`：文件已索引，但**标注行号范围内可能有解析遗漏**——这些范围必须用 grep/Read 兜底。
- `skipped`：文件完全未索引——图谱对它"失明"，只能用 Grep/Glob。
- `not_indexed`：被 gitignore/.cbmignore **有意排除**，属正常设计，不是故障。

> ⚠️ `indexed_no_recorded_gap` 也**不等于**完整性保证。图谱的覆盖率信号是 best-effort。做"代码库里不存在某规则"这类否定结论时，用 `check_index_coverage(scopes=["."])` 兜底，或直接用 Grep 交叉验证。

### 1.3 走常驻 MCP，不要 CLI 循环

本机 `cli` one-shot 每次进程初始化约 2.3~10s（与库大小无关）。批量逆向必须用常驻 MCP 工具调用（本技能即通过 DeferExecuteTool 复用常驻连接），不要在 shell 里 `codebase-memory-mcp cli ...` 循环。

---

## 2. 工作流步骤 → 图谱工具映射表

| 工作流步骤 | 目标 | 首选图谱工具 | 辅助 / 兜底 |
|-----------|------|-------------|------------|
| 步骤 1 明确范围 | 摸清系统有哪些入口、路由、模块 | `get_architecture`（aspects: entry_points/routes/clusters） | —— |
| 步骤 2 定位入口点 | 找到视图/函数/类的精确 qn | `search_graph`（query / name_pattern） | `search_code`（图增强 grep） |
| 步骤 3 追踪执行路径 | 拉出调用链、数据流、跨服务链 | `trace_path`（calls / data_flow / cross_service） | `query_graph` 局部子图 |
| 步骤 4 提取业务决策 | 定位条件分支、状态变更、计费点 | `search_code`（带上下文）→ `get_code_snippet` | Read 带行号精读 |
| 步骤 5-6 领域语言 | 用业务术语重写 | 图谱**不参与**（纯人工推理，`expertise.yaml` 术语表） | —— |
| 步骤 7 生成输出 | 11 章节 + C++ 公式块 | 行号来自 `get_code_snippet` / Read 的 `lines` 字段 | —— |
| 步骤 8 保存 | 归档到代码逆向目录 | 图谱**不参与** | Write |

**一句话记忆：`get_architecture` 看全景 → `search_graph` 找入口 → `trace_path` 拉链路 → `get_code_snippet` 取真相 → Read 补行号。**

---

## 3. 四种分析模式的图谱配方（Recipe）

### 3.1 Endpoint-to-BL（接口 → 业务逻辑）

```jsonc
// ① 从架构层拿到路由/入口清单
{ "tool": "get_architecture", "args": {
  "project": "<PROJECT>",
  "aspects": ["routes", "entry_points"]
}}

// ② 用自然语言定位接口实现（BM25，camelCase 自动拆词）
{ "tool": "search_graph", "args": {
  "project": "<PROJECT>",
  "query": "create order handler validate request",
  "label": "Method",          // 可选：限定节点类型
  "fields": ["signature", "docstring"],
  "format": "json"
}}

// ③ 从入口向外追踪完整调用链（depth 逐层加大）
{ "tool": "trace_path", "args": {
  "project": "<PROJECT>",
  "function_name": "<完整 qualified_name，见 §6.2>",
  "direction": "outbound", "depth": 3, "mode": "calls", "format": "json"
}}

// ④ 逐节点取源码，精读校验/路由/扣费分支
{ "tool": "get_code_snippet", "args": {
  "project": "<PROJECT>", "qualified_name": "<完整 qualified_name>"
}}
```

重点提取：校验拒绝条件、路由分发、扣费时机、响应组装。对 `trace_path` 链上的**每个**业务节点都要取源码，不要只看入口。

### 3.2 Model-to-BL（模型/实体 → 业务逻辑）

```jsonc
// ① 找实体类及其方法
{ "tool": "search_graph", "args": {
  "project": "<PROJECT>",
  "name_pattern": ".*(Order|Account|Balance).*",
  "label": "Class", "format": "json"
}}

// ② 用 Cypher 查某类的所有方法（有明确起点，符合要求）
{ "tool": "query_graph", "args": {
  "project": "<PROJECT>",
  "query": "MATCH (c:Class)-[:CONTAINS|DEFINES]->(m) WHERE c.name = 'COrder' RETURN m.qualified_name, m.lines LIMIT 50"
}}

// ③ 谁修改了这个状态字段？（反向找状态转移触发者）
{ "tool": "trace_path", "args": {
  "project": "<PROJECT>",
  "function_name": "<状态 setter / 更新方法的完整 qn>",
  "direction": "inbound", "depth": 3, "mode": "data_flow", "format": "json"
}}
```

重点提取：生命周期、状态转移、不变式、副作用。`mode:"data_flow"` 会带上每跳的参数表达式，是追踪"谁改了状态"的利器。

### 3.3 Workflow-to-BL（多步骤工作流 → 业务逻辑）

```jsonc
// ① 用语义检索跨越词汇差异找候选（如"发布"↔"send"）
{ "tool": "search_graph", "args": {
  "project": "<PROJECT>",
  "semantic_query": ["schedule", "retry", "batch job"],  // 必须是数组！
  "label": "Function", "format": "json"
}}

// ② 跨服务工作流：沿 HTTP/异步调用穿透 Route 节点
{ "tool": "trace_path", "args": {
  "project": "<PROJECT>",
  "function_name": "<入口完整 qn>",
  "direction": "outbound", "depth": 4, "mode": "cross_service",
  "risk_labels": true, "format": "json"
}}

// ③ 识别热点/关键枢纽（复杂度、嵌套循环）
{ "tool": "query_graph", "args": {
  "project": "<PROJECT>",
  "query": "MATCH (f:Function) WHERE f.cyclomatic >= 15 RETURN f.qualified_name, f.cyclomatic ORDER BY f.cyclomatic DESC LIMIT 20"
}}
```

重点提取：流程编排、重试机制、降级兜底、后台任务派发。`cross_service` 模式能跨仓库跳转（需先建跨仓库链接，见 §5.3）。

### 3.4 Billing-to-BL（计费/扣费 → 业务逻辑）

```jsonc
// ① 图增强 grep 找所有扣费/退款/配额操作（定义优先，测试靠后）
{ "tool": "search_code", "args": {
  "project": "<PROJECT>",
  "pattern": "Deduct|Refund|reserve_credit|margin|Charge",
  "mode": "compact",        // 先签名速览；要源码用 full
  "limit": 30
}}

// ② 对关键函数取完整源码（search_code full 模式只给首匹配附近 60 行）
{ "tool": "get_code_snippet", "args": {
  "project": "<PROJECT>", "qualified_name": "<扣费函数完整 qn>"
}}

// ③ 计费逻辑的调用者 —— 谁会触发扣费（blast radius 反向）
{ "tool": "trace_path", "args": {
  "project": "<PROJECT>",
  "function_name": "<扣费函数完整 qn>",
  "direction": "inbound", "depth": 3, "mode": "calls", "format": "json"
}}
```

重点提取：扣费/退款/调整时机、金额、竞态条件、幂等。**计费是资金相关的最高风险区，必须落到源码逐行确认**——图谱只负责把所有扣费点找全，避免遗漏静默扣费。

---

## 4. 8 步核心工作流：图谱增强逐条对照

以下说明如何把图谱嵌入现有 8 步工作流（原步骤定义见主 SKILL.md，此处只讲增量）：

- **步骤 1 明确分析范围**：先用 `get_architecture(aspects=["overview"])` 或 `["routes","entry_points"]` 拿到全图入口/路由/hotspot 分布，再决定用哪种模式。这比盲目问用户"要分析什么"更有针对性——可以直接把候选入口列给用户选。

- **步骤 2 定位入口点**：`search_graph(query=<业务描述>)` 或 `name_pattern=<类名正则>` 拿精确 qn；`format:"json"` 便于程序化处理。若结果被截断（`has_more:true`），按 `offset += limit` 翻页。

- **步骤 3 追踪执行路径**：`trace_path` 是主力。先用 `mode:"calls"` 拉骨架，需要看参数如何流转时切 `mode:"data_flow"`，跨服务时切 `mode:"cross_service"`。响应里的 `callees_total`/`callers_total` 是**该深度内所有可达节点的精确总数**，用它判断链路是否庞大、是否需要收窄 depth。

- **步骤 4 提取业务决策**：`search_code(mode:"full")` 找条件分支/状态赋值/扣费调用并带上下文；对命中的符号用 `get_code_snippet` 读完整实现。若 `get_code_snippet` 返回 `coverage_note`（文件仅部分索引），**该行号范围改用 grep/Read 取源码**，图谱此时不可信。

- **步骤 5 区分技术与业务**：图谱不参与。把 `trace_path` 输出的"调用 A→B→C"翻译为"先校验资格→再选路由→最后执行"的业务链。

- **步骤 6 使用领域语言**：图谱不参与。查 `expertise.yaml` / 项目 `terminology` 术语表。

- **步骤 7 生成结构化输出**：11 章节照常。§11 代码引用的文件路径与行号，来自 `get_code_snippet` / `search_graph` 的 `lines` 字段或 Read 结果——**必须是源码确认过的行号**。公式/算法用带右侧对齐注释的 C++ 代码块（禁用 MathJax）。

- **步骤 8 保存**：照常写入 `/Volumes/Macintosh HD_Data/obsidian/100_Projects/代码逆向/`，文件名 `YYYYMMDD-[业务简称].md`。

---

## 5. 高阶分析模式的图谱加速

### 5.1 Diff 模式（BL 文档 vs 代码）

原流程"手动 grep 读代码比对"→ 用 `detect_changes` 一次拿到 git diff 对应的**受影响符号 + 爆破半径**：

```jsonc
{ "tool": "detect_changes", "args": {
  "project": "<PROJECT>",
  "scope": "impact",           // files=仅变更文件；impact=含传导影响集
  "direction": "both",         // inbound=调用方爆破半径；outbound=依赖；both=并集
  "depth": 2,
  "since": "HEAD~5",           // 或 base_branch / 版本号 tag
  "format": "json"
}}
```

把 `impacted` 里的符号与既有 BL 文档的 11 章节逐项比对：文档没写但代码有的 → "Missing in Docs"；文档写了但变更已删除的 → "Missing in Code"。

### 5.2 变更影响分析（代码 → BL）

`detect_changes(direction:"inbound", scope:"impact")` 的 `impacted_modules` rollup 直接给出受影响的业务模块，是生成"面向干系人的业务影响摘要"的现成素材。对每个受影响的业务符号再用 `get_code_snippet` 确认具体规则变化。

### 5.3 Gap 分析（找未文档化的业务逻辑）

```jsonc
// ① 用架构摘要摸清所有簇/入口，与 BL 文档清单交叉比对
{ "tool": "get_architecture", "args": {
  "project": "<PROJECT>", "aspects": ["clusters", "entry_points", "hotspots"]
}}

// ② Cypher 聚合统计各类型符号数量（有聚合但非全边遍历，可控）
{ "tool": "query_graph", "args": {
  "project": "<PROJECT>",
  "query": "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS c ORDER BY c DESC LIMIT 30"
}}

// ③ 否定结论前查覆盖率：确认"没文档"是真没有还是没索引
{ "tool": "check_index_coverage", "args": {
  "project": "<PROJECT>", "scopes": ["."], "scope_limit": 200
}}
```

`clusters`（Leiden 社区发现）能揭示**跨文件夹的真实业务边界**——这些 seam 往往比目录结构更贴近业务模块，是 Gap 分析优先级排序的高价值依据。

### 5.4 跨仓库工作流（多服务业务链）

先建跨仓库链接（只需一次，匹配各项目的 Route/Channel）：

```jsonc
{ "tool": "index_repository", "args": {
  "repo_path": "/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc",
  "mode": "cross-repo-intelligence",
  "target_projects": ["*"]     // 或指定项目名数组
}}
```

之后 `trace_path(mode:"cross_service")` 就能沿 `CROSS_HTTP_CALLS/ASYNC_CALLS/CHANNEL` 边跨服务追踪。用户所在的多系统环境（jzjy / jygl / cszx / jzqs）尤其适用。

---

## 6. 核心工具速查（真实参数签名，v0.10.0 实测）

### 6.1 `search_graph` —— 找入口/符号（替代 grep 定义查找）

三种独立模式，可单次组合：
- `query`：自然语言 BM25（camelCase 自动拆词，结构加权 Functions +10 / Routes +8 / Classes +5）。
- `name_pattern`：`".*GetBalance.*"` 精确正则。
- `semantic_query`：**必须传数组** `["send","pubsub","publish"]`，向量跨词检索，需 moderate/full 索引。

关键参数：`project`(必填) / `label` / `file_pattern` / `fields:["signature","docstring","complexity"]` / `format:"json"` / `limit`(默认50) / `offset`。响应带 `total` + `has_more`，用 `offset += limit` 翻页。

### 6.2 `trace_path` —— 拉调用链（本技能最核心工具）

关键参数：`project`(必填) / `function_name`(必填) / `direction:"inbound"|"outbound"|"both"` / `mode:"calls"|"data_flow"|"cross_service"` / `depth`(默认3) / `risk_labels` / `include_evidence` / `format:"json"`。

> ⚠️ **`function_name` 必须是完整 qualified_name，且带项目名前缀** —— 实测踩坑：
> - 传短名 `GetBalance` → 返回 `ambiguous`（4 个候选，suggestions 里给出全名）。
> - 传去掉前缀的 qn `lbm.lbm_book.exp_calculate.CExpCalculate.GetBalance` → `function not found`。
> - ✅ 正确：传 `search_graph` 返回的 `qn` 原样，如
>   `Volumes-Macintosh-HD_Data-Project-jzqs-src-src.lbm.lbm_book.exp_calculate.CExpCalculate.GetBalance`。
>
> **标准动作：先 `search_graph` 拿 qn → 原样复制给 `trace_path`**。响应若 `truncated:true`，把 `next` 作为 `cursor` 传回翻页（其他参数保持不变）。

### 6.3 `get_code_snippet` —— 取源码真相

参数：`project` / `qualified_name`（先 search_graph 拿精确 qn）/ `include_neighbors`。若响应带 `coverage_note`，说明文件仅部分索引，**标注行号范围改用 grep/Read** 并以源码为准。

### 6.4 `get_architecture` —— 全景/模块边界

参数：`project` / `aspects`（`overview` 紧凑摘要；或 `structure`/`routes`/`entry_points`/`hotspots`/`clusters`/`layers`/`cycles` 等；`["all"]` 全部；`cycles` 需显式指定）。`clusters` 是社区发现得出的真实业务模块边界。

### 6.5 `query_graph` —— Cypher 复杂查询

参数：`project` / `query` / `max_rows`。节点带复杂度属性 `cyclomatic`/`cognitive`/`loop_depth`/`transitive_loop_depth`/`linear_scan_in_loop` 等。**严禁无起点全边扫描**（见 §7）。

### 6.6 `check_index_coverage` —— 引用前覆盖率核验

参数：`project` + `paths`（精确文件，≤128）或 `scopes`（路径前缀，`"."` 为根，≤32）。返回覆盖状态与解析错误行范围，是直接源码兜底的依据。

### 6.7 `search_code` —— 图增强 grep（定位数据字典/常量/字符串）

参数：`project` / `pattern` / `mode`（`compact` 仅签名｜`full` 首匹配附近 60 行｜`files` 仅路径）/ `regex`(默认 false) / `path_filter`(路径正则) / `file_pattern`(glob) / `limit`(默认10)。响应带 `total_grep_matches` + `total_results`，据此判断是否截断；无 offset，要更多就调大 limit 或按路径收窄。

**何时用它而非 `search_graph`**（实测分工）：
- **定位数据字典/业务常量/SQL 表名字符串**（如 `mktzyrate`、`comm_busidefine`、`zy_debtsfeerate`、`4666`）→ `search_code`。这些是字面量，图谱的符号节点搜不到，只有文本 grep 能命中。
- **定位函数/类/入口符号** → `search_graph`（BM25 对符号名结构加权）。
- 简单口诀：**找"符号定义"用 search_graph，找"字符串出现位置"用 search_code**。

> ⚠️ **`|` 多模式必须传 `regex:true`**：传 `"foo|bar"` 但 `regex=false` 会按字面量匹配 → 返回 0 的**假阴性**。实测 `zy_debtsfeerate|sectionrate|CalIntr` 不开 regex 返回 0，开了返回 128 条。

---

## 7. 避坑清单（本机实测，务必遵守）

1. **`project` 必填**：所有图谱工具都要，先 `list_projects` 拿准确名，别猜。
2. **`trace_path` 用完整 qn**：见 §6.2，短名/去前缀名都失败。这是最易踩的坑。
3. **严禁无起点全边 Cypher**：`MATCH (n)-[r:CALLS]->(m) RETURN ... LIMIT 10` 在 1.4M 边上约 23s，带 WHERE 起点仍约 10s。**先 `search_graph`/`trace_path` 定位起点再查子图**。
4. **静态调用路径 ≠ 实际执行**：`trace_path` 是 AST 静态分析的结果。若业务问题是"线上到底走没走这条分支"，用 `ingest_traces` 注入运行时实测调用关系，或在 §10"疑点"章节诚实标注。
5. **覆盖率信号是 best-effort**：`parse_partial`/`skipped` 要 grep 兜底；"查不到"≠"不存在"，否定结论前用 `check_index_coverage`。
6. **`semantic_query` 是数组不是字符串**：传字符串会出错。
7. **`search_graph` 结果会截断**：看 `has_more`，用 `offset` 翻页；先 `label`/`file_pattern`/`min_degree` 收窄再翻页。
8. **`get_code_snippet` 的 `coverage_note`**：出现即用 grep/Read 接管该范围。
9. **工具名以 v0.10.0 为准**：`search_symbols`/`trace_dependencies`/`analyze_impact`/`find_dead_code`/`cypher_query` 是**能力描述不是真实工具**，调用报 unknown tool。对应真实工具见 §2/§6。
10. **撞名风险**：若环境同时挂载 Graphify 的 `query_graph`，工具名会冲突，需命名空间区分。
11. **性能参照**：本机 i7-8750H/16GB/v0.10.0 热调用 `search_graph` ~172ms、`trace_path` depth3 ~197ms、`get_architecture` 全图 ~2.6s。对外引用性能数字须注明机型/版本/查询形态，不要把官方 M3 Pro 数字当本机表现。
12. **中文业务词 BM25 会退化**：`search_graph(query="质押 计息 利息 违约金 费率")` 这类中文长查询曾退化到 `total=373306`（等于全库节点数），结果全是无关字段。改用**字段名/表名/函数名字符串**（`mktzyrate`、`zy_debtsfeerate`）配合 `search_code`，或**英文符号名**（`qryPleMonitorKeeprate`）配合 `search_graph`。中文业务概念先翻译成代码里的变量名/表名再搜。
13. **`search_code` 的 `|` 要开 `regex:true`**：见 §6.7，不开会返回假阴性 0 条，误判"代码里不存在"。
14. **配置表数据零命中属正常，不是"代码里不存在"**：业务代码（`comm_busidefine` 15xxx/25xxx）、交收流水号（4666/4692）、字典枚举值这类内容存在**数据库配置表**里，源码无字面量，图谱与 grep 都可能零命中。下"代码里不存在"的否定结论前先判断它是不是配置数据——这类保持数据字典来源（🟢）即可，不要强行找源码或误标缺失。
15. **`parse_partial` 不阻断源码引用**：`get_code_snippet` 返回的源码是 ground truth、行号准确，即使文件带大段 `coverage_note`（如 GeneralBus.cpp）也可直接落盘引用。`coverage_note` 只影响 `callers/callees` 的完整性（可能少报），不影响读到的函数体本身——不要因 `coverage_note` 就弃用已取到的源码。
16. **GBK 源码的中文注释会乱码（2026-11-27 实测）**：jzjy/spbsrc 的 `.sql`/`.cpp` 中文注释（表结构字段释义、`zy_alertparam` 档位中文定义、`dict.sql` 字典值）是 **GBK 编码**，图谱 `search_code`/`get_code_snippet` 返回时中文变乱码，据此写业务口径会错。取中文口径必须用原文转码：
    ```bash
    # 单段行号 + GBK→UTF8（iconv，确认口径首选）
    sed -n '15008,15045p' server/table/add_table_sync.sql | iconv -f GBK -t UTF-8
    # 或 Python 按关键词筛选 + 容错解码
    python3 - <<'PY'
    data=open("server/dict/dict.sql","rb").read()
    try: txt=data.decode("gbk")
    except: txt=data.decode("utf-8","replace")
    for i,l in enumerate(txt.splitlines(),1):
        if "Bxyzhbz" in l or "质押专户" in l: print(f"{i}: {l.strip()}")
    PY
    ```
    规则：**乱码的中文注释不可作证据**；字段名/错误码等 ASCII 部分不受影响可照用，但凡涉及"某档位/某取值的中文业务含义"，必须转码后确认（🟢）再落盘。

---

## 8. 完整实战示例

### 8.1 保证金可用余额算法逆向（jzqs 项目）

**用户请求：** "逆向 jzqs 里保证金可用余额的计算逻辑"

```jsonc
// 步骤 1+2：自然语言定位入口（实测返回 470 个候选）
{ "tool": "search_graph", "args": {
  "project": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src",
  "query": "margin available balance calculate", "format": "json", "limit": 5
}}
// 命中：...exp_calculate.CExpCalculate.GetBalance → lbm/lbm_book/exp_calculate.h:162-166

// 步骤 3：取完整 qn 后追踪调用链（qn 原样传递，带项目前缀）
{ "tool": "trace_path", "args": {
  "project": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src",
  "function_name": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src.lbm.lbm_book.exp_calculate.CExpCalculate.GetBalance",
  "direction": "both", "depth": 3, "mode": "calls", "format": "json"
}}

// 步骤 4：取源码真相
{ "tool": "get_code_snippet", "args": {
  "project": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src",
  "qualified_name": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src.lbm.lbm_book.exp_calculate.CExpCalculate.GetBalance"
}}

// 引用前核验覆盖率
{ "tool": "check_index_coverage", "args": {
  "project": "Volumes-Macintosh-HD_Data-Project-jzqs-src-src",
  "paths": ["lbm/lbm_book/exp_calculate.h", "lbmdll/GeneralBus/GeneralBus.cpp"]
}}
```

然后 Read 打开 `GeneralBus.cpp` 对应行，把公式写成带右侧对齐注释的 C++ 代码块，落入 §5 决策规则 / §7 计费影响 / §11 代码引用。输出文件：`/Volumes/Macintosh HD_Data/obsidian/100_Projects/代码逆向/20260808-margin-available-balance.md`。

> 注意：`lbm_book` 与 `lbm_book_zy` 下有同名 `GetBalance`（search_graph 结果可见），代表不同业务账簿口径。图谱帮你一次性发现这些"同名不同义"实现——**逐个取源码对比**，不要只分析第一个。这正是图谱优于盲 grep 的价值点。

### 8.2 实战示例：资料整理稿 → 源码实证稿升级（spbsrc 项目）

**场景**：已有一份纯资料整理稿（证据全是 🟢需求/数据字典 + 🟡培训 + 🔴源码未核），用户要求"基于代码知识图谱补充完善"。目标不是重写，而是**最小侵入地把 🔴 逐点升级为 🟢**。

**配方（5 步）**：

```jsonc
// ① 先读原稿，把 §10「疑点/待确认」里的每条 🔴 列成待核清单
//    例：计息源码符号、履约比例计算、交收流水、业务代码全量、集中度方向

// ② 中文业务词先翻译成代码标识符，用 search_code 定位字符串/表名
{ "tool": "search_code", "args": {
  "project": "Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc",
  "pattern": "mktzyrate", "mode": "compact", "limit": 20 }}
// 命中 GF_chkZyJZD / QryPleDebtsCollateralRate / zy_stkcontrol 等

// ③ 用 search_graph 英文符号名拿精确 qn
{ "tool": "search_graph", "args": {
  "project": "Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc",
  "query": "SettDoCommit_Cal_DEBT 质押 清算", "format": "json", "fields": ["signature"] }}

// ④ get_code_snippet 取源码真相（公式/分支/取整口径）
{ "tool": "get_code_snippet", "args": {
  "project": "Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc",
  "qualified_name": "<完整 qn>" }}

// ⑤ trace_path 拉调用链，补齐环节骨架
{ "tool": "trace_path", "args": {
  "project": "Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc",
  "function_name": "<完整 qn>", "direction": "outbound",
  "depth": 2, "mode": "calls", "format": "json" }}
```

**文档升级采用"最小侵入"结构**（保留原稿与 11 章节及业务全景章节不动）：
1. frontmatter 加 `源码实证` / 代码库状态字段；证据口径说明补一条源码来源入口。
2. 各相关章**就地补源码锚点**（如 §7 补计息公式、§8 补控制方向、§4 补源码发现的状态值）——在原句后追加，不删原文。
3. **新增「源码实证补充」章节**：每个疑点一个小节，配 C++/SQL 公式块（禁用 MathJax、带注释）、调用链、覆盖度对照表。
4. **§10 疑点重标**：已解的从 🔴 改 ✅ 并链到实证章节；仍未解的说明原因（配置表/未索引项目/运行时路径）。
5. **§11 加源码引用清单**（函数 + 文件:行号 + 用途），区分源码引用与资料出处。

**关键判断**（本次踩坑）：
- 业务代码（15xxx/25xxx）、交收流水号（4666）是**配置表数据**，源码零命中正常 → 保持数据字典 🟢，不强求源码，也不误标缺失（见 §7.14）。
- 一个业务概念常有两套口径：**集中交易侧查询展示公式**（如 `qryPleMonitorKeeprate` 实时算比例）vs **清算侧落库字段**（`keeprate`）——两者要分别标注，不能混为一谈。
- 清算侧 node 库在另一个项目（cszx），本项目逆向不到 → 诚实标 🔴 并指明"需另开项目任务"。

---

## 9. 图谱发现 → 11 章节的证据映射

| 章节 | 图谱贡献 | 必须补的源码证据 |
|------|---------|-----------------|
| 4 主流程 | `trace_path` 的调用顺序骨架 | 每步的 if/else 分支取值 |
| 5 决策规则 | `search_code` 命中所有条件判断位置 | 每个条件的完整表达式与阈值 |
| 6 状态转移 | `query_graph` 查状态字段赋值点 | 状态枚举定义与转移触发条件 |
| 7 计费影响 | `search_code` 找全扣费/退款点 | 金额、时机、幂等、竞态的逐行确认 |
| 9 数据读写 | `trace_path mode:data_flow` 的参数流转 | 实际持久化字段与表 |
| 11 代码引用 | `search_graph`/`get_code_snippet` 的 `lines` | Read 复核行号准确性 |

**记住：图谱让你"找得全"，源码让你"说得准"。两者缺一，11 章节都不完整。**

---

## 10. Dir 模式与注意事项（Dir = Discovery）

对完全陌生的代码库，用 `get_architecture(aspects=["all"])` 一次性拿到 overview + languages + packages + entry_points + routes + hotspots + layers + boundaries + clusters，作为 Bootstrapping 阶段 1（Discovery）的输入。这比原文档里的 `grep -r "class.*ViewSet"` 系列命令**更快且不依赖语言框架假设**（该命令只对 Django/FastAPI 有效，对 C++/Java 无效，而图谱支持 158 种语言）。

---

## 相关参考

- [主 SKILL](../SKILL.md) - 8 步核心工作流与 11 章节模板
- [Bootstrapping](bootstrapping.md) - 大型代码库系统化文档化
- [Advanced Modes](advanced-modes.md) - Diff / 变更影响 / Gap 分析模式
- [codebase-memory-mcp SKILL](../../../../../../skills/codebase-memory-mcp/SKILL.md) - 引擎能力与性能避坑原始记录
