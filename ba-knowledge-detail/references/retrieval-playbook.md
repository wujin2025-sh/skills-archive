# 多源检索与取证操作手册

> 本文件供 `ba-knowledge-detail` 步骤 4 执行检索时查阅。**注意**：本手册中所有工具名、项目名、快照状态、文件路径仅用于检索过程，**严禁写入最终对外共享的 `ba-*.md` 成品**。

---

## 一、知识源矩阵（5 主源 + 1 可选直查源）

| 知识源 | 检索工具 | 侧重内容 | 权威性 | 鲜度信号 |
|---|---|---|---|---|
| **① Obsidian 工作区** | 文件系统直读（优先）+ `wiki_search`/`wiki_query`/`wiki_outline`/`wiki_neighbors` | `200_Knowledge/` 编译结论、`100_Projects/需求分析` 与 `代码逆向` 原料 | 编译结论高；代码快照仅锚点内 | `verified` + `staleness` |
| **② OpenViking MCP** | `openviking_search` / `openviking_find` / `openviking_read` | 需求历史、行业测试语料库（交易所规则） | 仅作线索（交易所原文除外） | 规则发文号 |
| **③ 本地代码知识图谱（Graph-First 优先）** | **首选 `_shared/graph_fast.py`**（~40~180ms：`status`/`search`/`trace`/`coverage`/`snippet`）+ `codebase-memory-mcp` 常驻 MCP（复杂 Cypher/`get_architecture`） | 本地已索引系统（jzjy/cszx/grc/dys/jzqs）实现逻辑、调用链、数据流 | 高（仅锚点内 + 过覆盖守卫） | `indexed_at` + `staleness` |
| **④ OpenDeepWiki MCP** | `list_repositories` / `search_docs` / `read_doc` / `search_code` / `analyze_call_logic` | 本地未索引的远程仓、文档视角补充 | 高（需警惕远程快照滞后） | 仓快照状态 |
| **⑤ fwzl-mcp**（服务治理） | `functionQueryServiceByKeyWord` / `functionQueryServiceBySystemName` / `serviceManage-queryFunction` / `queryServiceParameterByFuncCode` | 业务功能号、出入参契约 | 高（有覆盖边界，见下） | 功能号即锚点 |
| **⑥ 数据库直查（可选补充）** | `dbq jzjy_sit/cszx_sit/dys95/jzqs_sit` 或 DBX MCP | 参数表（`paramcfg`）、字典表（`tradingconfigdb.t_dict`、`marketerrmsg`）、委托/回报字段结构 | 高（SIT 现网结构） | 实时 |

> **旧工具淘汰**：Obsidian 旧别名 `search_simple`/`vault_read`/`vault_list`/`vault_get_document_map`/`vault_search_query` 已废弃，勿用。

---

## 二、按问题选源与并行策略

| 问题类型 | 优先源 |
|---|---|
| 业务定义 / 既有规则 / 术语 | Obsidian `200_Knowledge/` |
| 本地系统实现逻辑（jzjy / jygl / grc / dys / jzqs） | **codebase-memory-mcp** → 对照 `100_Projects/代码逆向` |
| 本地未索引的远程仓实现 | OpenDeepWiki → 对照 `100_Projects/代码逆向` |
| 调用链 / 数据流 / 变更影响面 | **codebase-memory-mcp** `trace_path`（`calls`/`data_flow`/`cross_service`）+ `detect_changes` |
| 接口功能号 / 出入参 | fwzl-mcp（柜台菜单/报表类功能号补查本地源码与功能注册表） |
| 参数配置表 / 数据字典值 | `dbq` 数据库直查（按需）+ 参数中心图谱（`jygl_sys_cszx`） |
| 需求背景 / 历史案例 | Obsidian `100_Projects/需求分析` + OpenViking |
| 监管规则（交易所 / 中登 / 证监会） | OpenViking 语料库 / Obsidian / 外部规则文档 |

**性能与并行纪律**：
- **并行发查**：独立知识源（Obsidian / OpenViking / CBM / fwzl-mcp）必须在同一轮并发发起，避免串行逐个等待。
- **按模式控量**：
  - **全量生成模式**：涉及的所有主源至少查一次；同一系统在本地图谱与 OpenDeepWiki 均命中时以本地图谱为准，不重复计为两条独立实证。
  - **轻量增量模式**（已有 `ba-*.md` 局部刷新）：仅针对变更需求号/指定章节做定向检索，跳过全量 5 源扫库。
- **溯源熔断**：同一问题溯源不超过 2~3 轮，确认核心业务口径即停止深挖，未命中项如实标注「未检索到，需人工补充」。

---

## 三、codebase-memory-mcp 调用规范（本地代码图谱）

### 3.1 本地已索引项目映射（按系统选，不按业务名选）

| `project` 参数值 | 对应系统 | 根目录 |
|---|---|---|
| `Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc` | 集中交易 jzjy | `/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc` |
| `jygl_sys_cszx` | 交易参数管理 / CSZX | `/Volumes/Macintosh HD_Data/Project/jygl/jygl_sys` |
| `dys` | 低延时交易 dys（Git 工作树） | `/Volumes/Macintosh HD_Data/Project/dys/branches/master/tree`（⚠️ 索引根为 `branches/master/tree`，非顶层） |
| `Volumes-Macintosh-HD_Data-Project-grc` | GRC 风控 | `/Volumes/Macintosh HD_Data/Project/grc` |
| `Volumes-Macintosh-HD_Data-Project-jzqs-src-src` | 集中清算 jzqs | `/Volumes/Macintosh HD_Data/Project/jzqs/src/src` |

