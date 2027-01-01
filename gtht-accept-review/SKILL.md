---
name: gtht-accept-review
description: 国泰海通科技平台（fintech.gtht.com.cn）需求受理与完成评审一体化技能（纯 MCP 版，状态感知幂等）。 完全通过 kjptai
  科技平台 MCP 协议访问（服务端鉴权，无需本机登录态、无需浏览器、无需网页抓取）。 先查需求详情与流程状态，按状态分派：待受理 → 调用 accept_requirement
  受理（待受理→讨论中）； 已受理（讨论中）→ **跳过受理**，直接调用 review_requirement 完成评审（讨论中→待拆分）； 已评审（待拆分）→
  **跳过受理、跳过评审**，仅调用 add_requirement_review_minutes 新增会议纪要。 全程幂等：已受理不再受理、已评审不再评审，仅补充/更新会议纪要。
  共同受理人场景：当当前用户（吴进-125360）为需求「共同受理人」时，**无论需求状态如何**（待受理/讨论中/待拆分/开发中等），仅调用 add_requirement_review_minutes 新增会议纪要（不执行受理、不执行评审），纪要来源读取用户本地修改后的 md 文件。
  自动解析 `ba-to-dev` 产出的需求分析 Markdown 文档，提取需求编号、评审纪要正文、预计上线日期等要素， 构造评审参数（subdivisionType=普通业务功能、isService
  按业务域判定、title=需求名称_日期、 reviewDeliveryTime 从纪要预计上线日期提取、mettingSummary=纪要正文 HTML）。
  两段式确认协议：调用 prepare 后向用户展示摘要，用户在对话中明确确认后携带令牌完成提交（WorkBuddy
  客户端不渲染确认卡片，令牌不可见，须 HTTP 直连 kjptai MCP 提取）。 支持 `--yes`/`--auto` 预授权：
  命令显式携带时跳过对话确认自动提交（落库参数与两段式完全一致，默认仍两段式确认；`--yes` 同时跳过 Step 5 最终验证查询，信任提交成功响应）。 触发词：受理需求、受理、完成评审、完成需求评审、需求受理、accept-review、gtht-accept-review。
disable: false
---


# 国泰海通需求受理与完成评审技能（纯 MCP 版）

自动从 `ba-to-dev` 产出的需求 Markdown 文档中提取评审纪要等要素，在国泰海通科技平台（fintech.gtht.com.cn）中**按状态幂等推进**：待受理 → 受理（待受理→讨论中）；已受理 → 跳过受理，完成评审（讨论中→待拆分）；已评审 → 跳过受理+评审，**仅新增会议纪要**。全程不重复操作。

> ⚡ **性能与可靠性（2026-08-28 优化）**：
> - **访问方式（MCP 协议 + 令牌直连脚本）**：查询/校验/提交全部走 `kjptai` MCP 工具；但 `accept_requirement` / `review_requirement` 的 **prepare 经工具通道不直出 `confirmationToken`**（与 `gtht-story-split` 中 `start_technical_evaluation` 同现象：工具渲染层只显示 `content[0].text` 摘要，令牌藏在 `structuredContent.data` 不可见），**必须**用 `scripts/kjptai_prepare.py` HTTP 直连提取令牌——这是令牌提取的唯一可靠路径，勿尝试改为工具通道 prepare（否则丢令牌、提交失败）；
> - **状态感知幂等**：执行写操作前必查 `query_requirement_flow` 真实状态——已受理跳过受理、已评审跳过评审、已评审仅补纪要，杜绝重复确认交互；
> - **单 prepare 原则（省 1 次往返/写操作）**：prepare 阶段**只调一次** `scripts/kjptai_prepare.py` HTTP 直连（一步完成 prepare + 摘要打印 + 令牌/会话/requestId 提取并写入 `/tmp/kjptai_confirm_params.json`），用其打印的摘要向用户展示；**禁止**再在对话内用 MCP 工具重复 prepare。提交时读取 `/tmp` 文件携带**全部参数 + 令牌**，避免漏字段；
> - **补纪要默认自动提交（P0-1，2026-09-15）**：`add_requirement_review_minutes`（仅新增纪要、不推进状态、风险极低）场景 prepare 后**默认直接提交**，无需等待用户对话确认（当前最大耗时点=等待确认的交互轮次）；仅当用户显式要求先看摘要再确认时才两段式；
> - **合并查询（P0-2，2026-09-15）**：`query_requirement_flow` 返回已含 `updateTime`（R2609110107 实测确认），Step 3.5a 同步检测直接复用，不再单独调 `query_requirement`（省 1 次 MCP 往返）；
> - **提交响应信任（P1-4，2026-09-15）**：受理/评审/补纪要提交返回 SUCCESS 即信任落库成功，**默认不调 Step 5 验证查询**；仅在响应异常时才回查 `query_requirement_flow`（省 1 次往返）；
> - **`--yes` 预授权模式（省 2 轮用户交互）**：命令显式携带 `--yes`/`--auto`（如 `/gtht-accept-review R26xxxxxxx --yes`）时，跳过对话确认自动提交，落库参数与两段式完全一致；
> - **ToolSearch 缓存**：工具名稳定（`mcp__kjptai__*`），默认直接调用；仅在返回参数校验失败时才 `ToolSearch` 刷新 schema，省 1 次启动查询；
> - **受理+评审连跑确认（2026-10-08 用户偏好固化，默认）**：需求处于「待受理」时，受理+评审**默认一次确认连跑**（等价 `--merge`：展示受理摘要时说明「确认后将自动继续完成评审」，一次授权完成 待受理→讨论中→待拆分 两跳，省 1 轮确认）；禁止擅自零确认落库；
> - **全流程连跑（2026-10-14 新增，一次确认贯通 受理→评审→拆 Story→技术评估）**：在受理+评审连跑基础上继续向后延伸——**评审 prepare 展示摘要时同步说明「确认后将自动继续完成 Story 拆分及技术评估」**，用户确认后：受理提交 → 自动评审提交 → **自动进入跨技能连跑**（调用 `gtht-story-split` 流程：**复用本次 `query_requirement_flow` 结果** statusName/stories[]/receiver 作为闸门+幂等依据免查 flow，需求要素从 MD 提取 → create_story prepare→提交 → start_technical_evaluation prepare→提交，全程不再二次询问，**技术评估授权在本次确认中一并获取**，符合两段式原则——用户一次确认覆盖三个写操作授权，非零确认）；若评审 prepare 返回 NEEDS_INPUT/缺字段则**回退两段式**、不擅自继续；用户明确「仅受理/仅评审/仅到评审为止」时仅推进到对应环节（全流程连跑自动关闭）；
> - **`--submit` 连跑评审优先（2026-11-09 R2611050089 沉淀）**：受理+评审连跑时，评审步骤**优先用 `kjptai_prepare.py --submit` 一步完成 prepare+submit**（自动合并 `serverSubmitArgs.values` 全字段，杜绝 MCP 工具手动提交漏字段导致 "Confirmed values changed" 失败重试）；长 HTML `mettingSummary` 先写 `/tmp/review_args.json` 再传参，避免 shell 转义错误；
> - **`--md` 一键组参（2026-12-15 P1）**：`kjptai_prepare.py --tool review_requirement --md <需求MD> --submit` 直接由 MD 组参（需求号/title/纪要 HTML/isService/`reviewDeliveryTime`），**取代**「`md_to_review_html.py` → 写临时 py 脚本转 JSON → 读文件传参」三段式，省 1 次临时脚本与 1 次文件读写；`--args` 可作字段覆盖；
> - **检4 口径显式化 + 留痕（2026-12-15 P1/P2）**：`--wishdate md|platform` 一次定案（不再每轮追问），`--sync-md`/`--sync-caliber` 把口径写回 front matter，下轮检4 自动转 acknowledged；**补纪要场景自动降级（2026-12-31 P2）**：「待拆分」=已评审→仅 `add_requirement_review_minutes` 不写交付时间，检4 冲突只 ℹ️ 提示、不输出 A/B 两案、不计告警（详见 Step 3.5a）；
> - **审计留痕（2026-12-15 P2）**：`/tmp/kjptai_confirm_params.<tool>.json` 按工具快照 + `/tmp/kjptai_confirm_history.jsonl` 追加 prepare/submit 记录，受理+评审连跑时两段 `requestId`/令牌不再互相覆盖；
> - **令牌提取（HTTP 直连法，2026-08-21 实测 + 2026-08-28 校正）**：`confirmationToken` 在 MCP 响应 `structuredContent.data` 中，工具渲染层不显示；`accept`/`review` 必须 HTTP 直连 `kjptai_prepare.py` 提取（脚本不落盘令牌、仅写本机会话参数文件供提交复用）；
> - 若 kjptai MCP 工具不可用，提示检查 **kjptai 连接器**信任状态，无脚本回退。

---

## 📌 架构与依赖

- **访问方式（唯一）**：仅通过 `kjptai` MCP 协议。由 Agent 在对话中直接调用 MCP 工具（工具名前缀 `mcp__kjptai__`），**不调用任何 API/脚本**（令牌提取用 `scripts/kjptai_prepare.py` HTTP 直连，属 prepare 一环）。
- **前提条件**：`kjptai` 连接器已信任启用。若工具不可用，需检查：
  1. `~/.workbuddy/mcp.json` 中 `kjptai` 指向 **`https://fintech.gtht.com.cn/kjptai/api/mcp`**（X-Platform-Id: `kjpt_prod_...`）——若指向 `devopsai/api/mcp` 只会有 5 个流水线工具；
  2. 修改后**重启/新建会话**并重新信任 kjptai 连接器；
  3. **ToolSearch 懒加载**：默认信任已知工具名直接调用；仅当返回参数校验失败再 `ToolSearch` 加载 schema 刷新。

### 核心 MCP 工具清单

| MCP 工具 | 用途 | 关键参数 |
|---|---|---|
| `mcp__kjptai__query_requirement` | 需求详情+前置校验（模式 B 取要素用） | `demandId`（R 开头完整编号） |
| `mcp__kjptai__query_requirement_flow` | 流程与可执行操作（受理/评审前必查，状态分派唯一依据） | `demandId` |
| `mcp__kjptai__accept_requirement` | **受理需求（两段式确认）** | `demandId`（提交时携带令牌参数，见单 prepare 章节） |
| `mcp__kjptai__review_requirement` | **完成评审（两段式确认）** | `demandId` + 评审参数（提交时携带令牌参数，见单 prepare 章节） |
| `mcp__kjptai__add_requirement_review_minutes` | **仅新增会议纪要（两段式确认，不推进状态）** | `demandId` + `title`/`reviewType`/`summaryType`/`mettingSummary`（提交时携带令牌参数，见单 prepare 章节） |

