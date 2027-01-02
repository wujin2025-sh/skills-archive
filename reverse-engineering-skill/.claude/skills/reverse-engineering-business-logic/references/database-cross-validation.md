# 数据库交叉验证：给逆向结论补上第四源（DB）

*Last updated: 2026-12-26*
*适用：GTHT 交易类代码逆向；把「代码事实 × 需求意图 × 监管依据」三源对照升级为含真实数据库实测的四源体系（DBX MCP + `dbq` 直查双通道）*

---

## 0.5 双通道兜底策略：DBX MCP → `dbq` CLI 直查（2026-12-26 新增）

当 DBX MCP 报 `TLS handshake eof`、`18456`（SQL Server 登录失败）或 `1045 Access denied` 时，**不要直接放弃数据库实证并标 🔴**——立即切换本机已固化的 `dbq` CLI 直查通道（已加入 PATH `/usr/local/bin/dbq`，自动加载 `.db_credentials`，免手工输密码）：

| `profile`（位置参数） | 对应系统与数据库 | 典型用途与避坑 |
|---|---|---|
| `jzjy_sit` | 集中交易 SQL Server（`run` 库，pymssql TDS 7.0） | 查 `run.dbo.orderrec`、`en_control`、`creditdebts`、`marketerrmsg`；仅 `run` 库可读 |
| `cszx_sit` | 参数中心后台 SQL Server（`run` 库） | 查 `paramcfg`、`paramroutecfg`、`dictindex`、`dictvalue`、`en_alertparam`；仅 `run` 库可读 |
| `dys95` | 低延时 SIT MySQL 8 | 查 `tradingdb.t_order`、`t_order_status`、`sourcedatadb.t_orderrec`；**字典表查 `tradingconfigdb.t_dict`**（勿查 `tradingdb.t_dict`） |
| `jzqs_sit` / `jzqs_comm_sit` | 集中清算 OceanBase（`node` / `comm` 库） | ⚠️ **禁止 `--search-field` 全库扫**（node 库过大 60s 超时 2013），须用 `--table 库.表` 或 `--search-table` |

常用只读命令（`dbq --list` 查看全部 profile）：
```bash
dbq jzjy_sit --table run.dbo.en_control
dbq cszx_sit --search-table alertparam
dbq dys95 --table tradingconfigdb.t_dict
```
> 只有 **DBX 与 `dbq` 双通道均失败**时，才在 front matter 标 `🔴 未完成`；同样严格遵守「只读不写、SIT 不外推生产、标注 profile·库·表·环境·时间」。

---

## 0. 为什么必须有数据库这一源

代码图谱能回答"系统**按设计**怎么做"，但有三类事实它永远答不了——而这些恰恰是逆向文档最容易出错、最常被业务挑战的地方：

| 盲区 | 现象 | 只有数据库能回答 |
|------|------|----------------|
| **配置表常量** | 业务代码、交收流水号在源码 grep / 图谱**零命中** | `comm_busidefine` 等配置表里到底配了哪些值 |
| **枚举实际取值** | 源码里 `status` 判断了 `0/1/6/7`，但线上是否还有别的值？ | `SELECT DISTINCT status` 看真实分布，常发现未文档化状态 |
| **表结构与字段真相** | 需求文档/数据字典写的字段，代码里真的用了吗？类型/精度一致吗？ | `DESCRIBE` / `SHOW COLUMNS` 拿权威列定义 |
| **公式结果对不对** | 源码公式看懂了，但取整/舍入是否如预期？ | 抽样真实数据、按源码公式重算、与落库值比对 |

**核心判断**：数据库实测结果是 **🟢 已实证**（与源码行号同级），但必须**标注环境与时间**——SIT 测试库的取值分布不等于生产规则，配置表数据是"当前配置"而非"业务定律"。

> 与既有经验的关系：`codebase-memory-integration.md` §7 避坑 14 已明确"配置表数据源码零命中属正常，应查数据库配置表"。本章把这条从"避坑提示"升级为**可执行的第四源工作流**。

---

## 1. DBX 工具速查（本机实测签名）

工具经 `ToolSearch` 加载后用 `DeferExecuteTool` 调用。参数名以下表为准，**不要凭记忆猜**。

### 1.1 连接发现与管理

| 工具 | 关键参数 | 用途 |
|------|---------|------|
| `mcp__dbx__dbx_list_connections` | 无参数 | **必须第一步**——拿真实连接名/ID/类型/库名，禁止猜连接名 |
| `mcp__dbx__dbx_open_session` | `connection_id` 或 `connection_name`、`database` | 开有状态会话，跨调用保持 `USE`/`SET`/临时表；返回 `session_id` |
| `mcp__dbx__dbx_close_session` | `session_id`（必填） | 用完关闭，空闲 30 分钟自动过期 |

