# 代码知识图谱逆向核验与系统映射指南 (Graph Lookup Reference)

本文档为 `ba-to-dev` 技能的代码知识图谱专项参考。包含系统图谱映射、查询模式、降级链与证据提取规范。

---

## 1. 系统源码与代码图谱映射全景

| 系统简称 | 系统标准名称 (`system_list.csv`) | 源码物理路径 | CBM CLI 项目名 (`list_projects`) | 本地图谱支持状态 |
| :--- | :--- | :--- | :--- | :---: |
| **`jzjy`** | 集中交易系统 | `/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc/` | `Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc` | 🟢 已接入 (~38万节点) |
| **`dys`** | 低延时交易系统 / 低延时交易系统（创新域） | `/Volumes/Macintosh HD_Data/Project/dys/branches/master/tree/` | **`dys`**（2026-12-23 实测修正，旧名 `Volumes-Macintosh-HD_Data-Project-dys-branches-master-tree` 已失效） | 🟢 已接入 (~6.4万节点) |
| **`jzqs`** | 集中清算系统 | `/Volumes/Macintosh HD_Data/Project/jzqs/src/src/` | `Volumes-Macintosh-HD_Data-Project-jzqs-src-src` | 🟢 已接入 (~42万节点) |
| **`cszx`** | 交易参数管理后台系统 | `/Volumes/Macintosh HD_Data/Project/jygl/jygl_sys/` | `jygl_sys_cszx` | 🟢 已接入 (~27.6万节点) |
| **`djgl`** | 客户登记管理系统 | - | - | ⚪ 暂无图谱（跳过） |
| **`ssjs`** | 用户实时计算系统 | - | - | ⚪ 暂无图谱（跳过） |
| **`grc`** | 低延时全局风控系统 | `/Volumes/Macintosh HD_Data/Project/grc/branches/main/tree/` | `Volumes-Macintosh-HD_Data-Project-grc` | 🟢 已接入 (~1.85万节点) |
| **`jzyy`** | 集中营运系统 | - | - | ⚪ 暂无图谱（跳过） |

> **⚠️ 项目名以 `codebase-memory-mcp cli list_projects` 实测为准（2026-12-23）**：当前 5 个已注册项目为 `Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc`、`jygl_sys_cszx`、`dys`、`Volumes-Macintosh-HD_Data-Project-grc`、`Volumes-Macintosh-HD_Data-Project-jzqs-src-src`。报 `project not found or not indexed` 时**先跑 list_projects 核对真实项目名**，严禁直接判「图谱未注册」而退回全仓 grep。
>
> **低延时「域归属」提示规则（2026-12-23 用户固化）**：
> - 需求**涉及「个微交易引擎 UTE」修改，或命中「个微」/「98」/「G1」/「创新域」任一关键词**时，在交付回复主动提示用户确认拆 **`低延时交易系统（创新域）`** 创新域 Story（代码与 `dys` 图谱同源）；**只提示不自动套用**，由用户拍板；
> - 触发集合均未命中时默认 95 信创域；关键词可能为灰度/存量运行域描述，提示后以用户指示为先；
> - BA 正文系统名一律写「低延时交易系统」统称、严禁带括号域；严禁跨系统借用或混淆代码节点。

---

## 2. 图谱逆向核验前置门禁 (Checklist)

**任一命中「是」即跳过图谱逆向，文档中整体省略「（四）代码知识图谱与架构溯源」小节**：
- [ ] 改造范围为空 / 无任何代码改动点？
- [ ] 需求类型为纯参数调整、文案修改、单表字段增加（L1 轻量级）？
- [ ] 需求为纯业务/管理/流程类，不涉及任何系统代码改造？
- [ ] 涉及的系统均无本地知识图谱支持（如 `djgl` / `ssjs`）？

---

## 3. 图谱高效检索三级流水线（代码知识图谱优先 · 毫秒级引擎）

### 第一优先级：`_shared/graph_fast.py` 毫秒级图谱直查（首选，~40~180ms，2026-12-26 升级）
与 `biz-logic-query`、`reverse-engineering-business-logic`、`ba-knowledge-detail` 共用同一公共引擎，直接只读查询 `~/.cache/codebase-memory-mcp/*.db`（比 CBM CLI 快 **50×~100×**、比全仓 grep 快 **200×**，且内置 GBK/UTF-8 自动解码）：

