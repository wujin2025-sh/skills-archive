---
name: 接口查询
description: '接口配置查询（fwzl-mcp 优先）。通过服务治理 MCP（fwzl-mcp，端点 sg.gtht.com.cn）按功能号/接口名/关键字查询接口契约：存在性、基本信息（功能号/名称/所属系统/负责人）、出入参明细（IN/OT/HD）、调用链（上下游）。fwzl-mcp 未命中或不可用（401/403/网关不可达）时才回退到本地脚本兜底。

  触发词：接口查询、查询接口、低延时接口查询、interface-query、7300780、7300780接口、interfaceManage、文件接口、功能号、接口号、接口字段、服务治理接口、fwzl。'
agent_created: true
disable: false
---

# 接口查询 (fwzl-mcp 优先 · Service-Governance-First)

查询指定**功能号 / 接口号 / 关键字**的接口契约与字段明细，输出 Markdown 表格。

---

## 0. 查询策略（重要）

**默认首选服务治理 MCP（`fwzl-mcp`），无浏览器、无登录态、返回结构化 JSON。**
`fwzl-mcp` 端点为 `https://sg.gtht.com.cn/api/v1/mcp/byApplication/fwzlMcpServer/mcp`，
正是服务治理平台的 MCP 网关，直接替代原先 Playwright 浏览器自动化查询（更轻、更快、字段粒度更细）。

| 层级 | 数据源 | 说明 | 何时使用 |
| --- | --- | --- | --- |
| **M（主）** | `fwzl-mcp`（服务治理 MCP） | 服务治理平台网关，按功能号/关键字查契约 | **默认首选** |
| **F（兜底）** | 本地脚本 `interface_query.py` | 本地 SQLite 库 + 服务治理平台 Playwright 自动化 | 仅当 fwzl-mcp **不可用/未命中** |

> 🔻 **处置规则**：
> - 本技能执行时，**优先直接调用 `mcp__fwzl-mcp__*` 工具**，不要先起浏览器。
> - 若 fwzl-mcp 调用报 **401/403**（鉴权失败）、网关不可达、或工具未加载，
>   才回退到 **F 兜底**（本地脚本 `interface_query.py`，见 §4）。
> - 两者都查不到时，如实向用户汇报「服务治理 MCP 与本地兜底均未命中」结论，
>   并在「需求补充说明」标注，不进接口缺失审计。

### 0.1 前置体检（每次接口核对前必做，1 次调用）

```text
execute → search({ namespace: "fwzl-mcp", limit: 1 })
  ├─ items.length > 0  → 主路径可用，正常查
  └─ items.length === 0 → 见下方「掉线处置」
```

**掉线处置（严格按序，禁止直接降级了事）**：

| 步 | 动作 | 说明 |
| :-: | :--- | :--- |
| 1 | 再探一次 | 客户端重连有延迟，隔一轮工具调用再探常已恢复 |
| 2 | 仍为 0 → **明确告知用户**「fwzl-mcp 未加载（客户端未注册工具），需 AI 能力中心刷新或重启 AILink」 | 不得静默降级，用户有权知道本轮结论是弱证据 |
| 3 | 用户选择继续 → 用 §4.1 批量兜底一条命令核完全部号 | 文档必须标「本地接口知识库」，**禁标「fwzl-mcp 🟢」** |
| 4 | 在文档待确认事项留痕「本轮 fwzl 不可用，来源=本地库」 | 供下一轮复核 |

> ⚠️ **禁用 curl 探测判定可用性**（2026-12-03 教训）：裸 `curl` 直连该端点必然返回
> **401**，因为企业 SSO 由 AILink 客户端自动注入，curl 不带 session。曾据此误判
> 「fwzl 缺 headers 无法使用」，实际 MCP 工具当时是可用的。**唯一可信的可用性信号是会话内工具数**。

### 0.2 来源标注铁律（防「沿用上游 🟢」）

接口核对结论在写入文档/回复时，**必须同时写明「本轮实际用的源」与「核对时间」**：

| 本轮实际情形 | 允许标注 | 禁止标注 |
| :--- | :--- | :--- |
| 本轮 fwzl 命中 | `🟢 fwzl-mcp 实证（YYYY-MM-DD）` | — |
| 本轮 fwzl 未加载，本地库命中 | `🟢 本地库实证（YYYY-MM-DD，fwzl 不可用）` | `🟢 fwzl-mcp 已实证` |
| fwzl + 本地库本轮都命中且一致 | `🟢 双源实证（YYYY-MM-DD）` | — |
| 仅沿用上一轮/上游会话结论 | `🟡 沿用 YYYY-MM-DD 结论，本轮未复核` | 任何 🟢 |

