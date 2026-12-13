# 史诗编号 → 下辖需求查询契约（V3.2）

## 1. 适用范围与编号容错

| 输入 | 处理 |
| :--- | :--- |
| `PG202204-0243` | 标准史诗编号，原样查询 |
| `G202204-0243` | 自动补 P → `PG202204-0243` |
| `E2603040001` | 史诗内部编号原样支持 |
| `R26xxxxxxxx` | 不是史诗编号，直接走 Step 1a 单需求详情 |

**关键负面经验**：`mcp__kjptai__query_requirement` 的 `searchKey` 只匹配需求标题/需求号，`demandId` 只接受 `R + yyMMdd + 4位流水`；直接传 PG 号会被当作无效编号忽略并返回全量列表。`epicIds` 参数只接受史诗**内部 ID**（如 `7920601f6e9e42f39f`），传 PG 号结果为 0 条。`create_requirement.listEpics` 需要先选领域才级联返回，也不适合按 PG 号反查。因此必须走下面的双路径脚本。

## 2. 工具与调用

只读脚本：`scripts/query_epic_demands.py`（内置 venv Python，依赖 `requests`）

```bash
/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \
  /Users/wujin/.workbuddy/skills/gtht-notice-poster/scripts/query_epic_demands.py \
  PG202204-0243            # Markdown 需求表（默认）
  # PG202204-0243 --json   # 结构化输出（含每条需求的来源）
  # PG202204-0243 --fresh  # 强制在线刷新大宽表快照
  # PG202204-0243 --session <storage_state.json>  # 显式指定登录态
```

## 3. 双路径实现与取数口径

### 路径 A：史诗管理接口（当前用户可见史诗）

1. `POST /api/multi-project-collaboration-service/kjptProjectCollaborationEpic/listAllByExamples`，`{"current":1,"size":50,"searchKeyWords":"<PG号>"}`，按 `code` 精确匹配；未命中时按编号前缀（如 `PG202204`）分页 1~5 页、`size=200` 兜底。
2. 命中记录的 `id` 即史诗内部 ID；`name` 是史诗名称，`demandAllCount` 是平台登记需求数。
3. `POST /api/demand-service/demandsub/list`，`{"currentPage":1,"pageSize":500,"epicIds":"<内部ID>","companyId":"comp01"}`；按 `total` 翻页。取 `demandId`、`summary`（标题）、`priority`、`createTime`、`esDuedate`。

> 实测：2026-11-24 该接口仅返回当前用户可见的 28 个史诗。`PG202204-0236` 可命中（13 条），而 `PG202204-0243` 返回 0 条——**0 条不等于史诗不存在**，必须继续看路径 B。

### 路径 B：大宽表快照（交易结算核心系统需求集合）

`GET /api/table-service/table/row/getSheetContent?sheetId=1597051509256884224`，按 `epicCode == <PG号>` 或 `<PG号> in epicConcat` 扫描；按 `demandId` 去重，取 `demandName`、`demandStatus`、`demandPriority`、`demandCreateTime`、`demandEsDuedate`、`demandLink`、`storySystemName`（多系统聚合）。

- 快照缓存：统一共享目录 `~/.cache/gtht/sheet_rows_cache.pkl`（24h TTL），并自动扫描复用其他技能最新 `.sheet_rows_cache*.pkl` 热缓存；过期则在线拉取（约 32~38MB / 2.6 万行，10~30s），`--fresh` 强制刷新；若在线刷新失败且本地有旧缓存，自动降级复用并在数据口径中标注「旧缓存降级」。
- 该集合只覆盖交易结算相关史诗；含**已终止/历史需求**，状态列必须如实展示，不可过滤后冒充"平台全部需求"。
- 实测 `PG202204-0243` 在接口路径查不到，但大宽表命中 5 条需求（R2603050003、R2605260106、R2608130116、R2609070082、R2609170038）。
- **重要漏数场景（2026-12-07 实测 PG202204-0259）**：大宽表只命中 10 条，但史诗下实际还有 2 条承接系统为「信管系统」的需求 `R2607300060`（股票质押）、`R2607300056`（两融管理）未进入该集合（storySystemName 不在交易结算覆盖范围）。**结论：承接系统为信管/综合理财账户等非交易结算系统时，按史诗脚本查询会漏数；用户补充的需求号须以 `query_requirement` 逐条核实史诗编号与标签，确认后并入，总数为 12 条。**

### 合并规则

- 两路径结果按 `demandId` 取并集；标题/状态/时间等字段以先有值为准，空值由另一路径补齐；`systems` 合并去重。
- 每条需求记录 `sources`（史诗接口 / 大宽表），两路径条数不同时在"数据口径"里提示差异数量，避免用户误以为数量矛盾。
- 实测 `PG202204-0236`：接口 13 条 + 大宽表 14 条 → 并集 14 条，多的 1 条是终止需求 `R2608170044`，来源仅大宽表。

## 4. 登录态与网络

- 从 `~/.workbuddy/skills/*/scripts/.fintech_session.json` 等 storage_state 中提取 `fintech.gtht.com.cn` 域 cookie 与 `localStorage.GTJA_TOKEN`；找不到时用 `--session` 显式指定。
- 所有请求 `requests.Session().trust_env = False` 直连；macOS 系统代理对 `fintech.gtht.com.cn` 会隧道 502，切勿改用系统代理。
- 脚本全程只读，不写平台数据；唯一写操作是本地大宽表快照缓存。

## 5. 与海报流程的衔接

1. 先输出需求清单（编号、标题、状态、涉及系统、详情链接），让用户指定需求号。
2. 指定后再对每个需求号调用 `mcp__kjptai__query_requirement(demandId=<需求号>)` 取 `reviewMinutes`，按 `review-minutes-ingestion.md` 映射栏目。
3. 用户只说"按史诗出长图"且需求数 ≤3 时可合并多需求纪要；**>3 条必须先确认范围**，不得默认把整个史诗全量合并出图。
4. 海报正文隐去 PG/R 编号；详情链接与 PingCode 纪要链接只在交付消息中给出。