```bash
G=~/.workbuddy/skills/_shared/graph_fast.py
python3 $G status                                                              # 五系统图谱鲜度与规模 (~320ms)
python3 $G search "ReturnFundItem" --project dys                               # 符号定位 file:start-end + qn (~40ms)
python3 $G trace "perCRReturnFund" --project jzjy --direction outbound --depth 2  # 1~2 跳调用链 (~180ms)
python3 $G coverage dys biz_impl/business/direct_repay_appoint/src/direct_repay_appoint_fee_util.cpp  # 覆盖率 (~5ms)
python3 $G snippet "lbmdll/lbm_periphery/credittran.cpp:3205-3320" --project jzjy  # 自动 GBK 解码直读源码
python3 $G gbk-grep "卖券还款" --project jzjy                                   # 仅图谱 0 命中时兜底
```

> **实测对比（2026-12-26）**：`dys` 查 `ReturnFundItem` 仅 **40ms**（原 CBM CLI 3.36s / 全仓 grep 24.1s）；`jzjy` 查 `perCRReturnFund` 2 跳调用链仅 **182ms**。`fast_prefetch.py` 第一波已默认接入本引擎。

### 第二优先级：CBM 常驻 MCP / CLI 扩展（复杂 Cypher / 架构聚类）
仅当需要复杂 Cypher（`query_graph`）、跨服务调用链或本地 `.db` 缺失时使用：
```bash
codebase-memory-mcp cli search_graph --project <CBM项目名> --query <关键词> --limit 20 --format tree 2>&1 | grep -v "level=info"
codebase-memory-mcp cli get_code_snippet --project <CBM项目名> --qualified-name <完整QN> --include-neighbors
```

### 第三优先级：图谱 0 命中兜底（funcid_index + `graph_fast.py gbk-grep`）
当图谱 0 命中（数字功能号、中文报错文案、XML/SQL 配置常量）或 `coverage` 报 `parse_partial` 时，按序回退 `interface_query.py` L1.5 与 `graph_fast.py gbk-grep`。
旧版 sqlite3 兜底（若存在 `.code-review-graph/graph.db`）：
```bash
sqlite3 "/Volumes/Macintosh HD_Data/Project/{jzjy|dys|jzqs}/.code-review-graph/graph.db" \
  "SELECT file_path, name, kind FROM nodes WHERE file_path LIKE '%关键词%' LIMIT 30;"
```
* **铁律**：文件级检索必须用 `WHERE file_path LIKE '%文件名%'`，`name` 列仅存函数与类名；
* **GRC / cszx 图谱库**：CBM 图谱统一存于 `~/.cache/codebase-memory-mcp/`（GRC=`Volumes-Macintosh-HD_Data-Project-grc.db`，cszx=`jygl_sys_cszx.db`，与 jzjy/dys/jzqs 同机制），项目目录 `.code-review-graph/graph.db` 不存在。

### 第三优先级：定向 grep 兜底 (带熔断)
* **🚨 首选内置 grep 工具（ripgrep），不要用 shell `grep -r` 全仓（2026-12-07 实测）**：

  | 方式 | jzjy 全仓搜 `sellmatchqty` | dys 全仓搜 `qty_traded` | 备注 |
  | :--- | :-: | :-: | :--- |
  | shell `grep -rl --exclude-dir=.svn` | **48.7s** | **24.1s** | 无 `--exclude-dir` 时命中首屏全是 `.svn/pristine/*.svn-base` 副本，更慢且需人工剔重 |
  | 内置 `grep` 工具（ripgrep） | **<1s** | **<1s** | 自动跳过 `.svn`/`.git` 隐藏目录，`include` 限定类型，直接返回 `文件:行号:内容` 可直接引用 |

  **结论：源码检索一律先调内置 `grep` 工具（`pattern` + `path` + `include`），命中不足再考虑 shell grep 兜底**；≈50× 提速，且免了「副本行号误写进文档」的返工风险。