### 1.2 结构探查（只读）

| 工具 | 关键参数 | 用途 |
|------|---------|------|
| `mcp__dbx__dbx_get_schema_context` | `connection_name`、`database`、`tables`(数组)、`max_tables`(1-20) | 写 SQL 前拿紧凑表/列上下文，**首选** |
| `mcp__dbx__dbx_list_tables` | `connection_name`、`database`、`schema` | 列举库内表与视图，用于"表名不确定"时 |
| `mcp__dbx__dbx_describe_table` | `table`（必填）、`connection_name`、`database`、`schema` | 取单表列定义（结构验证主力） |

### 1.3 数据实证（只读）

| 工具 | 关键参数 | 用途 |
|------|---------|------|
| `mcp__dbx__dbx_execute_query` | `sql`（必填）、`connection_name`、`database`、`session_id`、`cell_char_limit` | 执行 SQL，**最多返回 100 行**；长文本用 `cell_char_offset` 翻页 |
| `mcp__dbx__dbx_execute_and_show` | `sql`、`connection_name`、`database` | 在 DBX 桌面端 UI 展示结果（需 DBX 运行），适合人工复核 |
| `mcp__dbx__dbx_open_table` | `table`、`connection_name`、`database` | 桌面端打开整表浏览 |

### 1.4 非关系型（按需）

| 工具 | 关键参数 | 用途 |
|------|---------|------|
| `mcp__dbx__dbx_execute_redis_command` | `command`（必填）、`connection_name`、`db` | Redis 键值/缓存态核对 |
| `mcp__dbx__dbx_send_message` | `topic`、`payload_base64`（必填） | Kafka/RocketMQ/RabbitMQ 消息验证（**写操作，逆向一般不用**） |
| `mcp__dbx__dbx_add_connection` | `name`、`db_type`、`host`（必填） | 新增连接（**配置变更，逆向不用**） |

**标准动作链：**
```
list_connections(拿真实连接) → get_schema_context(拿表/列) → describe_table(核结构)
      → execute_query(SELECT 实证) → 回填四源对照表 + §10 疑点重标
```

---

## 2. 本机真实连接映射（2026-11-20 `list_connections` 实测）

> 下表"连接元数据"（名称/类型/Host/Port/库名）来自 `list_connections`，**可靠**；"业务归属"列除已验证项外为**按命名推断，须现场核实**，不得直接写进文档当结论。环境后缀 `sit64` 表明是 **SIT 测试环境**。

| 连接名 | 类型 | 库 | 业务归属（推断/已验证） | 逆向典型用途 |
|--------|------|----|----------------------|------------|
| `jzqs-sit64-comm` | mysql | `comm` | ✅ 配置库（业务代码/数据字典） | **`comm_busidefine` 业务代码、流水号、参数配置**——图谱零命中项来这里查 |
| `jzqs-sit64-jj` | mysql | `node` | ✅ 业务库（清算/合约数据） | `node_zy_debts`、`node_zy_sectionrate` 等 `node_` 前缀表 |
| `jzjy-sit64` | sqlserver | — | 集中交易（按命名推断） | 交易侧 `jzjy_`/`zy_` 前缀表、委托/合约状态 |
| `cszx-sit64` | sqlserver | — | 集中清算（按命名推断） | 清算侧落库、逐日计提（图谱项目 cszx 的 DB 对应） |
| `cfcg-sit64` | sqlserver | — | 按命名推断，待核实 | 暂不用于结论 |
| `dys-95` / `dys-95-query`（旧密码失效） | mysql | `basedb` | ✅ 低延时 95 域（2026-12-02 已验证） | 见下方专用连接 `dys-95-query-new` |
| **`dys-95-query-new`** | mysql | `basedb` | ✅ 低延时 95 域 SIT（2026-12-02 用户供凭据后实测） | 三张保证金核心表在 `sourcedatadb`/`tradingconfigdb` 双库，详见下方 |
| `kjpt` / `kjpt-wujin` | mysql | `gtjakjpt` | 金融科技平台（按命名推断） | 需求/流程平台数据交叉核对 |

**连接与代码图谱的对应关系**（关键）：
- 图谱项目 `jzjy-spbsrc`（集中交易 C++ 源码）↔ DB 连接 `jzqs-sit64-comm`（配置）+ `jzqs-sit64-jj`（业务）。
- 图谱是**静态 AST**，DB 是**当前数据**；两者互补，不是替代。源码里看到的分支，去 DB 看它是否真有数据、配置是否启用。