### 单 prepare 原则（HTTP 直连令牌提取法，2026-08-21 实测 + 2026-08-28 合并优化）

**实测结论：WorkBuddy 客户端（官方/自定义模型均一样）不会渲染「请确认执行」确认卡片**。`confirmationToken` 位于 MCP 响应的 `structuredContent.data.confirmationToken`，而工具调用结果只渲染 `content[0].text` 摘要，令牌不可见。正确流程（prepare 仅 1 次）：

1. **Prepare（脚本 HTTP 直连，一步）**：运行 `scripts/kjptai_prepare.py --tool <toolName> --args '<argsJson>'`，脚本完成：
   - HTTP 直连 kjptai MCP（initialize → notifications/initialized → tools/call 同一工具同一参数）；
   - 打印确认摘要（`content[0].text`，供向用户展示）；
   - 提取 `confirmationToken` / `expectedUpdateTime`（= updateTime）/ `sessionId`（**优先 structuredContent 的 `_meta.sessionId`，fallback HTTP header 的 Mcp-Session-Id**）/ `requestId`（**自动提取服务端 `mcpContinuation.submitArguments.requestId`，缺失回退本地 UUID**）；
   - 将上述 + **prepare 原参数 args** 写入 `/tmp/kjptai_confirm_params.json`。
2. **向用户展示摘要**（默认两段式需等待用户在对话中明确回复「确认」；`--yes` 模式跳过本步）。
3. **携带令牌提交（对话内 MCP 工具调用）**：读取 `/tmp/kjptai_confirm_params.json`，再次调用同一工具，附加 `confirmationToken` + `expectedUpdateTime` + `requestId` + `confirmed=true` + `_meta.sessionId`（文件中的 sessionId），并**原样携带 `args` 中全部业务字段**落库完成。

4. **`--submit` 一步模式（2026-10-21 新增；2026-11-01 修复 values 规范化，性能优化）**：prepare 时追加 `--submit` 参数（`--yes` 语义，仅显式指定启用），脚本在同一会话内**自动携带 confirmed=true 完成提交**，提交结果写回 `/tmp` 文件 `submitResult`（SUCCESS/FAILED）/ `submitSummary` 字段，省去「parse 落盘文件 → 再构造提交参数」往返。**2026-11-01 修复**：提交参数以服务端 prepare 回显 `serverSubmitArgs.values`（规范化值）为权威——枚举值（如 `reviewType=评审通过`）被服务端改写为 UUID 码（`f54fbe2e…`）时，直接回传原始中文值会报「Confirmed values changed; prepare again」导致失败重试；现以 `values` 覆盖、prepare 原 args 中未含在 values 的业务字段（title/mettingSummary/summaryType 等）兜底保留，绝不丢字段。默认 prepare-only，两段式确认流程不受影响。

> ⚠️ **为何 prepare 必须走 `kjptai_prepare.py` 而非工具通道**：本会话实测（`accept_requirement` 经 `DeferExecuteTool` 工具通道 prepare 在错误态仅返文本错误、不返令牌）+ `gtht-story-split` 对 `start_technical_evaluation` 的实测结论（「同 accept-review 的 review/accept 现象」）均表明——`accept_requirement` / `review_requirement` 的 prepare 经 MCP 工具通道**不直出 `confirmationToken`**（工具渲染层只显示 `content[0].text` 摘要，令牌藏在 `structuredContent.data` 不可见）。因此这两个工具的令牌**只能**靠 `kjptai_prepare.py` HTTP 直连提取；若改为工具通道 prepare 会丢令牌、提交失败。第 1 点「改走工具通道、弃用脚本」对这两个工具**不可行**（平台机制限制，非技能短板），脚本必须保留。
> ⚠️ **禁止重复 prepare**：上一代流程在「工具通道 prepare 展示摘要」后又「HTTP 直连脚本 prepare 取令牌」，等于同一 prepare 调了 2 次（净多 1 次往返）。本版**只用脚本 prepare 一次**，摘要与令牌同源，杜绝冗余。
> ⚠️ **提交必须携带全部业务字段（实测强约束）**：`confirmed=true` 的提交调用必须**原样连同 `/tmp` 文件 `args` 中全部业务字段**（如 `subdivisionType`/`isService`/`title`/`reviewType`/`summaryType`/`mettingSummary`/`reviewDeliveryTime`/`technologySystemRelated`/`technologyReceiver` 等）一并传入。仅传 `demandId` + 令牌字段会被服务端当作「新一次 prepare」重新返回「还需要补充信息」，导致提交失败（该次未写库，复用原 `requestId` 补全字段重试即可）。脚本已自动保存 `args`，提交时直接展开即可避免漏字段。
> ⚠️ 令牌时效（服务端机制）：任何一次成功写库都会使需求 `updateTime` 前移，旧令牌随之失效（报「需求状态或内容已变化」）。受理与评审分属两个独立 prepare + 提交，各自提取各自令牌，互不影响。
> ⚠️ 幂等提示：重复 prepare 会生成多个新令牌，旧令牌不因新 prepare 失效；提交必须使用**最近一次** prepare 的令牌 + 该次响应的 sessionId。
> ⚠️ **requestId 以服务端回显为准（2026-10-21 规则统一，覆盖旧版「以落盘为准」）**：prepare 响应 `mcpContinuation.submitArguments.requestId` 为**服务端权威值**，`kjptai_prepare.py` 已自动提取并覆盖落盘 `requestId` 字段（stdout 明确打印「requestId (服务端) …（提交以此为准）」）；本地 UUID 存入 `localRequestId` 仅作服务端未回显时的回退。**提交一律使用落盘 `requestId`（= 服务端回显值）**，并同时落盘 `serverSubmitArgs`（submitArguments 原文，含服务端规范化 values 可复用于提交）。实测：R2609170003 评审用服务端回显 `c67c36ff-…` 提交一次成功；早期 R2609160070 受理「以落盘 UUID 提交成功」属服务端未回显场景，规则现已统一。同一次提交超时重试仍复用该值。

**`--yes` 预授权模式（2026-08-28 新增）**：
- 触发：用户命令显式携带 `--yes` 或 `--auto`（如 `/gtht-accept-review R26xxxxxxx --yes` / `受理 R26xxxxxxx --auto`）。
- 行为：Step 3a / Step 4b / Step 6a 的 prepare 执行后**不等待用户对话确认**，直接读取 `/tmp` 文件自动提交（落库参数与两段式完全一致）。
- **受理+评审连跑（`--yes` 核心提速点，2026-09-16 固化）**：需求处于「待受理」时，`--yes` 模式下 Step 3 受理提交成功后**自动继续 Step 4 评审 prepare + 提交**，全程零用户交互（受理与评审各自独立 prepare + 提交，令牌互不干扰，符合令牌时效规则）；一次命令完成 待受理→讨论中→待拆分 两跳。
- 安全边界：默认关闭，仅命令级显式 opt-in 生效；落库结果、状态流转、纪要内容与两段式确认**无任何差异**，功能质量不变。
- 不适用：终态需求（已上线/已终止/草稿）仍按硬闸门停止，不受 `--yes` 影响。

**`--merge` 合并确认模式（2026-09-16 新增，一次确认完成受理+评审）**：
- 触发：用户命令显式携带 `--merge`（如 `/gtht-accept-review R26xxxxxxx --merge`），或用户口语表达「受理并完成评审 / 受理评审一起做」且需求处于「待受理」。
- 行为：**仅需一次用户确认**——Step 3 受理 prepare 展示摘要时，同步向用户说明「确认后将自动继续完成评审」，用户确认后：受理提交 → **自动**评审 prepare → **自动**评审提交（复用用户本次授权，不再二次询问）。
- 与 `--yes` 的区别：`--yes` 零确认（受理+评审全自动）；`--merge` 一次确认（用户看见受理摘要后授权，评审复用授权）。
- 安全边界：评审参数（纪要正文/交付时间）构造规则与两段式完全一致，仅确认次数减少；若评审 prepare 返回 NEEDS_INPUT/缺字段（如纪要要素不完整），**自动回退两段式**，向用户展示评审摘要等待单独确认，不擅自提交残缺参数。
- 不适用：需求已受理（讨论中）时仅评审，正常两段式/`--yes` 即可，无合并必要。
- **默认开启（2026-10-08 用户偏好固化）**：当需求处于「待受理」且用户表达受理/评审意图（如「受理」/「完成评审」/「受理评审」/给出需求号示意全流程推进）时，**不再要求显式携带 `--merge`**——技能默认按 `--merge` 等效流程执行：一次确认完成「受理+评审」连跑（受理摘要展示时同步说明「确认后将自动继续完成评审」，用户确认后受理提交 → 自动评审 prepare+提交，不再二次询问）。用户明确「仅受理/只受理」时才退化为单步受理两段式；仍可用显式 `--merge`/`--yes` 覆盖。

---

## 🚀 使用模式

### 模式 A：解析 ba-to-dev 需求文档（推荐）

用户给出需求编号或 `ba-to-dev` 产出的 Markdown 文档时：

1. **自动定位需求文档（默认取最新 MD）**：优先读取 `/Volumes/Macintosh HD_Data/obsidian/100_Projects/需求分析/` 目录下对应需求编号的 Markdown 文档；**若存在多份同编号文档（含草稿/备份），默认取 Front Matter `updated` 时间最新（或文件名日期最新）的一份作为纪要来源**，用户无需显式指定路径；仅当最新 MD 缺失或用户明确指定其他版本时才询问。
   - **共同受理人场景（纪要来源=用户本地修改后的 MD）**：当 Step 1 判定当前用户（吴进-125360）为需求「共同受理人」时，纪要来源**优先读取用户本地修改后的 md 文件**——识别顺序：① 用户显式指定的文件路径（最高优先）；② 需求分析目录下同编号 MD 中**用户最近实际编辑**的一份（文件系统 mtime 最新，或 Front Matter 含 `co_receiver` 字段/内容带用户手工修订痕迹——ba-to-dev 生成时平台无共同受理人则不含该字段，用户手工补充 `co_receiver` 即视为维护痕迹）；③ 兜底按规则 18 取最新 MD。**以用户本地内容为准**，不因平台 `updateTime` 更新而改用平台内容构造纪要；若无法定位用户本地修改版，向用户确认文件路径。
