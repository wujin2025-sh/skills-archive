# 领域适配：国泰海通（GTHT）证券交易 C++ 代码库

*Last updated: 2026-11-20*
*用途：把通用逆向模板替换为用户实际工作场景（交易结算 / 两融 / 股票质押 / 债券回购）的领域语境*

---

## 0. 何时读本文档

当逆向对象是本机已索引的 GTHT 交易类 C++ 代码库时，本文档**优先于** `expertise.yaml` 的通用模板和 SKILL.md 里的 Django/FastAPI 示例。它提供四样东西：

1. C++ 交易系统入口模式库（替代 `class.*ViewSet`）
2. 领域术语表（代码符号 ↔ 业务术语）
3. 数值口径审查清单（证券计算的一等章节）
4. 变量字典规范（公式里每个变量必须有业务名 + 数据来源）

> ⚠️ **口径声明**：下方术语与变量示例来自既有分析文档（如 `20260808-margin-available-balance.md`）和已知需求。**具体字段含义、阈值、折算比例必须以源码为准逐项校准**，不得把示例当权威。凡是标 `待校准` 的，取值前必读源码。

---

## 1. C++ 交易系统入口模式库

通用 SKILL.md 的入口发现示例（`class.*ViewSet`、`@shared_task`）只适用于 Python Web 框架，对 C++ 交易系统无效。用下面的模式替代。

**图谱优先（`search_graph` 的 `name_pattern` / `query`）：**

| 入口类型 | C++ 典型命名 / 模式（name_pattern 用正则） | 业务含义 |
|---------|--------------------------------------------|---------|
| 交易报文处理 | `.*On[A-Z].*`、`.*Deal.*`、`.*Handle.*`、`.*Proc.*` | 收到报盘/回报/指令的处理器 |
| 业务服务函数 | `.*Manage.*`、`.*Calc.*`、`.*Check.*`、`.*Verify.*` | 额度管理、金额计算、校验规则 |
| 定时任务/批处理 | `.*Daily.*`、`.*Settle.*`、`.*Batch.*`、`.*Run.*` | 日终结算、批量计提、清仓 |
| 数据库读写 | `.*DAO.*`、`.*DB.*`、`.*Query.*`、`.*Update.*` | 台账/流水/参数的持久化 |
| 服务导出接口 | `.*Svc.*`、`.*Api.*`、`.*Service.*` | 跨系统/跨模块调用边界 |

**源码兜底 Grep（图谱不可用或未索引文件时）：**
```bash
# 交易处理入口
grep -rnE "(OnRecv|Deal|Handle|Proc|Manage)[A-Z]" --include="*.cpp" --include="*.h" <path>
# 金额/额度计算与校验
grep -rnE "(Calc|Compute|Check|Verify|Available|Margin|Limit|Quota)" --include="*.cpp" <path>
# 宏定义（C++ 常量常藏在宏里，是隐藏的业务阈值）
grep -rnE "^#define .*(RATE|LIMIT|RATIO|DISCOUNT|THRESHOLD|MAX|MIN)" --include="*.h" <path>
```

**已知巨型文件提醒**：`lbmdll/GeneralBus.cpp` 属超大单文件，Tree-sitter 可能标 `parse_partial`。此类文件必须 `check_index_coverage` 后用 Grep/Read 兜底，且行号引用要以源码实测为准（图谱行号可能漂移）。

---

## 2. 领域术语表（代码符号 ↔ 业务语言）

逆向输出用**业务术语**，代码引用保留**符号名**。下表是起点，遇到新术语按 `expertise.yaml` 的 `domain_language` 格式补充。

### 2.1 融资融券 / 两融

| 业务术语 | 常见代码符号线索 | 说明 |
|---------|-----------------|------|
| 保证金可用余额 | `dbMarginavl`、`MarginAvl`、`AvailableMargin` | 客户可继续开仓的保证金额度，核心算法见既有分析 |
| 资金资产 / 现金 | `dbFundasset`、`FundAsset` | 可用于折算的资金项（待校准口径） |
| 担保品市值折算 | `dbStkMktVal1`、`StkMktVal`、折算率 `DiscountRatio` | 证券充抵保证金的折算价值 |
| 已用保证金 / 冻结 | `dbFundamt`、`dbFundmarginfrz`、`MarginFrz` | 占用与冻结的保证金 |
| 交易费用 / 管理费用 | `dbFee`、`dbFee2`、`Fee` | 计算可用额度时的扣减项（待校准） |
| 维持担保比例 | `MaintainRatio`、`CollateralRatio` | 担保品/负债的风险监控指标（待校准符号） |
| 融资额度 / 融券额度 | `FinancingLimit`、`ShortLimit`、`Quota` | 授信与占用控制 |

### 2.2 债券回购 / 正回购

| 业务术语 | 常见代码符号线索 | 说明 |
|---------|-----------------|------|
| 正回购融资额度 | `RepoLimit`、`HGQuota`、`FinancingLimit` | 回购融资的额度控制 |
| 额度豁免规则 | `Exempt`、`Except`、`IgnoreLimit`、`WhiteList` | 特定情形不占用/不校验额度（如 R2603130062 场景） |
| 标准券 / 折算率 | `StdBond`、`DiscountRatio`、`ConvertRate` | 回购质押折算（待校准） |
| 到期还款 / 续作 | `Repay`、`Redeem`、`Rollover` | 到期资金处理 |

### 2.3 场内交易 / 利息

