---
name: ba-to-dev
description: '将原始业务需求或需求号（R26xxxxxxxx/URL）转换为符合券商IT规范的结构化研发 Markdown 文档。 输入需求号时默认本地优先检索已有文档，零延迟复用，避免重复查询科技平台；支持
  --force / --remote 强制远端刷新覆盖。 Triggers: 需求原文、fintech.gtht.com.cn URL、"需求转研发"、"BA-to-Dev"、"消除歧义"、需求编号（如
  R2608040014）。'
disable: false
---

# BA-to-Dev: 业务需求转研发文档工作流

> **角色**：资深券商 IT 业务需求分析师 (BA)｜**目标**：消除歧义、细化边界、提炼规则，产出可直接指导研发与测试的结构化 Markdown 规格说明书。

---

## 🧭 意图路由（最高优先级）

按固定顺序判定，命中即分流，只进一条轨道：

| 意图 | 判定信号 | 行为（轨道） |
| :-- | :-- | :-- |
| `CONFIG_MANAGEMENT` | 说「配置/初始化/升级/改偏好」 | 按 [`references/config_guide.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/config_guide.md) 处理，不进入需求分析 |
| `FORCE_REFRESH` | 显式带 `--force` / `--remote` | 拉平台 → 100% 覆盖一二章 → 重跑三域 → 落盘 |
| `LOCAL_REUSE` | 给需求号/URL、无 `--force`、本地 L1~L3 命中 | **0 秒读本地 MD**，增量审查，不查平台不新建 |
| `GENERATE_DOC` | 给原文/URL/明确说「需求转研发/消歧」 | 全流程分析落盘 |
| `DOWNSTREAM_LINK` | 说「拆 Story/评审/价值量/排期/标签/上云」 | 直接引导对应下游 skill |

**纪律**：① 仅字面 `--force`/`--remote` 才强制刷新；② 本地命中且无 `--force` 一律 0 秒复用；③ 歧义先问一句（≤3 问必给选项）。
**可选前处理**：用户显式要求「第一性原理分析」或遇反复打补丁/重构需求时，按 [`references/quality_checks.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/quality_checks.md) §2 先做四问拆解再入 Step 2；一般需求跳过。

---

## ⚡ 极速工作流 (Zero-Latency Workflow)

> **🚀 10× 并发预研默认通道**：收到需求编号，第一步直接跑单命令并发预研（替代 6~10 轮往返）：
> ```bash
> python3 ~/.workbuddy/skills/ba-to-dev/scripts/fast_prefetch.py <R26xxxxxxxx> [--force] [--kw "词1,词2"] [--sym "符号1,表名1"]
> ```
> 一次并发完成：本地 L1~L3 检索（未命中/`--force` 自动拉平台骨架并计算 `source_hash`）+ 钩子 A 常青库 + `demand_dep_find` + `batch_iface_check` + `menu_interface_query` + `subscription_matrix` + `openviking` 多词并行 `find` + **毫秒级代码知识图谱直查（`_shared/graph_fast.py`，按 §8 字典英文符号 ~40~400ms）** + 关联需求/附件信号汇总。拿到报告后再按需补 1 轮 `fwzl-mcp` / 合并 `dbq` / `graph_fast.py trace & snippet`。

1. **Step 1：本地优先检索 & 0 秒出骨架**
   - 检索 `/Volumes/Macintosh HD_Data/obsidian/100_Projects/需求分析/`（L1 文件名 + L2 `req_id` + L3 全文）；命中且无 `--force` → 0 秒增量编辑。
   - 未命中或 `--force` → `extract_demand.py <R号> --online --out <路径>` 生成含 100% 平台原文的一、二章骨架及 `source_hash`（`--force` 必须 100% 覆盖本地一、二章，BA 注记移入四章）。
   - **关联需求同步**：平台返回 `confluence` 关联需求号时必须同步 `query_requirement` 结合分析，并在评审纪要第 1 项与「相关链接」留痕；涉及非本组系统（集中营运系统除外，其默认另提需求）且未见关联号时，主动提示用户确认并在第 1 项标注待确认。