> ⚠️ 本次实测：对 `jzqs-sit64-comm` / `jzqs-sit64-jj` 调用 `get_schema_context` / `describe_table` 均返回 `ERROR 1045 (42000): Access denied ... (using password: NO)`。**这是凭据未配置，不是工具或连接名错误**。处理方式见 §6 避坑 1。

**低延时（dys）连库要点（2026-12-02 实战）**：
- 默认库 `basedb` 无业务表；`SHOW DATABASES` 可见 17 库，保证金/信用类表集中在 **`sourcedatadb`（源数据·参数下发落地）** 与 **`tradingconfigdb`（交易配置下发，带 `data_status` 状态位）**。
- **源码/共享内存表名无 `t_` 前缀，DB 落地表带 `t_` 前缀**：源码 `creditmargin` / `cust_margin_rate` / `credit_target_stk` → DB `t_credit_margin` / `t_cust_margin_rate` / `t_credit_target_stk`。定位手法：`information_schema.TABLES WHERE TABLE_NAME LIKE '%margin%' OR …`（本连接可用），再对命中表 `describe`。
- 精度口径：三表 `marginratefund`/`marginratestk` 均 `decimal(12,8)`；SIT 实值融资 `0.80000000`、融券 `1.00000000`（印证 R2611240098 融资 100%→80% 调整已落地）。**SIT 值不得外推生产**。
- 凭据：`dys-95-query` 旧密码失效报 `1045`；用户提供新凭据后新建 `dys-95-query-new`。凭据只存用户级 `MEMORY.md`，**禁止写入 vault 文档或 SKILL**。

---

## 3. 五类交叉验证手法（按逆向需求选用）

### 3.1 结构验证 —— 表/字段是否真实存在

**何时用**：源码或数据字典提到某表/字段，要确认线上结构是否一致（字段有没有、类型/长度/精度）。

```sql
-- 结构：列定义、类型、可空性
DESCRIBE node_zy_debts;
-- 或
SELECT COLUMN_NAME, DATA_TYPE, NUMERIC_PRECISION, NUMERIC_SCALE, IS_NULLABLE
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = 'node' AND TABLE_NAME = 'node_zy_debts'
ORDER BY ORDINAL_POSITION;
```

**判定**：字段缺失 / 精度与源码变量不符 → 代码可能读的是别的库或旧版本，写进 §10（⚠️ 冲突）。

### 3.2 枚举验证 —— 发现未文档化取值

**何时用**：代码 `switch/if` 判断了若干状态值，要确认真实数据是否还有别的取值。

```sql
-- 状态分布 + 计数，常发现文档没写的值
SELECT status, COUNT(*) AS cnt
FROM node_zy_debts
WHERE ...               -- 加时间/业务类型范围，避免全表扫描
GROUP BY status
ORDER BY cnt DESC;
```

**判定**：出现源码未处理的取值 → 潜在隐藏分支或未文档化状态，🟢 实证，回填 §4.2 状态字典。

### 3.3 配置表验证 —— 补上图谱零命中的常量（最高价值）

**何时用**：交收流水号（4666/4692…）、业务代码（`15xxx`/`25xxx`）、费率配置项在源码/图谱零命中——它们本就是**配置表数据**。

```sql
-- 业务代码定义（图谱查不到，配置表里查）
SELECT * FROM comm_busidefine
WHERE ... LIKE '%质押%' OR ... IN ('15%', '25%');
```

**判定**：查到 → 从 🔴 升级 🟢，写明"来源：配置表 `<连接>/<库>/<表>`，当前值，以现网配置为准"；查不到 → 仍 🔴，但原因是"当前 SIT 库无此配置"，不是"代码里不存在"。

### 3.4 公式抽样验证 —— 源码公式的最终校验

**何时用**：已追到数值口径（如 `stkPledgeExpamtDd` 的 `floor(x*100)/100`），用真实数据验证取整/舍入是否如源码所示。

```sql
-- 抽样：取落库结果与输入字段，按源码公式在 SQL 侧重算比对
SELECT key_col,
       db_real_endamt,
       FLOOR(db_real_endamt * 100) / 100.0 AS recomputed,
       stored_endamt,
       (FLOOR(db_real_endamt * 100) / 100.0) - stored_endamt AS diff
FROM node_zy_debts
WHERE ... LIMIT 20;
```