2. **提取要素（不调 query_requirement，省 1 次查询）**：
   * **`demandId`**：读取 Front Matter `req_id: R26xxxxxxx` 或标题/链接中的需求编号；
   * **需求名称**：文档标题或 Front Matter 中的需求名称；
   * **评审纪要正文**：截取 **`#### 评审纪要`**（或 `## 评审纪要`）小节下的**全量正文内容**（含沟通时间与人员、1~9 条目、末尾 `预计上线日期：YYYY年MM月上线` 行）；
   * **预计上线日期**：从纪要正文末行 `预计上线日期：YYYY年MM月上线` 提取；**「X月上线」按该月月末日处理**（如 `2026年10月上线` → `2026-10-31`），评审预计交付时间 = 月末日 − 14天（如 `2026-10-17`）；MD 若已写具体日期（如 `2026-10-16`）则直接 − 14 天，勿再推周末；
   * **isService 判定**：需求涉及交易、账户、资金、清算相关业务 → `"1"`；其他 → `"0"`。

### 模式 B：命令行式（需求编号直接指定，无 MD）

用户直接说「受理 R26xxxxxxx 并完成评审」「补纪要 R26xxxxxxx」且未提供 MD 文档时：
1. 调用 `query_requirement(demandId)` 取要素（状态、受理人、名称、优先级、所属系统）；
2. 评审参数从 `query_requirement` 返回推断，或提示用户补充；
3. 始终按 Step 2 状态分派表幂等推进（已受理跳过受理、已评审跳过评审、已评审仅补纪要）。

---

## ⚙️ 执行流程

### Step 1：查流程状态 → 状态分派（模式 A 仅查 flow，省 query_requirement）

- **模式 A（有 ba-to-dev MD）**：**只调用** `mcp__kjptai__query_requirement_flow(demandId)`，要素已从 MD 提取，不调用 `query_requirement`（省 1 次查询）。
- **模式 B（无 MD）**：先 `query_requirement(demandId)` 取要素，再 `query_requirement_flow(demandId)` 分派。

`query_requirement_flow` 返回确认：
- 当前需求状态（`requirement.status` / `requirement.statusName`）；
- 当前用户**可执行**的操作集合（受理需求 / 完成评审 / 新增纪要等）；
- 受理人信息（`receiver` / `coReceiver` 等字段，以实际返回为准）；
- **平台最新 `updateTime`**（`requirement.updateTime` 或顶层 `structuredContent.data.updateTime`，2026-09-15 实测确认存在）——供 Step 3.5a 同步检测复用，**避免再调 `query_requirement`**（P0-2 合并查询优化）。