> `list_projects` 查不到 ≠ 从无图谱：先查 `~/.cache/codebase-memory-mcp/*.db` 与历史记录，必要时按上表路径用 `index_repository` 重建。

### 3.2 标准四步法（Graph-First 毫秒级优先）

1. **首选公共引擎 `_shared/graph_fast.py`（~40~180ms）**：与 `reverse-engineering-business-logic` / `biz-logic-query` / `ba-to-dev` 共用，直接只读查询 `~/.cache/codebase-memory-mcp/*.db`，彻底替代慢速 CLI 循环与全仓盲 grep：
   ```bash
   G=~/.workbuddy/skills/_shared/graph_fast.py
   python3 $G status                                                             # 核对五系统项目名与索引鲜度 (~320ms)
   python3 $G search "ReturnFundItem" --project dys                              # 毫秒级定位 file:start-end + qn (~40ms)
   python3 $G trace "perCRReturnFund" --project jzjy --direction outbound --depth 2  # 1~2 跳调用链 (~180ms)
   python3 $G coverage dys biz_impl/business/direct_repay_appoint/src/direct_repay_appoint_fee_util.cpp  # 覆盖核查 (~5ms)
   python3 $G snippet "lbmdll/lbm_periphery/credittran.cpp:3205-3320" --project jzjy  # 自动 GBK 解码直读源码
   python3 $G gbk-grep "卖券还款" --project jzjy                                  # 仅图谱 0 命中时兜底
   ```
2. **复杂图查询再调常驻 MCP**：仅当需要复杂 Cypher（`query_graph`）、跨服务调用链或架构聚类（`get_architecture`）时调 `codebase-memory-mcp` MCP 工具；`search_graph` 仍用英文符号 `name_pattern`，`get_code_snippet` 传完整 `qualified_name`。
3. **覆盖守卫**：引用前跑 `graph_fast.py coverage`（或 `check_index_coverage`）检查 `indexed_at` 与 `parse_partial`；有缺口范围必回读源码原文。
4. **合规转译**：取证完毕后按第四节第 4 条将代码逻辑转译为业务语言写入成品，严禁残留源码细节与工具名。

### 3.3 实测踩坑与 P0 兜底复核链

- **图谱 0 命中 ≠ 无图谱（P0）**：jzjy/dys/jzqs/grc/cszx 五系统图谱真实存在。0 命中按序走四步兜底：
  1. `interface_query.py` L1.5（`funcid_index.db` 反查功能号 → 功能名 → 模块）
  2. 源码 grep（优先 `KCBPSPD.xml` / `sysfunc_init.sql` / `BusTag.h` 注释行）
     - **⚠️ jzjy GBK 源码中文 grep 必加 `LC_ALL=C` + `iconv`**：macOS grep 在 UTF-8 locale 下遇 GBK 字节会静默跳过。正确用法：`LC_ALL=C grep -rn "$(printf '关键词' | iconv -f UTF-8 -t GBK)" --include='*.cpp' .`，读文件用 `iconv -f GBK -t UTF-8`。
  3. CBM 符号检索（类名/函数名）
  4. sqlite 直连 `file_path LIKE`
  - 四步全未命中才标「未检索到，需人工补充」，**严禁写「本地无图谱」**。
- **仅用 v0.10.0 真实工具名**：`list_projects` / `index_status` / `check_index_coverage` / `search_graph` / `query_graph` / `search_code` / `get_code_snippet` / `get_graph_schema` / `get_architecture` / `trace_path` / `detect_changes` / `ingest_traces` / `manage_adr` / `index_repository` / `delete_project`。旧文档里的 `search_symbols` / `trace_dependencies` / `analyze_impact` / `find_dead_code` / `cypher_query` 不存在；`semantic_query` 是 `search_graph` 参数。
- **禁止无起点全边 Cypher**：先 `search_graph` / `trace_path` 定位起点再查子图，避免 1.4M 边全扫超时。

---

## 四、其他关键检索守卫

1. **服务治理平台（fwzl）覆盖边界**：fwzl 只登记业务功能号（`12xxxx` / `21xxxx` / `4000005xxxxx` / `1xxxxxxxxxxx` 微服务等），**`111xxx` / `150xxx` / `817xxx` / `215xxx` 等柜台菜单与报表类功能号不登记在 fwzl**——查不到属接口库覆盖边界，严禁据此判「接口不存在」，应通过系统内功能注册表与源码核验。
2. **远程 OpenDeepWiki 快照滞后守卫**：远程仓索引快照可能滞后于本地工作树，`search_code` 0 命中不可直接判「代码不存在/开关未落地」，须以本地图谱 + 本地源码 grep + `git log` 交叉复核。
3. **跨市场严谨性守卫（第六章强制）**：多市场对比中，凡某市场某维度未检索到规则文本，一律标「**未覆盖**」，严禁臆断「不支持」；仅当规则文本明确排除时才标「不支持」并附出处。跨市场检索时每个市场至少查一次。
4. **源码转业务语言（v2.5.4 合规）**：检索到的代码逻辑、函数名、文件名、行号必须在入正文前转译为业务语言（如「先算比例系数、再按数量向下取整」），**严禁把源码实现细节直接写入成品**。