**判定**：`diff` 全 0 → 源码口径与落库一致，🟢 闭环；有差异 → 存在别的口径/版本差异，写进 §10 并标注抽样条件（环境、时间、样本量）。

### 3.5 缺口验证 —— 库与代码的双向差集

**何时用**：审计"代码写了但没数据"（功能未启用）或"库里有但代码没处理"（隐藏路径）。

```sql
-- A. 代码枚举的状态在库里是否有数据
SELECT status, COUNT(*) FROM <table> GROUP BY status;
-- B. 库里存在、代码枚举中没有的值（手工比对上一步与源码 switch）
```

**判定**：双向差集写入 §10；这类发现往往是新需求或隐藏业务的入口。

---

## 4. 四源对照工作流（在三源步骤后追加）

`three-source-validation.md` §3 的步骤 1–3（代码/需求/监管）不变，**新增步骤 4**：

### 步骤 4：数据库实测（DB）

1. **定位**：从代码事实里提取表名、字段名、状态常量、配置键（这些是 SQL 的原料）。
2. **连接**：`list_connections` → 按 §2 映射选连接 → `get_schema_context` / `describe_table`。
3. **查询**：按 §3 选手法，写**只读 SQL**，加范围条件与 `LIMIT`。
4. **回填**：实测结果写入四源对照表新列，并标注**连接/库/表 + 环境 + 查询时间**。

### 四源对照表（替代三源表）

| 业务规则点 | 代码事实（源+行号） | 需求要求 | 监管要求 | 数据库实测（连接/库/表/条件） | 一致性 | 证据态 |
|-----------|-------------------|---------|---------|------------------------------|--------|--------|
| 质押业务代码 | 源码零命中 | 需求未明示 | — | `jzqs-sit64-comm/comm/comm_busidefine` 查得 15xxx/25xxx | ✅ 配置实证 | 🟢 |
| 合约状态全集 | `switch` 覆盖 0/1/6/7 | 需求写 4 态 | — | `node_zy_debts` DISTINCT 见 `f/i` 额外值 | ⚠️ 源码未覆盖 | 🟢/🔴 |
| 购回金额取整 | `stkPledgeExpamtDd:…` floor/100 | — | — | 抽样 20 条 diff=0 | ✅ | 🟢 |

**一致性判定**：✅ 四源一致 ｜ ⚠️ 存在冲突/缺失 ｜ ➖ 某源不适用（注明原因，DB 不适用常因"无对应库/无权限"）。

### 冲突处理（沿用基线澄清协议）

- **代码 ≠ DB**：不擅自调和。可能是版本漂移、环境差异或隐藏分支——写入 §10，必要时追问业务/研发。
- **DB 无权限/无数据**：DB 列写 ➖ 或 🔴，注明原因（如"1045 未认证"），**不得凭空补查询结果**。
- **四源一致**：正常落盘，证据态取 🟢。

---

## 5. 与证据三态、文档章节的映射

沿用 `_shared/SHARED.md` 基线，不自造：

| 分级 | 数据库侧含义 |
|------|------------|
| 🟢 **已实证** | `describe_table` 列定义 / `execute_query` 返回的具体数据行 / 配置表当前值（**须带连接·库·表·环境·时间**） |
| 🟡 **可追溯** | 仅从库名/表名推断业务归属（如 sit64→SIT）、未实际查询 |
| 🔴 **待确认** | 查询失败（认证/权限/无此表）、抽样未覆盖、生产口径未验证 |

**章节落位**（不新增编号，保持模板稳定）：
- `frontmatter`：新增 `数据库实证` 字段（连接/库/表/环境）。
- `§4.2 状态字典` / `§7 计息与数值口径`：就地补 DB 抽样结果。
- `§10 疑点`：DB 解开的 🔴 标记 ✅ 已解；新发现的冲突转入此处。
- `§11.1 变量字典`：变量的"数据来源"列可填真实表字段（🟢）。
- `附录 A`：三源表升级为四源表（多一列"数据库实测"）。

---

## 6. 避坑清单（本机实测 + 通用）