* **定向优先于全仓**：已知域时优先 `spbsrc/server/proc`、`lbmdll`、`gw_impl/agw/code` 等子目录，秒级返回。
* 限定单词边界：`grep -E "(^|[^A-Za-z0-9_])KEYWORD([^A-Za-z0-9_]|$)"`
* 编码感知：GBK 源码中文需转码，英文符号直接搜；
* **5秒超时熔断**：超过 5s 未返回即降级为「未定位到精确代码，待研发确认」，严禁阻塞产出。
* **🚨 必带两参数（2026-12-07 R2612040089 实测教训）**：全仓 grep **必须**加 `--exclude-dir=.svn` 与 `--include` 限定类型，否则：
  - 不加 `--exclude-dir=.svn` → jzjy 3.5G 仓库命中**首屏全是 `.svn/pristine/*.svn-base` 二进制副本**（同一份 SQL 在 pristine 里被命中 8 次、真源只 1 次），既要人工剔重、又把耗时从秒级拉到分钟级（本轮因此两次被迫转后台、白等 2 轮）；
  - 不加 `--include=*.cpp --include=*.h --include=*.sql --include=*.xml` → 扫进 `.db`/`.zip`/二进制，同样拖慢且无价值。
  - 标准写法：`grep -rln --exclude-dir=.svn --include=*.cpp --include=*.h --include=*.sql "KEYWORD" <仓库路径>`
  - 命中后**优先看 `spbsrc/` 真源**、忽略 `spbsrc_uat/`（UAT 副本）与 `.svn/pristine/`（版本库副本），避免把副本行号写进文档。



---

## 4. 证据融入与链接格式铁律

1. **物理文件链接格式**：`[文件名.h](file:///绝对路径/文件名.h)`（空格用 `%20` 编码）；
2. **严禁在 URI 结尾添加 `#L10-L20` Hash 锚点**（会导致 macOS 协议解析失败无法跳转），行号统一填入表格独立的“行号”列；
3. **存在性门禁**：仅 `test -f` 确认存在的文件可挂载 `file://`，待新建文件使用纯文本加 `(待新建)` 标注；
4. **同名表 ≠ 文件接口生成方**：
   - 文件类接口归属以需求方口径或接口明细库登记为准，严禁凭源码中存在同名内部表推断生成方；
   - 账单/报表分工标准：数据清理/补全 = 生成方系统（如 `djgl`），数据文件生成与发送 = 消费方系统（如 `ssjs`）。

---

## 5. 数据库交叉验证（与 DB Lookup 配合）

**代码图谱定位到表名/字段/参数编码/存储过程后，必须调用「数据库查询」SKILL（/db-schema-query，`dbq <profile>`）对同一系统数据库做交叉验证**（系统图谱 ↔ 系统数据库一一对应，严禁跨系统借用）。

| 验证模式 | 图谱发现 | 数据库验证（「数据库查询」SKILL） | 产出 |
| :--- | :--- | :--- | :--- |
| ① 表结构 | 代码引用 `creditmixparam` | `INFORMATION_SCHEMA.COLUMNS` 查实际列名/类型 | 确认字段口径一致 |
| ② 参数值 | 代码读 `paramkinds='0m'` | `SELECT * FROM run.dbo.creditmixparam WHERE paramkinds='0m'` | 参数当前值，评估改动影响 |
| ③ 字典含义 | 代码用 `paramkinds` 编码判断 | `dictvalue(dictitem='Z000409')` 查中文名 | 业务语言描述参数 |
| ④ 影响分析 | 代码 `WHERE paramkinds IN (...)` | `GROUP BY paramkinds` 统计分布 | 评估批量改动波及范围 |