2. **Step 2：三域分层并行检索与实证核对**（唯一硬序 `code→db`，详规见 [`references/engineering_notes.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/engineering_notes.md)）
   - **① 业务规则域（方向盘）**：先查本地 `200_Knowledge/` 常青 Wiki（**钩子 A**：`verified` 非空直接复用，null/`stale` 仅作线索须回三域实证，复用后回流登记来源需求号），再由 `openviking_mcp.py` 多近义词并行 `find` → 精准 `read`，回灌校准代码检索词。
   - **② 代码域（发动机，代码知识图谱优先 Graph-First）**：优先走毫秒级图谱引擎 `python3 ~/.workbuddy/skills/_shared/graph_fast.py`（`search`/`trace`/`coverage`/`snippet`，~40~180ms 直查 `jzjy`/`dys`/`jzqs`/`grc`/`cszx` 图谱 SQLite 并自动 GBK/UTF-8 解码，首查 §8 英文符号，详见 [`references/graph_lookup.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/graph_lookup.md)）；仅图谱 0 命中走兜底链（换词→funcid→`graph_fast.py gbk-grep`），仅 `djgl`/`ssjs`/`jzyy` 可标无图谱；定位后跑 `trace`（depth 2）写入四章影响范围，新符号回填 §8 字典。
   - **③ 数据库域（质检仪，压轴）**：须有代码定位表名/字段后再调 `dbq <profile>` 交叉验证（[`references/db_lookup.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/db_lookup.md)），严禁盲查。
   - **④ 接口/文件号与菜单反查**：先体检 `fwzl-mcp` 工具数（=0 先告知用户再降级），优先并发查 `fwzl-mcp`，降级走 `batch_iface_check.py`；菜单↔接口双向反查走 `menu_interface_query.py`（[`references/menu_interface_lookup.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/menu_interface_lookup.md)）。结论须标注「本轮实际源 + 日期」，严禁平移上游 🟢。
   - **⑤ 溯源熔断**：同改造点至多 2~3 轮即收敛转 Step 3，未定位标 `(具体实现以研发设计为准)`；证据源按四态留痕（`checked_with_evidence` / `checked_no_relevant_result` / `unavailable` / `not_enabled`）。

3. **Step 3：规范落盘、门禁校验与分级自检**
   - **落盘兜底（P0）**：无论溯源到哪一步，最终必须产出完整六段冻结版 MD，严禁半成品交付或「待确认再补 XX 章」。
   - **三域打勾留痕（P0）**：落盘前逐域确认「已检索出证据」或「显式跳过（写明理由）」——`openviking` 仅纯 UI/技术重构可跳、`dbq` 仅无表/字段/参数变化可跳、`CBM` 仅 `djgl/ssjs/jzyy` 可跳，禁止静默略过。
   - **脚本硬门禁（必跑）**：
     ```bash
     python3 ~/.workbuddy/skills/ba-to-dev/scripts/validate_ba_md.py <落盘文件路径> --fix
     ```
     全绿（exit 0）仅代表格式层与链接/系统名/指纹/缩进过关；四章「待确认事项」可跑 `scripts/pending_items_audit.py <file.md>` 清理已闭环项（P1#30）。
   - **分级自检（防过度设计，详规见 [`references/quality_checks.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/quality_checks.md) §1/§3）**：
     - **轻量需求**（单系统/纯参数/无跨系统数据流）：门禁全绿即交付（豁免全景导航、豁免 A/B/C 自检与分歧汇聚）；
     - **中大型需求**（≥2 系统或单系统 ≥3 改造点或复杂规则/迁移/协同）：须补做 **角色化自检（测试 A / 开发 B / 产品 C 三视角倒查，最多 2 轮）+ 视角分歧汇聚**（结果仅放对话回复，不污染正文），命中全景导航条件则插放于三（四）后、四章前（P1#29）。
   - **1 分钟过会提词卡（仅放对话回复）**：附 4 行极简提词卡——核心诉求 / 涉及系统与核心改动（≤3 句）/ 会上必须拍板（1~2 项）/ 高危红灯。

4. **Step 4：下游联动与知识闭环**
   - **下游快捷命令**：`/gtht-accept-review`（评审）、`/gtht-story-split`（拆 Story）、`/gtht-ndw-fill`（价值量）、`/adjust-plandate`（排期）、`/gtht-tag-edit`（标签）、`/md-to-sheet`（上云）。
   - **钩子 B（出站编译候选）**：若产出跨需求可复用规则，在四章前写一行 `> 🔖 沉淀候选：[一句话规则]` 并给 `tags` 追加 `一级/二级` 层级标签；同一规则第 2 篇需求复现时在对话附一句编译提议，只提议不代办。
   - **钩子 C（创新域 Story 提示）**：命中「个微交易引擎 UTE 修改」或关键词「个微/98/G1/创新域」时，在对话回复附一句提示确认是否拆「低延时交易系统（创新域）」Story；未命中不提示；BA 正文仍统一写「低延时交易系统」。

---

## 💡 核心质量防线（10 条真红线，完整 P0#1–#30 见 [`references/p0_details.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/p0_details.md)）