1. **认证失败是常态，不猜密码**：`ERROR 1045 ... (using password: NO)` 表示 DBX 未持有该连接凭据。连接名从 `list_connections` 取（本次两个 jzqs 连接名正确但同样报 1045）；请用户在 **DBX 桌面端配置凭据**或改用有权限的连接。**切勿在对话/文档里猜写密码**。
2. **严格只读**：逆向只用 `SELECT` / `SHOW` / `DESCRIBE`。禁用 `INSERT/UPDATE/DELETE/DROP/ALTER`；`dbx_send_message`、`dbx_add_connection` 属写操作，逆向场景不用。
3. **100 行上限**：`execute_query` 最多返回 100 行。用 `LIMIT` + 聚合（`COUNT`/`GROUP BY`），不要 `SELECT *` 大表。
4. **长文本截断**：单个字符串单元格默认 200 字符，用 `cell_char_limit`（≤4000）按需展开；超长用 `cell_char_offset` 翻页，**先定位到目标行和列**。
5. **跨库状态用 session**：需要 `USE`/`SET`/临时表跨调用保持时，先 `open_session` 并在 `execute_query` 传 `session_id`，用完 `close_session`。
6. **SIT ≠ 生产**：`sit64` 是测试环境。取值分布、配置值只能是"当前 SIT 实测"，**不得直接外推为生产规则**；关键结论标注需在现网复核。
7. **零命中的两种含义**：图谱零命中（源码无字面量）→ 查配置表；DB 查不到 → 是当前库无此配置，不等于"代码里不存在"。两种零命中分开表述。
8. **配置值不是业务定律**：配置表数据写进文档要标"当前值，以现网配置为准"，避免下次配置变更后文档变陈旧。
9. **表前缀对应库**：`node_` 在 node 库、`jzjy_`/`zy_` 在交易库，映射见 §2；不确定时用 `list_tables` 或 `information_schema` 找，不要硬编码库名。
10. **大表先加范围**：状态/枚举统计必须带时间或业务类型条件，避免全表 `GROUP BY` 拖垮测试库。
11. **库里有 ≠ 代码处理**：DISTINCT 出的未文档化状态要回头在源码里找对应分支，形成"DB 发现 → 源码定位"闭环，而不是停在数据表层。

---

## 7. 实战示例：股票质押文档补数据库实证（连接/表真实，SQL 可执行，结果以现场为准）

**目标**：给 `20261120-集中交易系统股票质押业务梳理.md` 的三处 🔴/🟡 补数据库实证。

**步骤 1 — 连接发现**
```
dbx_list_connections() → 得到 jzqs-sit64-comm(配置) / jzqs-sit64-jj(node 业务库)
```

**步骤 2 — 配置表补业务代码（图谱零命中项）**
```sql
-- 连接 jzqs-sit64-comm / 库 comm
SELECT * FROM comm_busidefine WHERE ... ;   -- 定位股票质押 15xxx/25xxx 业务代码
```
→ 查得则回填 §3 业务代码表，证据态 🔴→🟢，注明"配置表当前值"。

**步骤 3 — 合约表结构核对**
```sql
-- 连接 jzqs-sit64-jj / 库 node
DESCRIBE node_zy_debts;
```
→ 确认源码/数据字典提到的字段真实存在、精度一致；不一致写入 §10。

**步骤 4 — 状态枚举补全**
```sql
SELECT <state_col>, COUNT(*) cnt FROM node_zy_debts GROUP BY <state_col> ORDER BY cnt DESC;
```
→ 若出现源码未处理的值（如 §4.2 已由源码发现的 `f`/`i`），DB 侧计数证明其真实使用，🟢 回填。

**步骤 5 — 数值口径抽样**
```sql
-- 验证 stkPledgeExpamtDd 的 floor(x*100)/100 取整口径
SELECT ... , FLOOR(db_real_endamt*100)/100.0 AS recomputed, stored_endamt
FROM node_zy_debts WHERE ... LIMIT 20;
```
→ diff 全 0 则 §7 数值口径从"源码实证"升级为"源码+DB 双实证"。

**步骤 6 — 回填文档**：更新 frontmatter `数据库实证` 字段、四源对照表、§10 疑点重标；**注明本次 SIT 环境、查询时间、认证状态**（若 1045 未通，则如实写"DB 实证未完成，待凭据配置"，不得编造结果）。

---

## 相关参考

- [主 SKILL](../SKILL.md) - 8 步核心工作流与 11 章节模板
- [四源对照](three-source-validation.md) - 需求×监管×代码+数据库（文件名沿用 three-source-…，内容已升级四源）
- [知识图谱集成](codebase-memory-integration.md) - 代码侧实证工具与避坑（§7 避坑 14 为本章动机）
- [领域适配（GTHT 交易）](gtht-trading-domain.md) - C++ 入口、术语、数值口径、变量字典
- [输出模板](../output_template.md) - 11 章节标准模板（附录 A 四源对照表）
- **共性基线**：`~/.workbuddy/skills/_shared/SHARED.md`（证据三态 / 权威源 / 澄清协议，引用勿改）