> **完整查询模板、系统-数据库映射、cszx 参数表速查**详见 [`references/db_lookup.md`](file:///Users/wujin/.chat/skills/ba-to-dev/references/db_lookup.md)。
> ⚠️ 数据库表名/字段名仅置于第三章技术实现，严禁暴露在评审纪要（第 3 项必须业务语言）。

---

## 6. 溯源精准性红线（防误判，P0）

> 以下规则源自 R2609160118「指定合约直接还款」溯源实测沉淀，用于避免「定位到表但业务语义不符」导致改造点判断错误。

### ① 表名语义核对（P0）
代码图谱/数据库定位到表名后，**必须核对表名前缀语义是否匹配本需求业务**，严禁仅凭表名含 `debt`/`credit`/`loan` 关键词即判定为目标表：
- `zy` = 质押（**股票质押**，如 `zy_debts`），**非融资融券**；
- `gqjl` = 约定购回线，非两融直接还款；
- `credit` = 融资融券信用（`creditdebts`/`t_credit_debts`/`node_creditdebts`）。

> ⚠️ 实测教训：曾把股票质押 `zy_debts` 误当融资融券负债表，导致改造点判断错误。核对表名语义后须在文档「明确排除」注明易混淆表及排除理由。

### ② 数据库交叉验证覆盖所有涉及系统
多系统需求必须对**每个涉及系统**的库做交叉验证（负债表 + 委托表关键字段），严禁只验证主系统后照搬结论。每系统验证产出：
- 负债表：定位字段（如 `applydate/applysno/sno/groupsno`）与目标字段（如 `contract_date/contract_sno`）是否存在；
- 委托表：目标字段是否存在，承载方式（结构对象 vs 落库列）需确认。

### ③ 溯源文件只保留直接支撑改造点的（映射表精简原则）
文件映射表**只输出与本需求改造点密切相关的文件/函数**，关联不大的**一律不输出**，每系统**建议 1-4 行**。

**正向保留清单**（满足其一才保留）：
- 改造点所在的核心交易处理函数（如 TER/CER 处理、`unictrCROrderGuaranty`）；
- 主校验/计算函数（风控校验、可提数量计算，如 `PledgeInOrOutBusinessRiskCheck`）；
- 查询/提示口径函数（如 `CreditGetStockDbzc` 提示可划转数量）；
- 直接参与改造口径的外部入口（需口径一致时，如 `perCROrderGuaranty`）。

**删除清单**（与改造点无直接关联）：
- 网关层（AGW）委托解析入口/ER 回报处理；
- 委托预处理器、业务执行器；
- 辅助/外部/未处理管理器（如 `PledgeInOrOutBizExtManager`、`RepoPledgeUndealedInfoManager`）；
- 纯回报/请求结构体（TER/CER 等，无字段增减时）；
- 报文标签定义（`BusTag.h` 等，无字段增减时）；
- 参照类（强平还款、约定购回）、同构副本（如 `lbm_book_zy/DealCredit.cpp`）；
- 摘要号/字典定义（如 `digest.h`）、memdb 联动回调层。

### ④ 委托表承载字段表述
字段承载方式统一用「**新增或复用字段**」，不武断「需新增」；具体承载方式（新增字段 vs 复用现有字段）留待实现阶段确认（对应需求矛盾审计方案 A/B）。

### ⑤ 各系统核心表命名速查
| 业务实体 | 集中交易 jzjy | 低延时 dys | 集中清算 jzqs |
|---------|--------------|-----------|--------------|
| 委托表 | `orderrec` | `t_order` | `node_orderrec` |
| 融资融券负债表 | `creditdebts` | `t_credit_debts` | `node_creditdebts` |
| 负债明细 | `creditdebtsdetail` | `t_credit_debts_detail` | `node_creditdebtsdetail` |
| 信用资金 | `creditfund` | `t_credit_fund` | `node_creditfund` |
| 息费 | （`creditdebts` 内含 `debtskind`） | `t_credit_fee` | `node_creditfee` |

---

## 7. 图谱 0 命中 ≠ 无图谱（排查流程，P0）

> 源自 R2609170003「担保品返还剔除融资数量」溯源纠错实测沉淀。

**背景**：图谱 `nodes_fts` 仅索引符号四列（name/qualified_name/label/file_path，FTS5 `content=''`），**整数常量、行注释、XML 属性值、SQL insert 值、业务中文词全不建索引** → 纯数字功能号、业务中文检索 0 命中是**常态而非图谱损伤**，**严禁据此判定「本地无图谱，待开发确认」**。

**「无图谱」标注资格门禁（P0）**：只有本文件第 1 节映射表标注「⚪ 暂无图谱（跳过）」的系统（`djgl`/`ssjs`/`jzyy`）允许省略溯源；`jzjy`/`dys`/`jzqs`/`grc`/`cszx` 五系统图谱真实存在（38万/6.5万/42万/1.85万/27.6万节点），任何检索 0 命中都必须走完整兜底链后才能给结论。

### 兜底复核链（按序执行，任一步命中即停止）

1. **L1.5 功能号注册表反查（最快）**：调用 `接口查询` SKILL 或直查 `rules-raw/.funcid_index.db`
   ```bash
   sqlite3 "/Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/.funcid_index.db" \
     "SELECT code, func_name, module, dll FROM funcids WHERE code='121315';"
   # 命中 → 已知功能名+模块，直接定位到源码
   ```
   场景：需求已给出功能号 / 业务动作可反查功能名（如「担保物转出」→121315/420415）。

2. **源码定向 grep（功能号维度）**：图谱符号检索不到的整数常量/注释/XML 属性，源码 grep 必然命中
   ```bash
   grep -rn --include=*.cpp --include=*.h --include=*.xml --include=*.sql "121315" "/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc/lbmdll"
   # 优先核对 KCBPSPD.xml（功能号↔模块）、sysfunc_init.sql（注册名）、BusTag.h 注释行、错误码 -121315●●●
   ```

3. **CBM 换词/符号检索**：符号存在时用代码符号检索（类名/函数名/文件名），不用业务中文词
   ```bash
   codebase-memory-mcp cli search_graph --project Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc --query CROrderGuaranty --limit 20 2>&1 | grep -v "level=info"
   ```

4. **sqlite 直连（file_path LIKE）**：文件级定位
   ```bash
   sqlite3 "/Volumes/Macintosh HD_Data/Project/jzjy/.code-review-graph/graph.db" \
     "SELECT file_path, name FROM nodes WHERE file_path LIKE '%unicounterStk%' LIMIT 30;"
   ```
   > ⚠️ 图谱数据实际在 `~/.cache/codebase-memory-mcp/*.db`，项目目录 `.code-review-graph/graph.db` 不存在（2026-10-20 实测）；两处路径均可尝试。

### trace_path 爆炸半径/影响范围扫描（P0#25，2026-11-13 新增）
溯源定位到核心改造函数后，用 `trace_path` 评估「改这个点影响谁」。`--help` 已核实的真实参数：
```bash
# direction: inbound=向上游「谁调用我」(改动入口影响面) / outbound=向下游「我调用谁」(改动数据流出口)
# depth=扫描深度，--risk-labels 加跳数风险分级(CRITICAL/HIGH/MEDIUM/LOW)，--format tree/json
~/.local/bin/codebase-memory-mcp cli trace_path --project <CBM项目名> \
  --function-name <核心函数> --direction inbound --depth 3 --risk-labels --limit 20 --format tree
~/.local/bin/codebase-memory-mcp cli trace_path --project <CBM项目名> \
  --function-name <核心函数> --direction outbound --depth 2 --limit 20 --format tree
```

> ⚠️ **CLI 局限（2026-11-13 实测）**：`trace_path` CLI 的 `--function-name` 同名函数会返回 `ambiguous` 歧义（如 DealCredit.cpp 与 lbm_book_zy/DealCredit.cpp 各有一个 `RepayContractDebets`），需用 `search_graph` 先定位唯一符号再 trace；CLI 不接受 qualified_name/JSON 精确消歧（RC=1），**批量/精准影响范围扫描建议走 MCP 常驻服务器（原生 JSON-RPC 可传完整符号）**。

要点：每涉及系统的核心改造函数各扫一次（函数 1 ↔ 扫描 1，禁止反复深扫）；优先 `inbound` 看入口调用方广度，必要时补 `outbound`；结论写入第四章审计「影响范围分析」专项；熔断同 P0#25（至多 1~2 次/改造点）。

### 结论口径
| 情况 | 允许写法 |
| :--- | :--- |
| 四步兜底全未命中 + 系统有图谱 | 「图谱检索未定位到精确代码」+ 明确列出已试过的检索词/功能号（**严禁写「本地无图谱」**） |
| 系统本身无图谱（`djgl`/`ssjs`/`jzyy`） | 「本地无图谱，待开发确认」 |
| 定位到真实代码 | 挂 file:// 链接 + 行号，写入溯源映射表 |

---

## 8. 业务概念→代码符号预映射字典（首查命中率优化，2026-11-09 新增）

> **用法**：CBM `search_graph` 用业务中文检索 0 命中是常态（FTS 仅索引符号四列），**首查优先用代码符号**（英文函数名/类名/文件名）而非业务中文，命中率从 ~10% 提升至 ~70%+。根据需求业务域查本表，用映射的代码符号直接 `search_graph --query <英文符号>`；映射表未收录时才降级为业务中文 + §7 兜底链。

> **持续积累规则**：每次溯源定位到新代码符号后，自动追加到本表供后续需求首查复用。

### 两融-担保品

| 业务概念 | 系统域 | 代码符号（首查关键词） | 源码文件 | 沉淀来源 |
| :--- | :--- | :--- | :--- | :--- |
| 担保品返还/转出 | jzjy | `CROrderGuaranty` / `CreditGetStockDbzc` / `perCROrderGuaranty` | lbmdll/ | R2609170003 |
| 担保品转入/转出校验 | jzjy | `PledgeInOrOutBusinessRiskCheck` | lbmdll/ | R2609170003 |

### 两融-还款链路

| 业务概念 | 系统域 | 代码符号（首查关键词） | 源码文件 | 沉淀来源 |
| :--- | :--- | :--- | :--- | :--- |
| 指定合约直接还款 | jzjy | `perLoanFundRepay` / `SettDoCommit_Repay_DEBT` / `SettDoCommit_Repay_FUNDSTK` | loantran.cpp / SettCrdMatchCommit.cpp | R2609160118 |
| 指定合约直接还款 | dys | `ProcessDirectRepayAppoint` / `DirectRepayAppoint` / `ReturnFund` / `GetRepayItems` | direct_repay_appoint*.cpp | R2609160118 |
| 本笔融资偿还数量算法（精度对齐） | dys | `ReturnFundItem` / `credit_fund_debt_stk_repay_switch_` / `stk_effect` / `RoundAmtDivideAmt(credit_repay,clear_amt)` / `repay_qty`（**全库唯一计算点**） | direct_repay_appoint_fee_util.cpp:185-220 | R2612150052 |
| 指定合约直接还款 | jzqs | `RepayContractDebets` / `GetRepayOrderOfRzamt` / `GetRepayOrderOfRqqty` / `GetRepayOrderOfOther` / `RepayCreditDebets` | DealCredit.cpp | R2609160118 |
| 还款顺序（融资金额） | jzqs | `GetRepayOrderOfRzamt` | DealCredit.cpp | R2609160118 |
| 还款顺序（融券数量） | jzqs | `GetRepayOrderOfRqqty` | DealCredit.cpp | R2609160118 |
| 还款顺序（息费优先） | jzqs | `GetRepayOrderOfOther` | DealCredit.cpp | R2609160118 |
| 融资负债减免（DR 回调落库） | jzjy | `DYSCreditdebtsBackCall` | memdb/src/lbm/lbm_stdfast_memdb/dysfastcallback_comm_business.cpp | R2608110032 |
| 融资负债减免（DR 接口，700805单条/700816批量） | jzjy | `tagstdDYSCreditdebtsBackCall` | lbmdll/lbm_stdfast/BusTag.h | R2608110032 |

### 两融-融券高流通市值

| 业务概念 | 系统域 | 代码符号（首查关键词） | 源码文件 | 沉淀来源 |
| :--- | :--- | :--- | :--- | :--- |
| 融券高流通市值兜底 | jzqs | `CalAmtBacktoFrz` / `CalAmtBack` | DealCredit.cpp | R2611050089 |
| 日间高流通剩余市值 | jzqs | `m_dbExteffectamt` / `FBG3` | DealCredit.cpp | R2611050089 |

### 两融-融资保证金比例（监管逆周期调节）

| 业务概念 | 系统域 | 代码符号/参数/字段（首查关键词） | 源码文件/表名 | 沉淀来源 |
| :--- | :--- | :--- | :--- | :--- |
| 公司默认融资保证金比例 100%→80% | dys/jzjy | `124305/124306`（信用保证金比例设置/查询）；参数字段 `marginratefund` | 表 `creditmargin`(jzjy_creditmargin)；参数中心文件 `S05` | R2611240098 |
| 客户个性化保证金比例 | dys/jzqs | `124728/124729`(新) / `124381/124382`(旧)；`Marginratefund` | 表 `node_custdepositcfg`（`marginratefund`/`marginratestk`）；集中清算 `400000500026/027` | R2611240098 |
| 客户保证金比例模板 | dys | `124381/124382`；文件 `S09` | 表 `custtargetmodel` | R2611240098 |
| 保证金可用余额 ⑦ 项 | dys | `⑦=Σ融资买入金额×融资保证金比例`（保持现有逻辑不变） | R2603310051 已固化口径 | R3310051+R2611240098 |
| 排除：无委托清算存量迁移 | jzqs | 集中清算批量改存量融资合约保证金比例（他组） | — | R2611240098 |
| 存量两步调整规则（集中清算主改造） | jzqs | ①无个性化客户→仅调未了结、剔除个性化客户（xls清单）、≤0.8不调、非融资标的不调、按【融资保证金比例调整证券明细】清单生效；②再按【个性化融资保证金比例调整客户明细】将指定客户全部未了结合约设清单指定值 | 集中清算系统（他组·主改造） | R2611240098-V.3 |

### 委托表合约编号承载

| 业务概念 | 系统域 | 代码符号/字段（首查关键词） | 源码文件/表名 | 沉淀来源 |
| :--- | :--- | :--- | :--- | :--- |
| 委托表合约编号复用 | jzjy/dys/jzqs | `bankfrzsno` | orderrec / t_order / node_orderrec | R2609160118 |

### 成交汇总 / 卖券还款口径（2026-12-07 R2612040089 沉淀）

| 业务概念 | 系统域 | 代码符号/字段/功能号（首查关键词） | 源码文件/表名 | 沉淀来源 |
| :--- | :--- | :--- | :--- | :--- |
| 当日成交汇总-按个股（集中交易） | jzjy | 功能号 `411538`；存储过程 `up_perqrymatchdetailForHNW` | server/proc/add_per_proc.sql:4886-4995 | R2612040089 |
| 当日成交汇总-按买卖方向 / 按市场 | jzjy | `410516` / `411537` / `410970`(含港股通) | add_per_proc.sql | R2612040089 |
| 当日成交汇总-按信用交易摘要 | jzjy | `420516`；存储过程 `up_perqrycrmatchsum` | add_per_proc.sql:3302-3400 | R2612040089 |
| 卖出成交数量（汇总字段） | jzjy | `sellmatchqty`（买入 `buymatchqty`、金额 `sellmatchamt`/`netbuymatchamt`） | add_per_proc.sql:4936-4937、4976-4977 | R2612040089 |
| 买卖方向白名单聚合 | jzjy | `bsflag in ('0S','0f','0g','0h','0i','0j','0r','1s','3e','3f','3g','3h')`（买入侧 `0B','0a'...'3d'`） | add_per_proc.sql:4934-4937 | R2612040089 |
| **卖券还款（信用交易摘要）** | jzjy/dys | **`creditdigestid='u'`**（字典 `Exyjyzy`）；结算常量 `D_SETT_XYJY_MQHK 221203`；**买卖类别 `Emmlb` 无此项、`ZZ`=直接还款** | lbmdll/GeneralBus/digest.h:1948；run.dbo.match.creditdigestid | R2612040089 |
| 当日成交汇总（低延时） | dys | `7301764`(按个股) / `7301726`(按买卖方向) / `7390727`(信用版, `collect_type` 控摘要维度)；应答 `7401764` / `7490727` | gw_impl/agw/code/.../V2/*trade_security_collect* | R2612040089 |
| 低延时成交汇总结果组包 | dys | `PktExternalQueryResultTradeSecurityCollectV2Processor`；字段 `sell_total_qty_traded`/`buy_total_qty_traded`/`sell_total_value_traded`；聚合源 `p->trade_collect_array`（**仅搬运，不含计算**） | gw_impl/agw/code/internal_message_processor/V2/pkt_external_query_result_trade_security_collect_processor_v2.cpp:92-95 | R2612040089 |
| 低延时查询下发通道 | dys | `GetChannelUnsafe("QueryGwQe")` | gw_impl/agw/code/external_message_processor/V2/agw_msg_ext_query_trade_security_collect_processor_v2.cpp:34 | R2612040089 |
| **行权融资可委托数量/额度封顶** | jzjy | `412020` `perGqjlrzQryOrderqty` / `412021` 试算；`dbMaxRzamt0 = dbLimitamtTot - dbLimitamtUsed`；表 `gqjlrz_tarstk.limitamt`、`gqjlrz_contract.sum(initamt)`、`gqjlrz_custright.limitamt`、`gqjl_warrantcode`；`gqjlrz_limitctrl` 已注释停用 | lbmdll/lbm_periphery/LBMExport.cpp:18574/:18602；gqjl.cpp:2281/:2495/:3004 | R2612070136 |
| **两融展期与资金账户上场标志** | jzjy/dys | `420434` 展期申请入口（`Fundinfo.cStatus`/`cCreditflag`/`cifacctctrl.amlrisklevel=1`）；`420433`/`420435` 查询；低延时 `124760`/`124761`；资金账户上场结构 `FundAccountInfo`（25 列，含 `is_double_partition`/`is_order_forbit`，**无禁止展期标志**）；合约级 `CreditDebtsDetailStrcut::ext_kind2`（限制展期标识 0/1，第 66 列，不区分融资/融券） | lbmdll/lbm_periphery/credittran.cpp:14540；file_convert/te_struct.h:95/:396；te_struct.cpp:119/:265/:278/:2757 | R2610260013 |
| **约定购回参数迁移与审核** | jzjy/cszx | `sysSetEngageAlert`（盯市预警参数设置）、`sysSetEngageLimit`（总规模设置）、`sysGetEngageAlert`；表 `en_alertparam`（`alertkind`/`triamt`/`stepamt`）、`en_control`（`enbal`/`enavl`）、`paramqueryconfig`（`paramid=170993`）；内部号 `111205`/`111206`/`111207`（fwzl 未收录） | lbmdll/lbm_sys/sysEngage.cpp:1009~1501/:1561~1806(jzjy)、:1063~1582/:1642~1783(cszx)；LBMExport.cpp:1367/:390(jzjy)、:1641/:472(cszx)；lbm_trdmngcounter/SysSet.cpp:17810 | R2612240467 |

> **首查陷阱（R2612040089 实测）**：`grep 7301764` 在 dys 源码 **0 命中**（功能号→查询映射在配置/服务治理侧，不在代码），**不能据此判「无改造点」**；同理业务中文「成交汇总」只能命中 AGW + dxs + adapter.xml，命中不到聚合实现。查低延时成交汇总聚合必须走「功能号 → fwzl 接口 → 上游通道 → 内部查询引擎」链路，或直接查 df/fwzl 配置。


> **扩展规则**：本表未覆盖的业务概念，按以下顺序首查：
> 1. 从需求原文提取**英文功能号**（如 `121315`）→ §7 兜底链 L1.5 功能号注册表反查
> 2. 从需求原文提取**代码符号线索**（函数名/类名/文件名片段）→ `search_graph --query <英文符号>`
> 3. 业务中文 → `search_graph --query <中文>` （命中率低但仍需尝试）
> 4. §7 兜底链完整执行（L1.5 → grep → CBM 换词 → sqlite 直连）
> 5. 定位到新代码符号后追加到本表

> **🔁 回填纪律（2026-11-23 固化，结合工程复盘 CBM 提速）**：本表的"持续积累"是**硬性执行项，不是可选项**，否则下次同类需求首查仍是 0 命中重启 fallback，CBM 从低估命中率重新爬升。
> - **触发点（任一即回填）**：① 本次溯源新定位到的代码符号／字段／表名（区别于 §8 已有行）；② fallback 链中由 grep / sqlite / funcid 找到的首查未命中的符号；③ 用户澄清给出的英文符号（并入 `KEYWORD_MAP`）。
> - **回填内容**：`业务概念 | 系统域 | 代码符号/字段 | 源码文件/表名 | 沉淀来源(R号)`，来源必填 R 号以追溯。
> - **落盘时机**：本需求文档落盘**同时**追加本表（同一轮完成，不滞后到"以后有空再说"）。
> - **收益**：CBM 首查命中率是本技能最大提速杠杆（英文符号精准查询 3~5.4s / 次；旧估 30~120s 仅适用于中文词盲搜），每回填一行即消一次后续 fallback。