> ⚡ **flow 一键查询+解析（2026-11-01 极速版）**：`query_requirement_flow` 返回约 53KB 嵌套 JSON（demand/flow/availableActions/stories/requirement/operatorStaffId 六部分），**不得手写临时脚本或人工翻阅**。查询用 `scripts/query_flow.py --demandId R26xxxxxxx --parse` **一条命令完成**（内置禁代理 + **无状态直连**——服务端 JWE 鉴权无需 initialize 握手，2026-11-01 实测一次成功，省 2 次往返）：`--parse` 直接输出决策所需最小摘要（等价「原始响应 | parse_flow.py」，省 1 次管道往返）；需留痕时加 `--out <文件>` 持久化原始响应，再交 `scripts/parse_flow.py` 解析（<0.3s，支持 stdin / `--json` 直传）。摘要含需求编号/标题/当前状态/updateTime/受理人与共同受理人/部门/期望上线/**可执行操作中文清单**（按 buttonName 判断受理/评审/纪要动作是否可用）/存量 Story（数量+列表）/需求摘要。

**共同受理人判定（优先级最高，先于状态分派）**：
- 若当前用户（**吴进-125360**）为需求的「**共同受理人**」（`coReceiver` 字段含吴进），则**无论需求状态如何**（待受理/讨论中/待拆分/开发中等），**跳过受理、跳过评审**，直接进入 **Step 6 仅新增会议纪要**（`add_requirement_review_minutes`，不推进状态）；
- 纪要来源：**读取用户本地修改后的 md 文件**（优先用户显式指定文件，否则取需求分析目录下同编号 MD 中用户最近编辑的一份，识别规则见模式 A）；
- 若当前用户为需求「受理人」（`receiver`=吴进）或非受理人，则按下方状态分派表正常推进。

**按 `statusName` 分派（幂等核心，禁重复操作）**：

| 当前状态 | 受理 | 完成评审 | 会议纪要 | 后续动作 |
|---|---|---|---|---|
| `待受理` | ✅ 执行 | — | — | Step 3 受理 → Step 4 评审 → Step 5 验证 |
| `讨论中`（已受理未评审） | ⏭️ **跳过**（已受理） | ✅ 执行 | — | 直接 Step 4 评审 → Step 5 验证 |
| `待拆分`（已受理+已评审） | ⏭️ **跳过**（已受理） | ⏭️ **跳过**（已评审） | ✅ 执行 | 直接 Step 6 **仅新增会议纪要** |
| 已上线 / 已终止 / 草稿等终态 | ⛔ | ⛔ | ⚠️ 视可执行操作 | 向用户说明原因并停止（纪要如需补充另议） |

> ⛔ **硬闸门失败即停**：任一前置不满足（终态/无权限），向用户说明原因并停止。
> ⚡ **幂等铁律**：已受理（讨论中/待拆分）**严禁重复调用 `accept_requirement`**；已评审（待拆分）**严禁重复调用 `review_requirement`**——重复操作会触发服务端状态校验失败（「需求状态或内容已变化」），浪费一次确认交互。

### Step 3：受理需求（单 prepare + 两段式/`--yes`/`--merge`）

**前置条件（幂等跳过）**：仅当状态为「待受理」且当前用户可执行受理操作时才执行本步。若已处于「讨论中」/「待拆分」（已受理），**直接跳过本步**，不调用 `accept_requirement`。

#### 3a. Prepare（脚本一步取摘要+令牌）

运行（Bash，内网 HTTP 直连按需设 `BypassSandbox: true`；`kjptai_prepare.py` 已内置禁用系统代理，无需再设 `NO_PROXY`）：

```bash
# 两段式（默认）：prepare only，展示摘要等待确认
/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \
  /Users/wujin/.chat/skills/gtht-accept-review/scripts/kjptai_prepare.py \
  --tool accept_requirement --args '{"demandId":"R26xxxxxxx"}'

# --yes 模式：prepare + auto-submit 一步完成
/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \
  /Users/wujin/.chat/skills/gtht-accept-review/scripts/kjptai_prepare.py \
  --tool accept_requirement --args '{"demandId":"R26xxxxxxx"}' --submit

# 2026-12-15 P1：--md 模式（需求号从 MD front matter req_id 自动提取，可省 --args）
/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \
  /Users/wujin/.chat/skills/gtht-accept-review/scripts/kjptai_prepare.py \
  --tool accept_requirement --md "<需求MD路径>" --submit
```

脚本打印确认摘要（含需求编号、状态流转 待受理→讨论中、受理人）并写入 `/tmp/kjptai_confirm_params.json`（同时留一份按工具快照 `/tmp/kjptai_confirm_params.accept_requirement.json`，并追加一条审计记录到 `/tmp/kjptai_confirm_history.jsonl`）。向用户展示摘要：
- **默认连跑（2026-10-08 用户偏好固化，等价 `--merge`）**：展示受理摘要时**同步说明「确认后将自动继续完成评审」**，等待用户一次确认后进入 3b，受理提交后**自动进入 Step 4 合并提交流程**（不再等待二次确认）；仅当用户明确「仅受理」时才走单步受理两段式；
- **`--yes` 模式**：跳过等待，直接进 3b；
- **`--merge` 模式**：与默认连跑行为一致（显式携带时同样一次确认完成受理+评审）。

#### 3b. 携带令牌提交（落库）

> ⚡ **连跑模式推荐**：若受理阶段已用 `--submit`（`--yes`/连跑模式），则受理已落库，跳过本步直接进入 3c。

读取 `/tmp/kjptai_confirm_params.json`，调用 `mcp__kjptai__accept_requirement`，附加 `confirmationToken` + `expectedUpdateTime` + `requestId` + `confirmed=true` + `_meta.sessionId`（文件 sessionId），`args` 原样展开。受理成功（待受理→讨论中）。

> 💡 **受理提交经 MCP 工具通道较稳定**（仅需 `demandId` + 令牌字段，无复杂 `values`），R2611050089 实测一次成功。评审提交（4c）则因 `values` 字段多、易漏字段，推荐用 `--submit` 一步模式。

> ⛔ 若用户拒绝确认（两段式/`--merge` 均适用），则本次受理不落库，可重新 prepare。

#### 3c. 受理成功 → 自动进入 Step 4（隐式验证 + 合并/连跑）

**不单独查询** `query_requirement_flow`。直接进入 Step 4 review prepare：
- **`--merge` 模式**：受理提交成功后**自动执行 Step 4b**（用 `--submit` 一步完成评审 prepare+submit，复用用户之前的一次授权），全程无需用户再次确认。**若评审 prepare 返回 NEEDS_INPUT/缺字段，自动回退两段式**，向用户展示评审摘要等待单独确认（不擅自提交残缺参数）。
- **`--yes` 模式**：受理提交成功后自动进入 Step 4b `--submit`（零确认连跑）。
- **默认连跑（2026-10-08 用户偏好固化，等价 `--merge`）**：受理提交成功后自动执行 Step 4b `--submit`（复用本次授权，不再二次确认）；仅当用户明确「仅受理」时才展示受理成功结果、等待后续指令；
- 若 review prepare 返回状态异常（仍待受理），回退查询核查。最终状态以 Step 5 条件验证为准。

### Step 3.5：评审前信息一致性双检（P1+P2 优化，2026-09-09）

> **背景**：R2609080068 实测评审纪要返工 3 次（改造范围/各系统改造功能/测试范围均被业务方纠正），根因是评审参数构造前未做「本地 MD 与平台信息一致性」及「纪要要素完整性」双检。本步在评审 prepare 前强制执行，杜绝返工。

#### 3.5a. 本地 MD 与平台信息同步检测（P2，合并查询优化 2026-09-15）

**目的**：避免本地 ba-to-dev MD 与平台最新需求内容漂移（本次 `--force` 时才发现平台已更新 V.7，本地还是旧版）。

- **优先复用 Step 1 的 `query_requirement_flow` 返回（省 1 次 MCP 往返）**：已实测确认 flow 返回含 `requirement.updateTime` 与顶层 `structuredContent.data.updateTime`（R2609110107 探测，2026-09-15），直接取该值作为平台最新 `updateTime`，**不再单独调用 `query_requirement`**；
- **仅当 flow 返回无 `updateTime` 字段时**（异常/缺字段），才回退调用 `mcp__kjptai__query_requirement(demandId)` 读取平台 `updateTime`；
- 对比本地 MD Front Matter 的 `updated` 字段（或文档头部的更新时间）与平台 `updateTime`；
- **若平台 `updateTime` 晚于本地 `updated`** → 提示用户本地文档已过期，建议先运行 `/ba-to-dev R26xxxxxxx --force` 刷新后再评审，**不要**基于过期文档构造评审参数；
- 若一致或本地更新 → 继续。

> ⚠️ **强制**：评审纪要正文（mettingSummary）必须与**平台最新版**需求内容一致。若检测到平台有更新而用户选择不刷新，须在纪要中标注「按本地 MD 版本，待与平台最新版核对」。

> ⚡ **自动化落地（2026-11-23 首版 → 2026-12-08 升级为「评审前四检」→ 2026-12-25 增检5「纪要要素一致性」）**：优先用 `query_flow.py --demandId R26xxxxxxx --parse --check-md <MD路径>` 一步完成 flow 查询 + 四检+纪要一致性（复用同一次 flow 响应，不重复请求）。检查由 `scripts/md_preflight.py` 承接（也可单独运行 `python md_preflight.py --md <MD> --demandId R26xxxxxxx [--skip-diff] [--json] [--minutes-only|--full-review]`）：
>
> | 检项 | 判据 | 权威性 | 命中时动作 |
> |---|---|---|---|
> | 检1 内容漂移 | 拉平台 `description`（HTML→纯文本归一化）与本地 MD「一、需求背景+二、需求内容」**逐行 diff** | **权威** | 打印「平台有、本地无」/「本地多出」逐行清单；缺行须补进本地一/二章（或 `/ba-to-dev --force`）后再评审 |
> | 检2 时间漂移 | 平台 `updateTime` vs front matter `updated`（**支持带时分秒** `updated: 2026-12-08 17:30`） | 参考 | 仅提示，**结论以检1 为准**——日期粒度无法区分「同日多次改稿」 |
> | 检3 共同受理人 | flow `demand.commonReceiver` vs front matter `co_receiver`（**兼容单行 `姓名-工号` 与 YAML 列表式 `  - 姓名-工号`**） | 权威 | 不一致时打印建议值 `co_receiver: 姓名-工号`；落库后可用 `--sync-co` 自动写回（见下） |
> | 检4 上线日期 | flow `demand.wishDate` vs 纪要「预计上线日期：YYYY年MM月上线」 | 权威（评审）/ 提示（仅补纪要） | **两口径同时给出**（按纪要月末 −14 天 / 按平台 wishDate −14 天）+ `--wishdate md\|platform` 一次定案；front matter 已留痕 `plan_month` 时转 ℹ️ acknowledged，不再重复告警；**「仅新增会议纪要」场景（flow 状态「待拆分」自动判定的 `minutes_only`）冲突降级 ℹ️ 提示、不输出 A/B 两案、不计告警**（见下） |
> | 检5 纪要要素一致性（2026-12-25 P2） | 纯本地扫描：①「需求补充说明」承诺的机制（审核通过才生效/灰度/熔断/双路）是否在「3. 各系统改造功能」逐系统落地；②「2. 改造范围」各系统是否有对应改造块 | 权威（机制）/ 提示（系统块） | 机制漏写（如前台写了审核入口、后台只写「查询、修改功能」）→ ⚠️ 计入告警，prepare 前必须补正本地 MD；「只读/停用/关闭/移交/迁出」条目自动豁免；改造范围系统缺独立块（可能为非本组配合系统）→ ℹ️ 提示不阻塞。R2612240467 实测驱动 |
> 
> **为何检1 必须做内容 diff（2026-12-08 R2612080034 实测教训）**：该单本地 MD 基于旧版生成，提交人当日 15:49 在平台改稿新增了一行原文「涉及交易系统：低延时、集中交易、顶点、华锐」；因 front matter `updated` 只有日期粒度（同为 2026-12-08），旧的时间比对**无法判定本地是否已含该行**，最终靠人工调 `descriptionVersions` 肉眼比对才发现。同一轮人工还发现 `co_receiver` 未同步（盛浅雨-029709）、平台 `wishDate` 2026-12-31 与纪要 2027年01月 差整一个月——三者现已全部自动化。
>
> 归一化规则（两侧同源，避免格式噪音误报）：删除线 `<strike>/<del>/<s>` 统一为 `~~text~~`；`<br>`/块级标签→换行；剥离其余标签与 HTML 实体；`&nbsp;`→空格；丢弃空行、「【填写…】」占位符行、`一、需求背景/二、需求内容/三、技术实现` 类章节标题行、**纯水平分隔线 `---`/`***`/`___`（2026-12-15 P1 修复：front matter 结束符与章节分隔线不再误报「本地多一行 ---」）**；MD 侧额外剥离 `**加粗**`/反引号/斜体标记并跳过表格与引用行。
>
> **落库后同步共同受理人（2026-12-15 P2 固化）**：评审/受理成功后，把平台 `commonReceiver` 写回本地 front matter，避免下轮检3 反复告警。命令：`python md_preflight.py --md <MD> --demandId R26xxxxxxx --sync-co "潘首道-020177"`（多人用 `、` 分隔；传 `-` 表示清空）。幂等、统一写单行 `co_receiver: 值` 规范格式、兼容原列表式覆盖；默认不启用，保持四检只读语义。front matter 写法以单行 `co_receiver: 姓名-工号` 为准（库内主流）。
>
> **检4 口径一次定案 + 留痕（2026-12-15 P1/P2，R2612150052 实测沉淀）**：该单平台 `wishDate` = 2027-02-28、纪要 = 2027年03月，差整月；旧检4 只报「不一致」、不给处置动作，也不认已确认口径 → 每轮评审都要人工追问一轮、且结论无处落痕。现由 `scripts/review_caliber.py` 统一裁决：
> - **两口径同屏输出**：`A. 按纪要 2027-03 → 2027-03-17` / `B. 按平台 2027-02-28 → 2027-02-14`，并把「选了口径之后怎么办」直接写成可执行命令；
> - **一次定案**：`--wishdate md|platform`（`md` 为默认，纪要才是评审会上确认过的对客档期）——**该口径在连跑确认里一次授权即可，不单独追问第二轮**；
> - **留痕防复问**：落库后 `--sync-md`（`kjptai_prepare.py`）或 `--sync-caliber md|platform`（`md_preflight.py`）把 `plan_month: YYYY-MM` + `review_delivery_time: YYYY-MM-DD` 写回 front matter；**`plan_month` 按实际采用口径统一推导**（`md` → 纪要月份；`platform` → 平台 `wishDate` 月份，由 `resolve().chosen_month` 提供，2026-12-24 P1 修复：此前恒取纪要月份导致与 `review_delivery_time` 口径分裂，如 R2612230047 平台 2027-01-07 却留痕 `plan_month: 2027-02`）；此后检4 只要 `plan_month` 与 `review_delivery_time` 成对存在且后者与任一合法口径一致即转 **acknowledged**（ℹ️ 只提示、不计入告警）；**acknowledged 状态下以留痕值为权威，`--wishdate` 不再覆盖**（避免两处结论打架）；
> - **`--md` 组参同源**：`kjptai_prepare.py --md` 复用同一 `review_caliber.resolve()` 计算 `reviewDeliveryTime`，命令行与检4 结论不会打架；**2026-12-25 P2**：默认 `--wishdate md` 也拉取平台 `wishDate`，`== 口径裁决 ==` 同屏输出「纪要口径 / 平台口径 / 冲突提示」，避免按默认口径定案后才发现平台档期不同（多 1 次 flow 查询，约 0.3s）；**2026-12-28 P2（R2612250012 实测）**：`--tool accept_requirement --md` 的受理确认摘要额外同屏输出「== 检4 两口径 · 一次确认连跑定案（受理 → 评审）==」——列 A 纪要口径 / B 平台口径、标注当前 `--wishdate` 命中项，并明示「受理步不写 `reviewDeliveryTime`，确认后自动评审按所选口径落库」及评审步切换命令，一次确认即可连口径一并裁决，无需回看上一轮 `query_flow` 输出。
>
> **补纪要场景检4 降级（2026-12-31 P2，R2612230036 实测驱动）**：`add_requirement_review_minutes` 仅新增一条会议纪要、不推进状态、也不写 `reviewDeliveryTime`，因此无需对上线日期做「A/B 两案一次定案」追问。`run_checks`/`query_flow.py`/`md_preflight.py` 新增 `minutes_only`（默认 `None`=按 flow 状态自动推断：**「待拆分」即已评审→仅补纪要**；`--minutes-only` / `--full-review` 显式覆盖），该场景下检4 冲突输出 `ℹ️ …仅提示、不阻断，无需 --wishdate 定案`、status=`info`、不计入 `warnings`；`kjptai_prepare.py` 的 `== 口径裁决 ==` 对补纪要同样降级为 ℹ️ 提示、不再提示「按 --wishdate 定案/切换」。完成评审场景行为不变（`--full-review` 可强制还原）。
>
> 退出码 0=四检+纪要一致性执行完成（无论有无告警）；`md_preflight` 不可用或解析异常时自动回退旧的单点时间比对，不阻塞评审。仅在极端缺字段时按上方人工规则回退。

#### 3.5b. 评审纪要要素完整性 + 业务确认清单（P1）

**目的**：确保评审纪要的「改造范围」「各系统改造功能」「测试范围」与需求内容、业务方意图一致，避免返工。

**① 改造范围完整性检查**：`各系统改造功能` 中列出的系统，与需求内容（`二、需求内容`）提及的系统**一一对应**，无遗漏、无多余。尤其跨系统需求需逐一核对。

**② 各系统改造功能与需求内容一致性**：每条改造功能须能回溯到需求内容中的具体条款，且描述准确（如本次「回自有资金/回融券卖出资金」的分配逻辑，不能简写成「取消开关」）。

**③ 测试范围边界确认**：明确各系统**需要测试**与**无需测试**的场景（如本次集中清算系统仅测「固定回自有」场景）。若需求未明确测试边界，须在纪要「业务关注点」或与业务方确认后补充。

**④ 业务确认清单（提交前向用户展示，逐项确认）**：

```
□ 改造范围是否完整（含所有涉及系统，无遗漏/多余）？
□ 各系统改造功能是否与需求内容一一对应、描述准确？
□ 测试范围边界是否明确（哪些系统测哪些场景）？
□ 跨系统联动关系（参数/逻辑）是否已说明？
□ 灰度上线、联测涉及系统是否已按平台最新状态填写？
```

> **执行要求**：提交评审 prepare 前，向用户展示上述确认清单；任一事项存在疑义或与业务方意图不符，**先与业务方确认再提交**，避免评审落库后返工。

> ⚡ **与 Step 3.5a 四检的分工（2026-12-08 明确）**：③④ 中第 1、5 项（改造范围完整性、联测涉及系统是否按平台最新状态）**可由检1 内容 diff 自动兜底**——平台原文若新增「涉及交易系统：A、B、C」这类行而本地未同步，检1 会逐行列出缺失。因此**先跑四检、再看本清单**：四检报「内容一致」时，第 1/5 项可视为已覆盖，只需人工确认业务侧第 2/3/4 项（改造功能准确性、测试边界、联动关系），避免二次人工核对。R2612080034 实证：平台当日新增「涉及交易系统：低延时、集中交易、顶点、华锐」，检1 精准报出该行缺失，并直接指引纪要第 8 项补顶点/华锐联测。

### Step 4：完成需求评审（单 prepare + 两段式/`--yes`/`--merge`）

**前置条件（幂等跳过）**：仅当状态为「讨论中」且当前用户可执行完成评审操作时才执行本步。若已处于「待拆分」（已评审），**直接跳过本步**，不调用 `review_requirement`，改走 Step 6 仅新增会议纪要。

> 🔗 **`--merge` 合并流程入口**：若由 Step 3c `--merge` 自动进入，本步跳过「等待用户指令」，直接执行 4a→4b→4c 连跑；若 4b prepare 返回 NEEDS_INPUT/缺字段，回退两段式等待用户单独确认。
>
> 🟢 **availableActions 未显示「完成评审」不阻塞 prepare（2026-10-12 R2610120035 实测沉淀）**：`query_requirement_flow` 返回的 `availableActions` **未显示「完成评审」按钮时不停止**——只要状态为「讨论中」且 Step 3.5 双检通过，直接执行 4b prepare 试提交，**prepare 成功即服务端准入校验通过**（R2610120035 实测：flow 未显示按钮，prepare 一次成功、提交 SUCCESS）；仅当 prepare 返回 NEEDS_INPUT/异常明确提示无权限时才停止并核查。

#### 4a. 构造评审参数

从 ba-to-dev MD 文档提取并构造 `review_requirement` 参数：

| 参数 | 取值规则 | 示例 |
|---|---|---|
| `demandId` | 需求编号（必填） | `R2608110032` |
| `subdivisionType` | 一级需求类型，默认 `普通业务功能`（缺陷修复类填 `缺陷`） | `普通业务功能` |
| `isService` | 是否营运需求：需求涉及**交易、账户、资金、清算** → `"1"`；其他 → `"0"` | `"1"` |
| `title` | 评审会议主题：`{需求名称}_{YYYYMMDD}`（今日日期） | `融资负债减免功能优化_20260821` |
| `reviewDeliveryTime` | 评审预计交付时间 `YYYY-MM-DD`：MD `预计上线日期` 按**月末日**处理（如 `2026年10月上线` → `2026-10-31`）再 **− 14 天** | `2026-10-17` |
| `mettingSummary` | 评审纪要正文（富文本 HTML）：截取 MD 中 `#### 评审纪要` 小节全量正文，Markdown → HTML 转换（`**加粗**` → `<strong>`） | `<p>2026年08月11日经与...</p>...` |
| `summaryType` | 纪要类型：`"2"` = 富文本（默认） | `"2"` |
| `reviewType` | 评审结果：默认 `评审通过`（不传时服务端默认选择评审通过，禁止猜测内部编码） | `评审通过` |
| `technologySystemRelated` | 是否交易技术系统相关：`"1"`/`"0"`（可选，按需求涉及系统判定） | `"1"` |
| `technologyReceiver` | 交易技术系统受理人（可选，按需求要素填写） | — |

> 💡 **prepare 返回的规范化编码值可直接用于提交（2026-09-16 实测）**：prepare 响应 `mcpContinuation.submitArguments.values` 中，服务端会把中文枚举值规范化为内部编码——`reviewType`「评审通过」→ `f54fbe2e327e4ee68d`、`subdivisionType`「普通业务功能」→ `15610859709344UP19`，并自动补 `importantDemand` 等默认字段。**提交时直接复用这些规范化值**（无需还原中文），R2609160070 评审实测一次成功。若 prepare 未返回某字段（如 `technologyReceiver` 未填），提交时也无需补。

**reviewDeliveryTime 计算规则**：
1. 从 MD 纪要末行提取 `预计上线日期：YYYY年MM月上线`（如 `2026年10月上线`）；
2. **「X月上线」按该月月末日处理**（如 `2026年10月上线` → 发布日 `2026-10-31`）；
3. 评审预计交付时间 = 月末日 **− 14 天**（如 `2026-10-31` − 14天 = `2026-10-17`）；
4. 若 MD 已写具体日期（如 `2026-10-16`），直接 − 14 天，勿再推周末。

**mettingSummary HTML 转换规则**：
- 截取 `#### 评审纪要` 到 `---` 分隔线或下一章节标题之间的全量正文；
- **整段 1 个 `<p>` + 行内 `<br>` 换行（2026-10-12 用户偏好两连纠偏固化）**：平台对 `<p>` 有段落间距，**逐行一个 `<p>` / 标题与本行内容各一段均观感「换行过多」**（合并同行方案亦被否）——正确做法=**全部内容合并进 1 个 `<p>`，行与行之间用 `<br>` 换行**（如 `<p>2026年09月28日经吴进与…评审通过<br><br>1. <strong>需求补充说明</strong>：<br>&nbsp;&nbsp;&nbsp;无<br>…</p>`）；严禁每行一个 `<p>`；严禁把 `标题：内容` 塞进同一行（平台会把标题与内容挤在同一行）；**首行（沟通时间与人员）后空一行（`<br><br>`）与下方内容分隔（2026-10-28 用户偏好固化）**，观感更清晰；
- **缩进用 `&nbsp;`（半角空格）精确对齐 MD 首字（P0，对齐基准=本地 MD 评审纪要小节）**：⚠️ `&emsp;` 全角（占 2 半角宽）比 MD 缩进宽 1 字符位、导致错位，**禁用**。对齐规则——**内容行** 3 个 `&nbsp;&nbsp;&nbsp;`（对齐标题首字，如「无」对齐「需」）；**`(1)` 子条目行** 3 个 `&nbsp;&nbsp;&nbsp;`（对齐 `3.` 标题首字）；**`①`/`②` 行** 7 个 `&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`（对齐 `(1)` 后文字首字，如「①」对齐「集」）；**首行按 MD 原样**（通常无缩进）；
- `**加粗**` → `<strong>`；末行 `预计上线日期：YYYY年MM月上线` 是纪要正文的一部分，**严禁遗漏**；
- **一键转换脚本（P1-5，2026-10-14 新增；2026-11-23 增强「前端界面自动补功能号」）**：优先用 `scripts/md_to_review_html.py <需求MD路径>` 自动截取 `#### 评审纪要` 小节生成 HTML（内部实现与本规则完全一致：整段 `<p>`+`<br>`、首行后空一行 `<br><br>`、`**加粗**`→`<strong>`、内容行 3 个 `&nbsp;` / `(N)` 行 3 个 / `①` 行 7 个、禁 `&emsp;`、末尾含 `预计上线日期` 行，脚本自带小节缺失/缺预计上线日期 exit 1 自检），将 stdout HTML 填入 mettingSummary；仅当脚本不可用时才按本规则手拼。**前端界面行自动补全功能号**：脚本扫描全文 `功能号[:：]?[（(]?\d{5,6}` 提取候选——候选**唯一**时自动在「前端界面」小节的「菜单」行后补 `（功能号 XXXXXX）`（消除 MD 前端界面行漏写功能号导致的手工补全不一致），候选 >1 时在 stderr 提示人工核对、**不自动补不臆断**。

**mettingSummary 完整 HTML 模板**（严格按此结构拼装，末尾必须含 `预计上线日期` 行）：

```html
<p>YYYY年MM月DD日经吴进与<strong>部门A</strong>人员A和<strong>部门B</strong>人员B沟通评审通过<br><br>1. <strong>需求补充说明</strong>：<br>&nbsp;&nbsp;&nbsp;无<br>2. <strong>改造范围</strong>：<br>&nbsp;&nbsp;&nbsp;系统A，系统B<br>3. <strong>各系统改造功能</strong>：<br>&nbsp;&nbsp;&nbsp;(1) 系统A：<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;① 功能点一。<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;② 功能点二。<br>4. <strong>前端界面</strong>：<br>&nbsp;&nbsp;&nbsp;无<br>5. <strong>接口交互</strong>：<br>&nbsp;&nbsp;&nbsp;无<br>6. <strong>业务参数</strong>：<br>&nbsp;&nbsp;&nbsp;无<br>7. <strong>灰度上线关注</strong>：<br>&nbsp;&nbsp;&nbsp;否<br>&nbsp;&nbsp;&nbsp;具体以后续实际开发评估为准。<br>8. <strong>联测涉及系统</strong>：<br>&nbsp;&nbsp;&nbsp;系统C<br>9. <strong>业务关注点</strong>：<br>&nbsp;&nbsp;&nbsp;(1) 关注点一。<br>预计上线日期：计划 YYYY年MM月</p>
```

> ✅ **自检清单**：构造完 mettingSummary 后检查——① 首行含沟通时间与人员；② 含 1~9 全部条目；③ **末尾含 `预计上线日期：...` 行**（与 MD 纪要末行一致）；④ 整段 `<p>` + `<br>` 换行（无逐行 `<p>`）；⑤ 缩进 `&nbsp;` 精确对齐 MD（内容行 3 个 / `①` 行 7 个，禁 `&emsp;`）。任一项缺失即补全后再进入 4b prepare。

#### 4b. Prepare + Submit（脚本一步取摘要+令牌+落库）

> 🚀 **首选 `--md` 一键组参（2026-12-15 P1，R2612150052 落地）**：参数直接从 ba-to-dev MD 生成，**不再需要**「跑 `md_to_review_html.py` → 写临时 py 脚本转 JSON → 读文件传参」三段式（省 1 次临时脚本 + 1 次文件读写 + shell 转义风险）：
>
> ```bash
> # 连跑/--yes/--merge（推荐）：组参 + prepare + 提交 + 回写 front matter 一条命令
> python <skill>/scripts/kjptai_prepare.py --tool review_requirement \
>   --md "<需求MD路径>" --submit --sync-md
>
> # 口径不一致（检4 报 A/B 两案）时：一次定案，不再追问第二轮（仅完成评审场景）
> python <skill>/scripts/kjptai_prepare.py --tool review_requirement \
>   --md "<需求MD路径>" --wishdate md --submit --sync-md      # 或 --wishdate platform
>
> # 仅新增会议纪要：不写 reviewDeliveryTime，无需 --wishdate 定案
> python <skill>/scripts/kjptai_prepare.py --tool add_requirement_review_minutes \
>   --md "<需求MD路径>" --submit
>
> # 两段式：先只 prepare 看摘要，用户确认后再 --submit-cached --tool review_requirement
> python <skill>/scripts/kjptai_prepare.py --tool review_requirement --md "<需求MD路径>"
> ```
>
> 脚本自动生成并打印 `demandId` / `title`（`{MD一级标题}_{YYYYMMDD}`）/ `isService`（交易·账户·资金·清算关键词判定）/ `reviewDeliveryTime`（`review_caliber` 口径裁决）/ `mettingSummary`（字符数）与「口径裁决」小节；`--args` 可作字段覆盖（如 `--args '{"subdivisionType":"缺陷"}'`）。

**手工组参兜底路径**（`--md` 不可用时）：将 Step 4a 全参数构造为 JSON，**当 `mettingSummary` 含长 HTML 时先写入临时文件避免 shell 转义问题**（R2611050089 实测：内联 JSON 中 `<br>`/`<p>`/`&nbsp;` 与 shell 引号冲突，需两次尝试才成功）：

```bash
# ① 写 args 到临时文件（避免 shell 转义长 HTML，mettingSummary 可达 3KB+）
cat > /tmp/review_args.json << 'ENDJSON'
{"demandId":"R26xxxxxxx","subdivisionType":"普通业务功能","isService":"1","title":"需求名称_20260821","reviewDeliveryTime":"2026-09-04","mettingSummary":"<p>...</p>","summaryType":"2","reviewType":"评审通过"}
ENDJSON

# ②a 连跑/--yes/--merge 模式（推荐）：prepare + auto-submit 一步完成，跳过 4c
/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \
  /Users/wujin/.chat/skills/gtht-accept-review/scripts/kjptai_prepare.py \
  --tool review_requirement --args "$(cat /tmp/review_args.json)" --submit

# ②b 两段式：仅 prepare，展示摘要等待用户确认后进入 4c
/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \
  /Users/wujin/.chat/skills/gtht-accept-review/scripts/kjptai_prepare.py \
  --tool review_requirement --args "$(cat /tmp/review_args.json)"
```

> ⚡ **连跑模式优先用 `--submit`（2026-11-09 R2611050089 实测沉淀）**：受理+评审连跑时，评审步骤复用受理阶段用户确认（无需二次确认），**直接用 `--submit` 一步完成 prepare+submit**。`--submit` 模式自动以 `serverSubmitArgs.values`（服务端规范化值）为权威提交，杜绝手动构造 `values` 漏字段（如 `importantDemand`/`wordCount`）导致 "Confirmed values changed; prepare again" 失败重试。R2611050089 实测：MCP 工具通道手动提交评审因漏 `importantDemand`/`wordCount` 首提失败，改用 `--submit` 一次成功。

> 💡 **枚举值规范化（2026-11-01 实测）**：`reviewType=评审通过` / `subdivisionType` 等枚举字段，服务端 prepare 时会规范化为 UUID 码（`reviewType` → `f54fbe2e…`）。`--submit` 模式已自动处理；若两段式手动提交（4c），**必须从 `/tmp` 文件 `serverSubmitArgs.values` 完整展开所有字段**（含 `importantDemand`/`wordCount` 等服务端补字段），禁止手动挑选子集。

脚本打印评审摘要（含评审结果、一级需求类型、是否营运需求、预计交付时间、纪要正文预览）并写入令牌文件。向用户展示：
- **默认两段式**：等待对话明确确认后进入 4c；
- **`--yes`/`--merge`/连跑模式**：**用 `--submit` 一步完成**（prepare + auto-submit），脚本输出 `SUCCESS` 即评审落库成功（讨论中→待拆分），**跳过 4c**；
- 若 prepare 返回 NEEDS_INPUT/缺字段，回退两段式等待用户单独确认。

> ⚠️ **参数完整性校验**：服务端会一次性返回所有缺失字段和条件必填项。若 prepare 返回缺失字段提示，补充后重新 prepare（脚本重写 `/tmp` 文件）。

#### 4c. 携带令牌提交（落库，仅两段式需要；`--submit` 模式跳过本步）

> ⏭️ **若 4b 已用 `--submit` 一步完成 prepare+submit 且返回 SUCCESS，则跳过本步**——评审已落库（讨论中→待拆分），直接进入 Step 5 或全流程连跑后续。

仅当 4b 为 prepare-only（两段式确认后）时执行本步。

> ⚡ **令牌复用一步提交（2026-12-15 P2 优化，两段式首选）**：4b prepare 已把 `confirmationToken`/`serverSubmitArgs.values`/`sessionId`/`requestId` 全套落盘到 `/tmp/kjptai_confirm_params.json`（并留一份按工具快照 `/tmp/kjptai_confirm_params.<tool>.json`），用户确认后**直接复用提交、不再 prepare**——命令：`python kjptai_prepare.py --submit-cached --tool review_requirement`（**推荐带 `--tool`**：受理+评审连跑时读评审自己的快照，不会误用受理环节的令牌；不带则读通用文件）。脚本读取缓存、以服务端规范化 values 为权威合并全字段，一次提交落库，省去「re-prepare」的 1 次 HTTP 往返且 **requestId 保持稳定**（重试语义清晰）。缓存缺失/字段不全时脚本明确报错（并打印实际读取的缓存路径）提示回退 prepare-only 流程，不会静默失败。

**兜底方式**（`--submit-cached` 不可用时）：① 重新运行 `kjptai_prepare.py --submit`（re-prepare + auto-submit）；② 或通过 MCP 工具提交，但**必须从 `/tmp/kjptai_confirm_params.json` 的 `serverSubmitArgs.values` 完整展开所有字段**（含 `importantDemand`/`wordCount` 等服务端补字段，禁止手动挑选子集），附加 `confirmationToken` + `expectedUpdateTime` + `requestId` + `confirmed=true` + `_meta.sessionId`。评审通过（讨论中→待拆分）。

> ⛔ **R2611050089 教训**：通过 MCP 工具通道手动提交 `review_requirement` 时，仅传了 `subdivisionType`/`isService`/`title`/`reviewDeliveryTime`/`summaryType`/`reviewType`/`mettingSummary` 七个字段，**漏传 `importantDemand`/`wordCount`** → 服务端报 "Confirmed values changed; prepare again" 首提失败。根因：`serverSubmitArgs.values` 含 9+ 字段，手动构造易遗漏。**修复**：改用 `--submit` 一步模式，脚本自动合并 `serverSubmitArgs.values` 全字段，一次成功。

> ⛔ 若用户拒绝确认（两段式），则本次评审不落库，可重新 prepare。

### Step 5：验证评审完成（条件验证，P1-4 优化 2026-09-15）

- **提交响应即信任（默认，省 1 次往返）**：受理/评审 submit 返回 **SUCCESS/「请求成功」/「评审已完成」** 即视为落库成功，**默认不调用** `query_requirement_flow` 验证（服务端提交成功必有状态流转，多次实测无失败先例）；落库结果以平台为准，后续如需复核可手动查询。
- **仅异常时验证（条件触发）**：仅在提交响应**异常/非 SUCCESS**（如报「需求状态或内容已变化」、超时、网络错误）时，才调用 `query_requirement_flow` 核查真实状态并决定是否重试（重试复用原 requestId）。
- **`--yes` 模式**：与默认一致（信任提交成功响应），行为无差异。

> ⏭️ 若 Step 2 分派时即已处于「待拆分」（跳过了 Step 3/4），本步验证可省略，直接进入 Step 6。

### Step 6：仅新增会议纪要（已受理+已评审的兜底动作）

**适用场景**：
1. 需求已完成评审（状态=待拆分），本次**不再受理、不再评审**，仅需补充/更新评审会议纪要；
2. 用户明确指定「仅新增会议纪要」或「重新提交评审纪要」（**新增一条，不覆盖旧纪要**，脚本 prepare/提交两处均输出该提示，旧版纪要仍并存）；
3. **当前用户为需求「共同受理人」**（Step 1 判定，**无论需求状态如何**，仅补纪要、不推进状态）。

> ⚡ **补纪要默认自动提交（P0-1，2026-09-15）**：本步所有场景（含共同受理人）均走 `add_requirement_review_minutes`，该操作**不推进状态、风险极低**，prepare 展示摘要后**默认直接提交**（等价 `--yes`），**无需等待用户对话确认**（当前最大耗时点=等待确认的交互轮次）；仅用户显式要求「先看摘要再确认」时才两段式；提交前/后脚本均输出「**新增一条纪要、非覆盖旧纪要**」提示（`--submit` / `--submit-cached` 全覆盖，提交 SUCCESS 后再次提醒），汇报时须一并告知用户（2026-12-28 P2）。补纪要不写 `reviewDeliveryTime`，**无需做检4 A/B 口径定案**（2026-12-31 P2，见 Step 3.5a）。

调用 `mcp__kjptai__add_requirement_review_minutes`（单 prepare + 默认自动提交，**不推进需求状态**）：

| 参数 | 取值规则 | 示例 |
|---|---|---|
| `demandId` | 需求编号（必填） | `R2608130111` |
| `title` | 会议主题；不传默认「需求标题+评审会+当前日期」 | `东方资管融资融券个性化账单需求_20260821` |
| `reviewType` | 评审结果中文名称（按平台字典，禁止猜测编码） | `评审通过` |
| `summaryType` | 纪要类型：`"2"`=富文本（默认） | `"2"` |
| `mettingSummary` | 评审纪要正文（富文本 HTML，Markdown → HTML 转换，规则同 Step 4a） | `<p>...</p>` |

#### 6a. Prepare（脚本一步取摘要+令牌）

运行 `kjptai_prepare.py --tool add_requirement_review_minutes --args '<参数 JSON>'`，打印摘要并写令牌文件。

> 🚀 **推荐 `--md` 一键组参 + 自动提交（2026-12-15 P1）**：`kjptai_prepare.py --tool add_requirement_review_minutes --md "<需求MD路径>" --submit` 直接由 MD 生成 `demandId`/`title`/`reviewType`/`summaryType`/`mettingSummary` 并一步落库（补纪要不推进状态，故默认自动提交）；纪要内容取 MD 当前内容，不依赖起草记忆。

> ⚡ **默认自动提交（P0-1）**：prepare 提取令牌后**直接进入 6b 提交**，不等待用户对话确认（补纪要不推进状态、风险极低）；仅当用户显式要求「先给我看摘要再确认」时才暂停等待确认。提交后向用户展示摘要与纪要 ID 即可。

> ⚠️ **与 `review_requirement` 的区别**：`review_requirement` =「完成评审」按钮（讨论中→待拆分，含评审表单）；`add_requirement_review_minutes` = 单独新增一条会议纪要（**状态不变**，适用于已评审完成后的纪要补充/更新）。两者纪要正文（mettingSummary）构造规则一致；**重提纪要属新增而非覆盖旧版**，新旧并存。
>
> ⚠️ **新增而非覆盖（2026-12-28 P2 落地，来源 R2612240467 优化点）**：`kjptai_prepare.py` 在补纪要场景的 prepare 摘要（`--submit` / `--submit-cached` 两条路径）与提交 SUCCESS 结果处均输出醒目提示——**该操作为「新增一条会议纪要」，不会覆盖平台已有旧版纪要**；若用户是「重新提交/更新优化后的评审纪要」，新旧纪要将在平台并存，须在汇报「风险/提醒」中明确告知，避免误以为旧纪要已被替换。会议主题 `title`（默认 `{MD一级标题}_{YYYYMMDD}`）可作新旧区分标记。

#### 6b. 携带令牌提交（落库）

读取 `/tmp/kjptai_confirm_params.json`，调用 `add_requirement_review_minutes` 携带令牌 + `args` 全字段落库，新增会议纪要成功。

#### 6c. 验证（条件触发，P1-4）

提交返回 SUCCESS 即信任落库成功，**默认不验证**；仅当提交响应异常/非 SUCCESS 时才调用 `query_requirement` 或 `query_requirement_flow` 确认纪要是否新增（需求状态保持待拆分不变）。

---

## 📐 业务规则（强制）

1. **先受理后评审**：必须先受理需求（待受理→讨论中），受理成功后才能完成评审（讨论中→待拆分）；不可跳过受理直接评审；
2. **受理+评审连跑（默认，一次确认）/ `--yes` 预授权 / 补纪要默认自动提交**：需求处于「待受理」时，受理（`accept_requirement`）+ 评审（`review_requirement`）**默认一次确认连跑**（2026-10-08 用户偏好固化，等价 `--merge`——受理 prepare 展示摘要时说明「确认后将自动继续完成评审」，用户确认后受理提交 → 自动评审 prepare+提交，不再二次询问）；用户明确「仅受理」时退化为单步受理两段式；需求已受理（讨论中）时仅评审、按常规一次确认；命令显式 `--yes`/`--auto` 时跳过确认自动提交（落库参数完全一致）；**补纪要（`add_requirement_review_minutes`）默认自动提交**（仅新增纪要、不推进状态、风险极低，prepare 后直接提交，无需等待确认）；
3. **单 prepare 原则**：prepare 只调 `kjptai_prepare.py` HTTP 直连一次（摘要+令牌同源），禁止再在对话内用 MCP 工具重复 prepare；
4. **提交必须携带全部业务字段**：`confirmed=true` 提交须原样展开 `/tmp` 文件 `args` 中全部业务字段 + 令牌字段，仅传 `demandId`+令牌会被当新 prepare 拒绝；
5. **令牌时效（服务端机制）**：任何一次成功写库都会使需求 `updateTime` 前移，旧令牌失效。受理与评审各自独立 prepare + 提交；提交必须使用**最近一次** prepare 的令牌及该次响应的 sessionId；
6. **requestId 唯一性**：提交时用 UUID 生成唯一幂等键；同一次提交超时重试必须复用原 requestId，不能重新生成；
7. **subdivisionType 默认值**：`普通业务功能`；缺陷修复类需求填 `缺陷`；
8. **isService 判定**：需求涉及交易、账户、资金、清算相关业务 → `"1"`；其他 → `"0"`。用户未明确指定时，按需求涉及系统判定（集中交易/低延时/清算 → `"1"`）；
9. **title 格式**：`{需求名称}_{YYYYMMDD}`，日期取今日（评审日期）；
10. **reviewDeliveryTime**：从 MD 评审纪要 `预计上线日期` 提取，按**月末日**处理再 − 14 天（如 `2026年10月上线` → `2026-10-31` − 14 = `2026-10-17`）；
11. **mettingSummary**：MD 评审纪要正文全量（含预计上线日期行），Markdown → HTML 转换；
12. **幂等分派（核心铁律）**：每次执行前必须 `query_requirement_flow` 读取真实状态，按状态分派——**已受理（讨论中/待拆分）跳过受理**、**已评审（待拆分）跳过评审**、**已评审仅新增会议纪要**（add_requirement_review_minutes）。严禁对已受理需求重复 `accept_requirement`、对已评审需求重复 `review_requirement`；
13. **单次单需求**：一次只处理一个需求；
14. **ToolSearch 懒加载**：默认信任已知 `mcp__kjptai__*` 工具名直接调用；仅当返回参数校验失败再 `ToolSearch` 刷新 schema；
15. **本地同步收敛**：受理/评审落库并提交成功后（默认模式含 Step 5 验证，`--yes` 模式跳过 Step 5 但落库已成功），**单次**更新本地 MD 文档 `status`/`平台状态` 字段 + 写 memory（避免多次 Edit）。**已自动化**：`kjptai_prepare.py --md … --sync-md` 落库成功后一次性回写 `status`（受理→讨论中 / 评审→待拆分）、`updated`、`review_delivery_time`、`plan_month`（幂等、值未变不写盘；只改 front matter，不碰正文），禁止再手工多次 Edit front matter；`--sync-md` 不可用时回退手工单次 Edit；口径留痕也可单独用 `md_preflight.py --sync-caliber md|platform`；
16. **令牌提取方式（实测结论，2026-08-28 校正）**：`accept_requirement` / `review_requirement` 的 prepare 经 MCP 工具通道**不直出 `confirmationToken`**（工具渲染层只显示文本摘要，令牌藏在 `structuredContent.data` 不可见；与 `start_technical_evaluation` 同现象）。提交前**必须**按「单 prepare 原则」章节用 `kjptai_prepare.py` HTTP 直连提取令牌，不得改为工具通道 prepare（否则丢令牌、提交失败）；令牌不落盘、仅本机会话参数文件供提交复用。
17. **执行后优化点输出（每次执行必做，对齐 ba-to-dev 规则 16）**：每次实际执行 `/gtht-accept-review` 完成受理/评审/补纪要后，在最终回复中**必须新增「🔧 本技能优化点」小节**，主动输出本次执行暴露的优化点，持续驱动技能迭代。输出采用四段式模板：
    - **① 执行摘要**：本次执行总耗时、执行的写操作（受理/评审/补纪要）与状态流转（如 讨论中→待拆分）；
    - **② 优化点清单**：以表格 `# | 类别 | 优化点 | 影响 | 优先级 | 状态` 输出，类别覆盖——**性能**（prepare/令牌提取/MCP 往返/状态查询耗时，如单 prepare 省往返、`--yes` 省确认与验证、ToolSearch 缓存）、**准确性**（纪要要素完整性、令牌时效、字段编码转换、requestId 复用、Step 3.5 双检）、**流程**（幂等分派、本地同步收敛、单次单需求）；**仅输出「待落地」优化点**（已落地的不再重复提示）；
    - **③ 优先级定义**：`P0`=本次即可落地、收益显著；`P1`=需工程化改造；`P2`=体验/流程优化；
    - **④ 状态标注**：`已落地`=本次已采用；`待落地`=已提出待实施。**「已落地」的优化点不进入清单展示**（已生效，无需再提示），仅保留「待落地」项；
    - 优化点须**基于本次实际执行情况**输出，避免空泛套话；若本次执行已足够高效，如实标注「本次执行高效，无显著优化点」；
> 💡 **环节完成汇报固定四段式（P2-5，2026-10-14 新增）**：与最终「🔧 本技能优化点」输出并行，**每个环节完成时**（受理成功/评审提交成功/补纪要成功）的即时汇报固定四段式——① **已完成**：写操作与状态流转一句话（如「受理成功：待受理→讨论中」）；② **下一步**：自动执行的后续动作（如「即将自动完成评审」）；③ **需确认项**：等待用户确认的内容（如「确认后自动继续完成拆分及技术评估」）；④ **风险/提醒**（可选）：令牌时效/排期/跨技能移交等提醒；**补纪要成功时必须提示「新增一条纪要、旧版纪要仍并存、未覆盖」，并给出本次会议主题便于区分新旧**。各环节汇报 ≤4 行，杜绝长篇复述。
18. **默认取最新 MD 填写会议纪要（2026-09-15 实测沉淀）**：用户要求「完成评审/填写会议纪要/补纪要」且**未显式指定文件**时，**默认**读取需求分析目录（`/Volumes/Macintosh HD_Data/obsidian/100_Projects/需求分析/`）下对应需求编号**最新**的 ba-to-dev MD 文档（多份同编号文档按 Front Matter `updated` 或文件名日期取最新），以该文档 `#### 评审纪要` 小节**全量正文**作为 `mettingSummary` 来源，**无需再向用户确认文件路径或内容来源**；仅当最新 MD 缺失、用户明确指定其他版本、或 Step 3.5a 检测到平台内容严重漂移且用户选择刷新时才变更来源。R2609110107 实测：需求已处于「开发中」无法 `review_requirement`，改用 `add_requirement_review_minutes` 仅补纪要，纪要内容默认取最新 MD（含集中交易系统公募银保节点 XA 配置改造项），一次落库成功。
19. **共同受理人仅补纪要（2026-09-15 沉淀）**：执行前从 `query_requirement_flow`（或 `query_requirement`）返回中读取受理人信息（`receiver`/`coReceiver` 等字段，以实际返回为准）；若**当前用户（吴进-125360）为需求「共同受理人」**（`coReceiver` 含吴进），则**无论需求状态如何**（待受理/讨论中/待拆分/开发中等），**跳过受理（`accept_requirement`）与评审（`review_requirement`）**，直接调用 `add_requirement_review_minutes` **仅新增会议纪要**（不推进状态）；纪要来源**读取用户本地修改后的 md 文件**（优先用户显式指定文件，否则取需求分析目录下同编号 MD 中用户最近编辑的一份，识别规则见模式 A），**不按平台内容构造**。R2609110107 实测：需求 receiver=盛浅雨-126468、用户为共同受理人且需求已「开发中」，仅补纪要成功（纪要 ID 2019054）。MD Front Matter 的 `co_receiver` 字段（ba-to-dev 规则 13 有则必填，2026-09-15 起强制落盘）可辅助预判与定位「用户本地修改版」，但**判定一律以平台实时 `coReceiver` 为准**（本地可能过期）。
20. **提交失败恢复路径（对齐 gtht-story-split 规则 10，2026-10-08 落地）**：正式提交被拒（如「Confirmed values changed; prepare again」/ NEEDS_CONFIRMATION）时，恢复策略优先**提取服务端最新返回的 `submitArguments.requestId` 与 `confirmationToken` 原样复用**（服务端已刷新校验数据，旧令牌/旧 requestId 复用会被拒——R2609170062 评审首提曾用旧令牌被拒，重 prepare 成功）；若服务端错误响应**不含**可用 `submitArguments`（无新令牌可提取），再回退「查最新 flow → 重新 prepare → 携带新令牌提交」；同一次提交超时重试仍复用原 requestId（服务端 retryRule=Reuse the same requestId）。
21. **`--submit` 一步模式优先原则（2026-11-09 R2611050089 实测沉淀）**：
    - **核心规则**：`accept_requirement` / `review_requirement` / `add_requirement_review_minutes` 的提交，**优先使用 `kjptai_prepare.py --submit` 一步模式**（prepare + auto-submit 同一进程完成），而非「prepare-only → 读 `/tmp` 文件 → MCP 工具通道手动构造 `values` 提交」。
    - **根因**：MCP 工具通道手动提交时，`review_requirement` 的 `serverSubmitArgs.values` 含 9+ 字段（`subdivisionType`/`isService`/`title`/`reviewDeliveryTime`/`summaryType`/`reviewType`/`mettingSummary`/`importantDemand`/`wordCount`），Agent 手动构造易遗漏服务端补字段（如 `importantDemand`/`wordCount`），导致 "Confirmed values changed; prepare again" 首提失败、需重 prepare 多花 1 轮往返。`--submit` 模式自动合并 `serverSubmitArgs.values` 全字段，零遗漏。
    - **适用场景**：
      - **连跑/`--yes`/`--merge` 模式**：评审步骤复用受理确认，**直接用 `--submit`**（省 4c 单独提交往返）；
      - **两段式**：4b prepare-only 展示摘要 → 用户确认 → 4c **首选 `kjptai_prepare.py --submit-cached`**（复用首轮令牌/values 直接提交，不重复 prepare、requestId 稳定；2026-12-15 P2）；缓存不可用时回退 re-prepare `--submit` 或 MCP 工具提交（须完整展开 `serverSubmitArgs.values`）；
      - **受理（`accept_requirement`）**：仅需 `demandId` + 令牌，MCP 工具提交较稳定（R2611050089 实测一次成功），`--submit` 同样可用但不强制。
    - **长 HTML 传参**：`mettingSummary` 含 3KB+ HTML 时，**先写 args 到 `/tmp/review_args.json` 再 `--args "$(cat /tmp/review_args.json)"`**，避免 shell 内联转义错误（`<br>`/`<p>`/`&nbsp;` 与 shell 引号冲突）。
22. **评审纪要素以 MD 实时内容为准，严禁依赖起草时记忆（P1，2026-11-12 R2611110028 实测沉淀）**：评审纪要的「研发人员」「预计上线日期」等要素，**一律以 `scripts/md_to_review_html.py` 本轮实时读取的 MD 当前内容为准**，**严禁**依赖 ba-to-dev 起草/落盘阶段的记忆值——用户可能在会话期间或落盘后修订 MD。本需求实测：起草时记忆为「技术研发部 **×××** / 预计 **2027年1月**上线」，但文档实际已被用户修订为「技术研发部 **张醒** / 预计 **2026年12月**上线」，脚本实时读取方向正确。执行要点：① **必先**运行 `md_to_review_html.py <MD 路径>` 输出实时 HTML 纪要，以其为唯一事实来源提取研发人员、预计上线日期，并主动与起草记忆比对，识别文档是否被用户修订；② 若脚本输出与起草记忆不符（×××→真实研发人员、上线日期变更等），**以脚本实时读取的 MD 为准直接采用**，无需返回文档重新肉眼核对或质疑脚本（脚本方向正确）；③ 据此同步刷新 `reviewDeliveryTime`（取脚本实时「预计上线日期」月末 − 14 天），保证评审落库与文档当前内容一致。

---

## 💬 对话交互示例

| 用户口令 | 技能处理动作 |
|---|---|
| 「**受理 R2608110032 并完成评审**」 | 查 flow → 按状态分派：待受理→**默认一次确认连跑受理+评审**（等价 `--merge`，2026-10-08 起默认）；讨论中→仅评审（一次确认）；待拆分→仅加纪要（自动提交）→ Step 5 验证 |
| 「**受理 R2608110032 并完成评审 --yes**」 | 同上，但 prepare 后自动提交，跳过全部对话确认（落库参数一致） |
| 「**受理 R2608110032 并完成评审 --merge**」 | 与默认行为一致（2026-10-08 起不再要求显式携带）：待受理时**仅 1 次确认**完成受理+评审连跑 |
| 「**受理需求**」 | 查最新 ba-to-dev MD → 提取需求编号 → 查 flow → **待受理时默认一次确认连跑受理+评审**（2026-10-08 起默认，等价 `--merge`）；已受理则跳过受理，按状态继续评审或仅加纪要 |
| 「**完成评审**」 | 默认取最新 ba-to-dev MD（需求分析目录下同编号最新文档）→ 提取编号/纪要/上线日期 → 查 flow → **待受理时按默认连跑一次确认完成受理+评审**（2026-10-08 起默认）；已评审则跳过评审，仅新增会议纪要 |
| 「**R2608110032 受理评审**」 | 从需求编号进入全流程（幂等分派） |
| 「**仅新增会议纪要 / 补个纪要**」 | 查 flow → 确认已评审（待拆分）→ 直接 `add_requirement_review_minutes`（prepare 后**默认自动提交**，状态不变） |
| 「**补纪要 R26xxxxxxx**」（共同受理人是我的） | 查 flow → **共同受理人判定**：当前用户为共同受理人 → **跳过受理+评审**，直接 `add_requirement_review_minutes`（读取**用户本地修改后的 MD** 作为纪要来源，prepare 后**默认自动提交**），状态不变 |

---

## 🚨 注意事项

- **端点必须为 `kjptai/api/mcp`**（需求平台，X-Platform-Id `kjpt_prod_...`）；指向 `devopsai/api/mcp` 时只有 5 个流水线工具，需求工具不可用；
- 改 `mcp.json` 后需**重启/新建会话**并重新信任 kjptai 连接器；
- **ToolSearch 懒加载**：默认信任已知工具名；参数校验失败再刷新；
- **幂等分派是硬约束**：执行任何写操作前必须先 `query_requirement_flow` 读取真实状态；已受理（讨论中/待拆分）不得再 `accept_requirement`，已评审（待拆分）不得再 `review_requirement`，仅用 `add_requirement_review_minutes` 补纪要；
- 本技能为**纯 MCP**，不依赖任何脚本/API/浏览器兜底（令牌提取用 `kjptai_prepare.py` HTTP 直连属 prepare 一环）；kjptai MCP 工具不可用时提示检查连接器，不尝试用网页绕过；
- **三个写操作的分工**：`accept_requirement`=受理（待受理→讨论中）；`review_requirement`=完成评审（讨论中→待拆分，含评审表单与纪要）；`add_requirement_review_minutes`=仅新增会议纪要（状态不变，供已评审需求补纪要）；
- **与 `gtht-review-submit` 的区别**：`gtht-review-submit` 通过 REST API `saveDemandReviewInfo` 新增评审纪要（不改变需求状态）；本技能优先用 MCP `review_requirement` 完成「完成评审」按钮操作（讨论中→待拆分，同时含评审表单数据），已评审完成的场景用 MCP `add_requirement_review_minutes` 补纪要，无需再依赖 REST 通道。
- **共同受理人场景**：当需求「共同受理人」包含当前用户（吴进-125360）时，技能**只做「新增会议纪要」一件事**——不执行受理、不执行评审，无论需求处于何种状态（待受理/讨论中/待拆分/开发中等）；纪要内容以**用户本地修改后的 md 文件**为准（优先用户显式指定，否则取用户最近编辑的一份）。
- **纪要要素取实时 MD（2026-11-12 新增）**：评审纪要的人员/上线日期等要素一律以 `md_to_review_html.py` 实时读取的 MD 当前内容为准，**不依赖起草时记忆**——用户可能在会话中修订文档（实测：起草记忆 ×××/2027年1月 vs 实时 张醒/2026年12月），脚本实时读取方向正确，直接采用无需复核。