**不得把上一轮会话的 🟢 平移到本轮**——这是本技能既往最高频的错误。

---

## 1. 通过 fwzl-mcp 查询（主路径）

直接调用 `fwzl-mcp` 命名空间的 MCP 工具（调用形式 `mcp__fwzl-mcp__<tool>`）。

### 可用工具总览

| 工具 | 用途 |
| --- | --- |
| `functionQueryServiceByKeyWord({keyWord})` | **判定接口存在性**，返回功能号/类型/名称/系统/负责人/请求方式（**主判据**） |
| `functionQueryServiceBySystemName({systemName})` | 按系统名批量查功能号 |
| `queryServiceParameterByFuncCode({funcCode})` | 取 IN/OT/HD 出入参明细（paramName/paramType/paramDesc） |
| `queryMSServiceParameterByFuncCode({funcCode})` | 取微服务结构体出入参明细（serviceName/methodName/inParamType） |
| `queryParentFunction({funcCode})` | 查上游（父）调用链 |
| `queryChildFunction({funcCode})` | 查下游（子）调用链 |
| `queryServiceIdlByFuncCode({funcCode})` | 查 Maven 依赖（groupId/artifactId/version） |
| `serviceManage-queryFunction({funcCode})` | 功能号接口信息（含出入参）；**可能报 Gson 解析错**（`Expected BEGIN_ARRAY but was STRING`），此时直接改走 `queryServiceParameterByFuncCode` |
| `serviceMD-queryGuide({funcCode})` | 指引手册 Markdown（**仅作说明**，不作存在性判据） |

### 标准查询流程

```text
① 判定存在性   mcp__fwzl-mcp__functionQueryServiceByKeyWord({keyWord: <功能号/名称/关键字>})
              → 有返回即存在；功能号/类型/所属系统/负责人/请求方式 → 供「系统交互」引用

② 取出入参      mcp__fwzl-mcp__queryServiceParameterByFuncCode({funcCode: <功能号>})
              → IN 入参 + OT 出参 + HD 头部明细（paramName/paramType/paramDesc）
              → 可能需再查 queryMSServiceParameterByFuncCode 取微服务结构体字段

③ 调用链       mcp__fwzl-mcp__queryParentFunction({funcCode})  上游
              mcp__fwzl-mcp__queryChildFunction({funcCode})    下游
              → 功能号/类型/名称/系统/请求方式 → 供「系统交互」链路描述

④（可选说明）  serviceMD-queryGuide({funcCode}) 指引手册；serviceManage-queryFunction 含出入参（可能 Gson 报错）
              queryServiceIdlByFuncCode 查 Maven 依赖
```

> ⚠️ **凭证值形如「Bearer Token / 工号」「¥0」也正常**：
> `queryServiceParameterByFuncCode` 返回的 `defaultValue` 字段可能含 `登录后送`、`返回给股民`、
> 字典码（`Emmlb`/`Ajysall`/`Z000002` 等）或描述符，并非具体实测值，用途是契约语义而非采样值。

### 并发查询（2026-12-03 实测，多接口场景必用）

需求里出现多个接口号时，**并发取数**，不要逐个 `await`。实测（`sg.gtht.com.cn`，同机房 10.180.141.67）：

| 并发数 | 总耗时 | 单次耗时 | 成功率 | 串行等效耗时 | 加速 |
| :-: | :-: | :-: | :-: | :-: | :-: |
| 1（基准） | 65~112 ms | 65~112 ms | — | — | — |
| 4 | **88 ms** | 73~86 ms | 4/4 | ~262 ms | **3.0x** |
| 8 | **164 ms** | 122~162 ms | 8/8 | ~520 ms | **3.2x** |
| 8（取出入参，载荷 2~9.6 KB） | **200 ms** | 150~198 ms | 8/8 | ~560 ms | 2.8x |
| 12 | **166 ms** | ≤166 ms | 12/12 | ~780 ms | 4.7x |
| 24 | **246 ms** | ≤241 ms | 24/24 | ~1560 ms | **6.3x** |

结论：

- **服务端无并发限流**，24 路并发 100% 成功，无 429/超时；
- **甜区 4~12 路**：4 路起就把串行 260ms 压到 90ms；超过 12 路，总耗时增长快于收益，边际递减；
- 并发会让**单次耗时上升**（65ms → 240ms），这是服务端排队，属正常；
- 标准查询流程的「≤3 次/功能号」是**调用次数预算**，与并发无关——并发省的是**墙钟时间**，不是次数。