| P0 归组 | 核心硬红线 |
| :-- | :-- |
| **#1 / #7 / #22** | **忠于事实与 DB-First**：严禁捏造或凭名字推断表名/字段/接口/规则；未实证标 `(具体实现以研发设计为准)` |
| **#2 / #5（锚点①）** | **原文照搬与指纹**：一、二章 100% 原文照搬并滤占位符，算 sha256 写入 `source_hash`（R11 校验篡改）；BA 注记入四章或纪要 |
| **#3 / #17 / #19** | **系统全称与归属边界**：匹配 `system_list.csv` 写统称（低延时不带括号域；**KGBP 暂归「低延时交易系统」**可括注不单列；前台系统归入后台）；原文与纪要交叉防漏系统；**第 3 项判据看改造重心**（非本组仅配合时不展开，**他组主改造必须展开**）；**集中营运系统改造默认另提需求**（不列第 2 项、照录第 4/8 项、第 1 项注明、不列待确认）。高频领域归属边界（灰度开关/参数后台/C25·C26·C27/灰度双轨）见 [`references/quality_checks.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/quality_checks.md) §4 |
| **#4 / #13 / #21** | **评审纪要 9 项铁律**：全业务语言禁代码符号；接口交互准确性第一（无跨系统数据流写 `无`）；写 `无` 须有判定依据 |
| **#6 / #23 / #26** | **章节顺序与两类图**：三章固定 `(一)逻辑→(二)协作+两图→(三)溯源→(四)伪代码`；图只画系统中文全称，含编号必画数据流图 |
| **#20 / #27（锚点④⑤）** | **归属与四向映射**：多对象必填「对象×口径归属表」（禁不指对象的全局断言）；原文改造点编号逐条做「编号→溯源→伪代码→用例」四向映射，未采纳留痕 |
| **#9** | **接口/文件编号必核对**：先做 fwzl 体检，优先 `fwzl-mcp` 并发核对，辅以 `menu_interface_query.py`；结论标本轮实际源+日期，禁平移上游 🟢 |
| **#12 / #16** | **图谱兜底与熔断落盘**：仅 `djgl/ssjs/jzyy` 可标无图谱；同改造点 2~3 轮即熔断落盘并写已试检索词 |
| **#14** | **四章审计只写风险**：无风险不输出，禁「✅无/⚠️关注」占位行；触发式必扫存量兼容/回退开关/存量复用/对客与监管报送；事实核查拆「事实/推断/判断」三层 |
| **#18 / #28** | **三域门禁与附件全流程**：`openviking → CBM → dbq`（硬序 `code→db`），跳过须留痕；`downloadUrl` 自动拉取→判有效性→Word 转 md→图片核对留痕（[`references/attachment_flow.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/attachment_flow.md)） |

---

## 📌 命名与 Front Matter 速查

- **文件名**：`YYYYMMDD-R26xxxxxxxx-[纯中文需求标题].md`（需求号必须 R+10 位且与 `req_id` 一致；历史批量修复调 `scripts/fix_reqid_filenames.py`）。
- **Front Matter**：9 必填（`req_id`/`submitter`/`ndw` 单系统 `0.3` 多系统 `0.5`/`created`/`updated`/`tags`/`domain`/`system`/`status`）+ 3 选填（`receiver`/`co_receiver`/`source_hash`）。
- **预计上线日期**：`预计上线日期：YYYY年MM月上线`（默认 = **今天 + 2 个月**，严禁取平台期望时间；已有文档更新保留原日期）。

---

## 📋 评审纪要 9 项速查表（完整范例与单系统主改造口径见 [`references/review_minutes_guide.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/review_minutes_guide.md)）

> **排版铁律**：① 小节冒号 `：` 后必换行；② 首行不分状态一律固定句式 `YYYY年MM月DD日经[受理人真名]与**[部门]**[提交人]和**技术研发部**[研发/×××]沟通评审通过`（受理人内联、禁状态词、禁独立行受理人、禁需求主管混入，R13 校验）；③ 方案 B 缩进阶梯：项标题 **0** → 正文/`(N) 系统全称：` **3** → 第 4/8 项子行 **4** → `①` 子项 **5**（禁 6/7/8 空格）；④ 末尾「预计上线日期」后仅可跟附件清单。