| 业务术语 | 常见代码符号线索 | 说明 |
|---------|-----------------|------|
| 部分还款 | `PartialRepay`、`RepayPart` | 场内部分还款（如 JZJYPT-T202606592 场景） |
| 利息校验 | `InterestCheck`、`CalcInterest`、`IntCheck` | 还款利息的正确性校验逻辑 |
| 应收/应付利息 | `IntReceivable`、`IntPayable`、`Accrued` | 计提与结息（待校准） |

### 2.4 通用翻译映射（C++ → 业务）

| 技术表述 | 业务语言 |
|---------|---------|
| `if (status == ST_FROZEN) return ERR` | 账户处于冻结状态时不拒绝交易？→ 需确认业务意图（原样记录再判断）|
| 更新 `status` 字段 | 将委托/持仓/台账标记为某状态 |
| 抛 `CErrCode` / 返回负错误码 | 以特定业务原因拒绝并回传错误码 |
| 两处 `dbFee`、`dbFee2` 分别扣减 | 交易费用与管理费用两项分别扣减 |
| `goto` 到统一出口 | 无论哪条分支，最终统一执行某收尾动作 |

---

## 3. 数值口径审查清单（证券计算的一等章节）

对资金/额度/利息类逆向，**数值口径与决策规则同等重要**。在输出文档 §7（Billing / Credit Impact）或 §5（Decision Rules）中必须明确以下内容；无法从代码确认的写入 §10 疑点。

- [ ] **精度与类型**：用 `double` 还是定点/整数（分）？浮点比较是否用了 `==`（风险信号）？
- [ ] **舍入方式**：四舍五入 / 向下取整 / 向上取整 / 截尾？在哪个函数、哪一行发生？
- [ ] **取整时机**：逐笔取整还是汇总后取整？先乘后除还是先除后乘（顺序影响结果）？
- [ ] **单位**：元 / 分 / 手 / 股 / 张？不同单位混算前的换算系数？
- [ ] **溢出与边界**：金额累加是否可能溢出 `int`？极值/负数/零值如何处理？
- [ ] **四舍五入方向对谁有利**：向下取整在扣费场景与客户权益的关系（需业务确认，不臆断）。
- [ ] **公式展示**：用带右侧对齐注释的 C++ 代码块（禁用 MathJax），变量逐项对应 §4 变量字典。

**示例（来自既有分析，需按当前源码复核）：**
```cpp
// 源码位置：lbmdll/GeneralBus/GeneralBus.cpp:25522
stFundAssetdebts.dbMarginavl =
    dbFundasset + dbStkMktVal1               // 资金可用 + 自有担保品市值折算
    - (dbFundamt + dbFundmarginfrz)          // 资金已用保证金 + 资金保证金冻结
    - dbFee - dbFee2                         // 交易费用 + 管理费用
```

---

## 4. 变量字典规范

凡是进入核心公式/决策的变量，都要在输出文档 §11 或 §4 附近列出，避免"看不懂公式在算什么"：

| 变量名（源码） | 业务含义 | 数据来源 | 口径/单位 | 证据状态 |
|---------------|---------|---------|-----------|---------|
| `dbMarginavl` | 保证金可用余额 | 计算结果 | 金额（待校准单位）| 🟢 已实证（源码直读，GeneralBus.cpp:25522）|
| `dbFundasset` | 资金资产 | 待核查 | 金额 | 🟡 可追溯 / 🔴 待确认 |
| `dbStkMktVal1` | 担保品市值折算 | 待核查 | 金额 | 🔴 待确认 |
| `dbFundamt` / `dbFundmarginfrz` | 已用 / 冻结保证金 | 待核查 | 金额 | 🔴 待确认 |
| `dbFee` / `dbFee2` | 交易费用 / 管理费用 | 待核查 | 金额 | 🔴 待确认 |

**证据三态（沿用 `_shared/SHARED.md` 基线，勿自造口径）**：
- 🟢 **已实证**：源码文件+行号直读、dbq 表结构/SQL、需求 MD 原文、接口库、订阅矩阵库。
- 🟡 **可追溯**：CBM `search_graph`/`trace_path` 调用链命中、openviking `find` 命中（图谱命中即此级，不是已实证）。
- 🔴 **待确认**：未命中 / 仅凭命名推断，**严禁臆断补全**，写入文档 §10 疑点。

详见 [三源对照与证据三态](three-source-validation.md)。

---

## 5. 需求号与监管语境

- **需求号格式**：`R+年月日+序号`（如 R2603130062）、`PG+年月+序号`；任务号如 `JZJYPT-T202606592`。逆向输出应在 frontmatter 绑定来源需求号（见 [三源对照](three-source-validation.md) §2）。
- **系统归属**：本机索引库与业务系统大致对应（见 [图谱集成](codebase-memory-integration.md) §1.1 项目映射表）——jzqs/jzjy(spbsrc)、jygl/cszx、grc、dys 等；逆向时先确认代码属于哪个业务系统再选术语。
- **监管依据**：债券/科创板/交易结算类规则可能受交易所规则与监管文档约束。文档 §5 决策规则若涉及监管口径，标注对应监管出处（如 TG13、交易所规则编号，**具体条款需核实，不得臆造**），无法确认的写 §10 疑点。

---

## 相关参考

- [主 SKILL](../SKILL.md) - 8 步核心工作流与 11 章节模板
- [三源对照与证据三态](three-source-validation.md) - 需求号绑定、证据三态、监管校验
- [知识图谱集成](codebase-memory-integration.md) - 图谱工具与项目映射表
- [领域知识通用模板](../expertise.yaml) - 通用业务语言映射