**标准写法（必须 `allSettled`，禁止 `all`）**：

```js
// 一次并发核完全部接口号；只回传精简字段，禁止把原始 JSON 全量带出
const codes = ["124074", "7390740", "7490728", "400000503011"];
async function one(code) {
  const r = await tools["fwzl-mcp"]["serviceManage-queryFunction"]({ funcCode: code });
  const j = JSON.parse(typeof r === "string" ? r : JSON.stringify(r));
  const b = j.serviceFunctionDTO || {};
  return { code, name: b.funcName, sys: b.sysName, type: b.funcType, ver: b.interfaceVersionNo,
           inN: (j.inFunctionParaDTOs || []).length, outN: (j.outFunctionParaDTOs || []).length };
}
const rs = await Promise.allSettled(codes.map(one));
// 部分失败不整批放弃：成功的照用，失败的单独降级
```

铁律：

| # | 要求 | 原因 |
| :-: | :--- | :--- |
| 1 | 用 `Promise.allSettled`，不用 `Promise.all` | 单个号查不到时 `all` 会整批 reject，4 个号的成果全丢 |
| 2 | 失败号**不在同一批内重试**，改走单发重试/降级 | 避免瞬时压力叠加成 429 |
| 3 | 回传前必须剪裁字段 | 24 号原始载荷可达 150 KB，全量带出会撑爆上下文 |
| 4 | 并发上限 ≤12 | 超过收益递减，且更难定位是哪个号失败 |

> ⚠️ 混合并发（关键字检索 + 契约查询同时发）实测 8 路 214ms 全成功，可放心混用；
> 但**同一功能号的 3 类查询**（存在性/出入参/调用链）建议合并成 1 路并发发，
> 不必分 3 个批次。

### 预算控制

- 单需求/单功能号查询 **≤3 次 fwzl-mcp 调用**（存在性 1 + 出入参 1 + 调用链 1，最多加 1 次系统批量）。
- 不反复试探同一功能号；来回失败时直接降级到 §4 兜底。

### 结果处理

- **命中**：功能号 / 名称 / 类型 / 所属系统 / 负责人 / 出入参 / 上下游调用关系 → 供需求文档「系统交互」章节引用。
- **字段缺失或不匹配**：接口存在但字段对不上 → 记入审计清单。
- **未查到**（工具返回空 / 业务级「指引手册不存在」等）→ 标注「服务治理 MCP 未收录」，不反证接口不存在。

---

## 2. fwzl-mcp 命名空间与鉴权说明（2026-12-03 实测修订）

- 命名空间：`fwzl-mcp`（调用 `mcp__fwzl-mcp__*`）。
- 端点：`https://sg.gtht.com.cn/api/v1/mcp/byApplication/fwzlMcpServer/mcp`（远程 streamable_http）。
- **鉴权**：由 AILink 客户端对 `*.gtht.com.cn` **自动注入企业 SSO**，因此配置中
  `fwzl-mcp` **不需要 `headers`**，这是正常的，不是配置缺失。
  - 裸 `curl` 直连返回 **401 是预期现象**（无 SSO session），**不代表 MCP 不可用**；
  - 仅当**会话内工具已注册、调用仍返回 401/403** 时，才是真鉴权故障，
    此时才需向用户要 `X-Platform-Id` / `Authorization` / `X-Api-Key` 之一补进配置。
- **生效前提**：`fwzl-mcp` 需在 AILink **AI能力中心 → 连接器**中已启用并刷新；
  未加载时会话内工具数为 0，按 §0.1 处置（**先告知用户，再降级**）。

### 已知掉线场景（2026-12-03 定位）

| 场景 | 现象 | 根因 | 处置 |
| :--- | :--- | :--- | :--- |
| 技能目录/配置变更后 | 5 个远程 MCP 工具数**同时**变 0，本地 MCP 正常，服务端 curl 200 | 客户端重载 profile 后重连失败被丢弃，无自动重试 | 刷新 AI 能力中心 或 重启 AILink |
| 多服务并发 initialize | 部分远程 MCP 超时被丢弃 | 原 `timeout: 10000` 偏紧 | 已统一调至 **60000**（opencode.jsonc），无需再动 |

> 经验：**远程 MCP 集体掉线 ≠ 网络故障**。判定顺序是「服务端是否响应 → 客户端是否注册工具」，
> 不要一上来查 DNS / 代理。