| 序号 | 小节名称 | 核心约束 | 无内容写法 |
| :-: | :--- | :--- | :---: |
| **1** | **需求补充说明** | 仅补充上下游交互边界/另提需求/关联需求说明，不重复改造内容 | `无` |
| **2** | **改造范围** | `system_list.csv` 中文全称逗号单行（低延时不带括号域；KGBP 写低延时；集中营运默认另提需求不列此项；单系统主改造只列唯一主改造系统） | 必填 |
| **3** | **各系统改造功能** | `(N) 系统全称：`+`①②` 业务语言，以原文对应条目为准；多系统对称；非本组仅配合时不展开，**他组主改造必须展开** | 必填 |
| **4** | **前端界面** | `(N) 系统全称：` + 4 空格子行，仅写**业务菜单名+功能号**（禁报表代码/serviceId/Dao）；仅给接口号须用 `menu_interface_query.py` 反查；集中营运注明「默认另提需求承接」 | `无`（留依据） |
| **5** | **接口交互** | 确有跨系统接口/文件传递才填且经 `fwzl-mcp` 核对；平行改造写 `无` | `无` |
| **6** | **业务参数** | 新增/修改的全局参数（编码、类型、默认值、开闭影响） | `无` |
| **7** | **灰度上线关注** | 默认首行 `否` + 次行 `具体以后续实际开发评估为准。`；涉灰度/开关/存量兼容时按 `review_minutes_guide.md` §2.5 追加可逆最小实验 | 默认两行 |
| **8** | **联测涉及系统** | **与第 2 项绝对互斥**；仅填改造范围外的外围配合系统；有明确配合职责时按 `(N) 系统全称：` + 4 空格子行详述 | `无`（留依据） |
| **9** | **业务关注点** | 资金/头寸、事中风控、清算切日、跨系统协同四大维度，业务语言分点 | 必填 |

---

## 📐 研发 Markdown 标准输出模板（完整范例见 [`references/output_template.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/output_template.md)）

```markdown
---
req_id / submitter / receiver / co_receiver / ndw / created / updated / tags / domain / system / status / source_hash
---
# [纯中文需求标题]
#### **一、需求背景**（100% 原文照搬，滤占位符）
#### **二、需求内容**（100% 原文照搬，滤占位符）
#### **三、技术实现**
##### （一）核心业务逻辑（现状 vs 目标对照表 + 对象×口径归属表 + 场景变动用例矩阵）
##### （二）系统间协作与防重复机制（处理时序 + 防重复提交 + 业务时序图 + 接口/文件数据流图）
##### （三）代码溯源与改造点定位（溯源总览 → 各系统溯源 → 核心表清单 → 改造点四向映射 → 接口核对）
##### （四）核心伪代码与测试验收（Given/When/Then 用例）
#### **🗺️ 业务全景导航（可选·中大型需求）**（命中条件才输出，插三（四）后、四章前；SVG 存同级 png/）
#### **四、需求矛盾与逻辑漏洞审计**（只输出有风险维度 + 影响范围分析 + 动态待确认事项表）
#### **五、知识积累（可选）**（无则省略）
#### **评审纪要**（首行固定句式 + 9 项 + 预计上线日期）
#### **相关链接**（科技平台详情链接 + 关联需求 + 知识库，引用 200_Knowledge 用 ../../）
```

**四道硬约束**：① 平台链接必须用 `https://fintech.gtht.com.cn/kjpt/DemandManage/details?demandId=R26xxxxxxxx&templateId=8888&flag=1`；② `# [标题]` 后直接进一章，禁「需求概要/元信息」`>` 引用块；③ 数据流图归三（二）、伪代码在三（三）后、四章禁无风险占位、五章无则省略；④ 全景导航仅插三（四）后四章前，禁插一二章间（R11 指纹区间）。

**性能分析模式（`--profile`）**：仅显式带 `--profile`/`--debug` 时末尾输出 4 行耗时表并追加至 [`references/engineering_notes.md`](file:///Users/wujin/.workbuddy/skills/ba-to-dev/references/engineering_notes.md)；日常默认纯净产出。

---

## 🚀 分层并行执行协议

| 波次 | 检索动作 | 依赖 |
| :--- | :--- | :--- |
| **第 0 层** | 需求原文解析 + 本地三级检索（L1/L2/L3 并行） | 无 |
| **第 1 层** | `fast_prefetch.py` 并发发枪（常青库 + `openviking` 多词 `find` + CBM 英文符号 + 接口/菜单/订阅矩阵 + 需求依赖） | 无 |
| **第 1.5 层** | `openviking` 冒头回灌校准 CBM 检索词（业务语义→英文符号） | 第 1 层 |
| **第 2 层** | `openviking read` + `fwzl-mcp` 并发核对 + CBM 0 命中兜底链（换词→grep） | 第 1 层 |
| **第 3 层（压轴）** | `dbq` 数据库交叉验证 + `trace_path` 爆炸半径扫描 | CBM 定位结果 |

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
