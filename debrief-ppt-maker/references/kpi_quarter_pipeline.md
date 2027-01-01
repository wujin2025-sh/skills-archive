# 02 模块（需求指标看板 + 版本集成发布）取数与自动生成手册

> 运行 02 模块实时取数、换季度生成或排查口径时按需查阅。所有脚本位于 `~/.workbuddy/skills/debrief-ppt-maker/scripts/`，Python 环境 `/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python`。

## 1. 权威取数口径（铁律）

1. **本季/全年受理需求（驾驶舱 MyCockpit 为唯一权威口径）**：
   - API：`GET /api/boost-ai-service/myCockpit/accepted-demands?staffId=125360&year=YYYY[&quarter=1..4]`（省 quarter = 全年）；凭据取 `.fintech_session.json` 中 `GTJA_TOKEN`。
   - 脚本：`fetch_accepted_count.py --year 2026 --quarter all`（自动校验 `Q1+Q2+Q3+Q4 = 全年`）。
   - **禁止**用 `kjptai MCP` 的 `startTime/endTime`（创建/提交时间）替代受理数；禁止与版本排期交付数或在途数相加。
2. **版本排期交付数（大宽表实时口径）**：
   - 数据源：交易结算核心系统需求集合大宽表（`getSheetContent`）。
   - 过滤链：`demandReceiver` 含本人 → `storyPlanLineDate` 落本季度 → 排除 `2099-xx-xx` 与年末 `12-31` 占位 → 按 `storyPlanLineName` 分组、`demandId` 去重；全局去重即交付数。
   - **禁用**：`demandStatus=已上线`、`planProdLineDate`、`esDuedate*`、`actualDuedate*`。
   - 脚本：`fetch_release_distribution.py --quarter YYYYQn [--all-owner] [--year YYYY]`。
3. **版本集成发布情况（全连接《各系统发版汇总》在线表）**：
   - URL：`https://www.gtht.com.cn/jswps/weboffice/l/spULaQnvVBFlD`；登录态复用 `scripts/.wps_release_state.json`（权限 600，禁外传）。
   - 规则：取当季 3 个 `各系统{M}月版本`（sheet 名先 `strip()`）→ 筛 D 列发版负责人含本人 → A 列合并单元格向下 ffill（按原表系统名保留不强行归并）→ 按有效行计版本数、F 列求和计发版次数；G 列「发版问题」空值不等于无问题，脚注注明未登记数；占比写明分母。

## 2. 看板页一键实时生成（`gen_kpi_live.py`）

```bash
PY=/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python
S=~/.workbuddy/skills/debrief-ppt-maker/scripts
# 1) 出快照 JSON + HTML 片段（不落版，先核对）
$PY $S/gen_kpi_live.py --quarter 2026Q4 --out "{PPT工作区}/docs"
# 2) 核对后按 <!-- KPI_LIVE:START/END --> 锚点落版（自动备份 *.bak.kpilive）
$PY $S/gen_kpi_live.py --quarter 2026Q4 --out "{PPT工作区}/docs" --apply "{PPT工作区}/述职.html"
```
- **展示铁律**：① 版本排期一律按日期升序**全量展示**（不按数量降序、不合并「其余 N 版」）；② 页面与脚注**不展示「含占位 N」**（仅留快照 JSON 复核）；③ 每次重生成必拉实时数，禁止沿用旧快照；④ 4 卡固定为「本季受理 / 版本排期交付 / 覆盖版本数 / 全年受理」，双图并排（左：全年受理趋势；右：当季版本排期分布）。

## 3. 02 模块双页一键编排（`build_quarter_pages.py`）

```bash
$PY $S/build_quarter_pages.py --quarter 2026Q4 --refresh [--probe] [--no-insert] [--no-pdf]
```
- **脚本清单**：`build_quarter_pages.py`（总控）｜`quarter_config.json`（唯一配置源）｜`fetch_release_workbook.py`（下载 xlsx）｜`gen_kpi_dashboard_q.py`（S7）｜`gen_release_dashboard.py`（S8，输出 `release_stats_<tag>.json` 并自动比对数据源变更）｜`insert_quarter_pages.py`（从 `base_html` 幂等重建 P7+P8+目录+页码，含压轴讨论页 `.logo-box` 序号顺延）｜`probe_quarter_metrics.py`（实时宽表复核，**只读不写配置**）。
- **`quarter_config.json` 关键项**：`layout` 的 `kpi_page=7` / `release_page=8` / `insert_before=SLIDE 8` 已匹配「②指标 → ③数字化」新顺序，**不可改动**；新季度接入须先补 `quarters.<YYYYQn>.kpi` 并置 `ready: true`（脚本内置门禁校验 `sum(accept_months) == sum(status) == accept_total`）。
- **交付验证**：`.slide` 数 = `total_pages`；逐页 `scrollHeight <= clientHeight + 1`；页脚与 `ht-num` 连续；PDF 页数一致且文本可抽取；无文字溢出或重叠。