---

## 3. 输出模板

```markdown
## 📄 接口基本信息
| 项 | 值 |
|----|----|
| 功能号 | <funcCode> |
| 功能名称 | <funcName> |
| 功能类型 | <funcType> |
| 所属系统 | <sysName> |
| 负责人 | <authorName>（<authorCode>） |
| 请求方式 | <requestMode> |

## 📥 入参（IN）
| 参数 | 类型 | 说明 | 必填 | 字典 |
|------|------|------|------|------|
| <paramName> | <paramType> | <paramDesc> | 选/必 | <dictCode> |

## 📤 出参（OT）
...同上...

## 🔗 调用链
上游：<queryParentFunction 列表>；下游：<queryChildFunction 列表>
```

---

## 4. 兜底查询（fwzl-mcp 不可用 / 未命中时）

仅当 fwzl-mcp **不可用**（401/403、网关不可达、工具未加载）或**未命中**时才启用本地脚本兜底。
本地脚本保留原有 本地毫秒级库 + 服务治理平台 Playwright 自动化 能力。

```bash
/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \
  /Users/wujin/.workbuddy/skills/接口查询/scripts/interface_query.py <关键字>
```

| 参数 | 说明 |
| --- | --- |
| `-s, --source` | `local`(仅本地) / `web`(强制平台) / `auto`(本地未命中才升级平台) |
| `--json` | 结构化输出 |
| `-n` | 平台查询显示浏览器界面 |
| `-g <分组>` | 平台按系统分组过滤（如 `低延时,集中交易`） |

> ⚠️ 本地兜底依赖外置盘 `/Volumes/Macintosh HD_Data` 与 `~/.workbuddy` 相关脚本；
> 外置盘未挂载时本地库不可用（退出码 11），直接走 `--source web` 平台查询，
> 或回到主路径排查 fwzl-mcp。详见脚本自带 `-h`。

### 4.1 批量兜底（推荐：一条命令核完全部接口号）

需求文档里通常有 3~5 个接口号，逐个跑 `interface_query.py` 既慢又容易漏。用批量脚本：

```bash
# 多号一次核完，输出可直接粘进文档的 Markdown 表
/usr/local/bin/python3 ~/.workbuddy/skills/ba-to-dev/scripts/batch_iface_check.py \
    124074 7390740 7490728 400000503011

# 自定义口径关键词（默认已覆盖 融资|融券|可冲抵|高流通|成本价|数量|金额|负债|保证金）
/usr/local/bin/python3 ~/.workbuddy/skills/ba-to-dev/scripts/batch_iface_check.py \
    124074 --kw "融资数量|可冲抵|成本价"

# 反查某口径在接口层有无字段来源（0 命中 = 接口层确实取不到数）
/usr/local/bin/python3 ~/.workbuddy/skills/ba-to-dev/scripts/batch_iface_check.py --search "高流通"
```

| 输出列 | 含义 |
| :--- | :--- |
| 系统·类型·版本 | 与 fwzl `sysName / funcType / interfaceVersionNo` 对齐，可交叉验证 |
| 入/出参 | 出入参项数（fwzl 侧同名计数，用来判断两源是否一致） |
| 口径相关字段命中 | 该号中与口径关键词匹配的字段名+中文名 |
| 状态 | 🟢 有命中 / 🟡 无命中 / 🔴 未收录 |

> 退出码：`0` 全部命中 ｜ `1` 有未命中 ｜ `11` 外置盘未挂载。
> 该脚本只读本地库，**结论须标注「本地接口知识库」**，不得冒充 fwzl 结论。

---

## 5. 目录结构

```
接口查询/                       ← 本技能
├── SKILL.md                    ← 本文件（fwzl-mcp 优先策略）
└── scripts/
    ├── interface_query.py      # 兜底统一查询路由器（本地库 + Playwright 平台）
    ├── build_interface_cache.py# 由源 xlsx 重建本地库（源数据更新时用）
    ├── build_funcid_index.py   # 功能号注册表索引编译（源码更新时用）
    ├── low_latency_query.py    # Playwright 服务治理平台查询（被兜底路由器按需调用）
    ├── query_fast.py           # 旧版极简查询（兼容保留）
    ├── query_interface.sh      # 旧版 shell 入口（兼容保留）
    └── config.json             # 平台账号与登录配置（兜底用）
```

**约定**：本技能脚本位于 SKILL 目录 `scripts/` 自包含运行；`需求分析` 目录仅作数据源被读取。
所有脚本统一用 `/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python` 运行。