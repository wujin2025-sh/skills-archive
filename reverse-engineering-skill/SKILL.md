---
name: reverse-engineering-business-logic
version: 2.0.0
description: "从 GTHT 证券 C++ 源码（jzjy/dys/jzqs/cszx/grc）逆向提取现行业务逻辑，产出带行号证据三态与全景 SVG 的实证文档。触发词：代码逆向、逆向业务逻辑、查源码逻辑、/reverse-engineering-business-logic。"
disable: false
---

# 从代码逆向工程业务逻辑 (Reverse Engineer Business Logic from Code)

## 一、定位与工作区口径

产出**内部一手代码实证**（精确源码路径、函数名、行号、C++ 对齐注释公式、DB 实测行），落盘 `100_Projects/代码逆向/`，与 `200_Knowledge/` 对外业务手册（`ba-knowledge-detail`）正交互补。结论推翻常青结论时须提议反写原笔记。

| 项 | 权威口径 |
|---|---|
| 输出路径与命名 | `/Volumes/Macintosh HD_Data/obsidian/100_Projects/代码逆向/YYYYMMDD-[业务简称].md`（扁平化，不建子目录） |
| 业务全景图（必配） | 正文 11 章前必配「业务全景」+ 四层主干浅色 SVG（[references/svg-design-rules.md](./references/svg-design-rules.md)），存 `png/<业务>-业务全景.svg`，以 `![[png/<业务>-业务全景.svg]]` 嵌入 |
| 模板 / 门禁 | [output_template.md](./output_template.md)｜[scripts/validate_reverse_doc.py](./scripts/validate_reverse_doc.py)（落盘必跑） |
| 索引与日志 | 同步 `100_Projects/代码逆向/代码逆向_Index.md` + 追加 `999_Meta/log.md` |

---

## 二、四源实证与证据三态

- **🟢 已实证**：源码精确路径+行号 / DBX 或 `dbq` 实测表结构与数据行（标连接·库·表·环境·时间，SIT 不外推生产）/ 需求原文 / 接口契约。
- **🟡 可追溯**：图谱 `search`/`trace` 命中（**非已实证**）/ 目标态规划 / OpenViking 下游口径（须与 🟢 分开标注）。
- **🔴 待确认**：未命中 / 命名推断 / DB 鉴权失败，**严禁编造**，诚实记入 §10 疑点。

### 四源工具链（Graph-First 毫秒级优先）
1. **代码图谱（第一入口，[codebase-memory-integration.md](./references/codebase-memory-integration.md)）**：优先调用 `python3 ~/.workbuddy/skills/_shared/graph_fast.py`（`status` / `search "<符号>" --project <域|all>` / `trace "<qn>" --project <域> --direction outbound --depth 2` / `coverage` / `snippet "<file:start-end>"`）；仅复杂 Cypher 或架构聚类调常驻 `codebase-memory-mcp` MCP（`trace_path` 必传完整 `qualified_name`，禁 shell 循环跑 CLI）。
2. **源码精读兜底（[gtht-trading-domain.md](./references/gtht-trading-domain.md)）**：仅图谱 0 命中（数字功能号/中文文案/常量）时用 `graph_fast.py gbk-grep "<词>" --project <域>`（自动处理 `jzjy`/`cszx` GBK 编码，免手写 `iconv`）；配置常量 0 命中属常态，转查 DB 配置表。
3. **数据库第四源（[database-cross-validation.md](./references/database-cross-validation.md)）**：先 `dbx_list_connections` 只读查询；遇 `TLS`/`18456`/`1045` 立即切 `dbq` CLI：
   - `dbq jzjy_sit`（集中交易 `run`）｜`dbq cszx_sit`（参数中心 `paramcfg`/`dictindex`/`dictvalue`）｜`dbq dys95`（低延时 MySQL，字典 `tradingconfigdb.t_dict`）｜`dbq jzqs_sit` / `jzqs_comm_sit`（集中清算 OceanBase，**禁 `--search-field` 全库扫防超时**，改 `--table` 或 `--search-table`）。
   - 双通道均失败标 🔴，严禁猜密码或编造。
4. **需求/监管上下文（[three-source-validation.md](./references/three-source-validation.md)）**：OpenViking 补齐需求与监管口径；冲突不擅自调和，写入 §10；用户业务口径纠偏优先于字典字面。

---

## 三、核心工作流

### 1. 定模式（先跑 `graph_fast.py status` 核对五系统索引鲜度）
| 模式 | 适用场景 | 重点关注 |
|---|---|---|
| **1. 接口映射** | 功能号/API/LBM 入口（`On*`/`Deal*`/`Manage*`） | 校验链、路由、额度/资金冻结、应答与回报 |
| **2. 模型映射** | 合约/账户/额度核心实体与表 | 状态转移、不变式、日终覆盖与回补 |
| **3. 工作流映射** | 跨模块/跨系统多步骤链路 | 上下场文件、异步同步、重试/降级/幂等 |
| **4. 计费与额度** | 金额、利息、保证金、额度五值公式 | 精度、舍入、取整时机、单位、溢出、回补对称性 |
| **5. 材料锚点驱动** | 已有迁移/改造梳理稿，逐项核对目标态 🟡 vs 现状 🟢 | 复用点、缺失能力、**材料行号偏移审计（§11.4）**、存量缺陷 |

> Diff / 变更影响 / Gap 分析等高阶模式见 [references/advanced-modes.md](./references/advanced-modes.md)。

### 2. 取证与翻译铁律
- **链路**：`graph_fast.py search` → `trace` + `coverage`（`parse_partial`/`skipped` 必回读源码）→ `snippet` 精读源码 🟢 → `DBX/dbq` 核验配置/枚举 → 按 `output_template.md` 落盘。
- **翻译红线**：严禁把 `Controller → Service → DAO` 当业务流程，须译为业务动作链；重点排雷静默吞错、注释旧逻辑、多 `return` 分叉、回报漏回补、展示与清算口径不一致。

### 3. 写作格式与门禁（按 `output_template.md`）
- **骨架**：YAML front matter（`created`/`updated`/`code_anchor`/`verified`/`staleness`/`tags`）→ 🗺️ 业务全景 SVG → 11 标准章节（含 §11.1 变量字典）→ 可选 §12 四源对照表。
- **公式与 Obsidian 防坑**：**禁用 MathJax（`$$`/`\[`）**，统一用 ` ```cpp ` 代码块 + 右侧 `//` 垂直对齐中文注释；YAML 值含 `: ` 必加双引号；内部跳转用 `[[#完整标题|别名]]`（禁用 `[](#slug)`）；表格管道符写 `\|`。
- **落盘必跑门禁（exit 非 0 禁交付）**：
  ```bash
  python3 /Users/wujin/.workbuddy/skills/reverse-engineering-skill/scripts/validate_reverse_doc.py "<目标md路径>"
  ```
- **收尾**：同步 `代码逆向_Index.md`（🟢 fresh / 🔴 stale）+ 追加 `999_Meta/log.md`；结论推翻常青笔记时轻量提议回写。

---

## 四、已有文档增量维护（最小侵入）

严禁重写全文或润色无关章节：就地补小节与 §11 行号（🟢/🟡 分标）；用户口径纠偏须彻底清理衍生论述至残留=0；收尾三件套：更新 `updated` → 跑 `validate_reverse_doc.py` → 追加 `999_Meta/log.md`（实证刷新同步索引）。
