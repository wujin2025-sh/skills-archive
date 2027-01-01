---
name: gtht-notice-poster
description: 证券/金融IT系统改造与新规通知宣介长图海报制作技能。根据用户输入的内容或文档，提取核心结构并渲染为符合国泰君安/国泰海通高端科技蓝风格的高保真HTML长图海报，并自动导出高分辨率PNG图片。支持按史诗编号（PG/E/G）查询该史诗下全部需求（史诗接口+大宽表双路径取并集），再按需求号抓取评审纪要（query_requirement.reviewMinutes）映射为海报内容，需用户确认后再出图。内置三主题模板（明蓝大字号新规宣贯版 V3 / 一屏竖版 onescreen / 深蓝紧凑技术调整版 V2）、JSON 结构化构建器（build_poster.py）、合规脱敏 Lint 门禁与开箱即用的海报精修规则库（重磅卡/无改造标注/验证归属/对照表/双版同步/监管分级/脱敏口径，首次出图即默认应用）。触发词：宣介长图、新规长图、IT改造长图、证券长图、金融长图海报、制作长图、生成长图海报、gtht-notice-poster、notice-poster、抓取评审纪要出长图、按史诗查需求、史诗下辖需求、史诗编号查询需求、群分享竖版。
disable: false
---

# 证券/金融 IT 宣介长图海报制作技能 (Securities Notice Poster Skill) V3.7

本技能定义了证券金融行业（国泰君安/国泰海通风格）IT 新规宣贯、交易所业务规则变更、系统改造通知、业务上线提醒等场景的高端科技蓝长图与一屏竖版海报视觉规范、1:1 复刻级 Header 标头与自动化渲染工作流。

> **版本对齐说明**
> - **V2（深蓝紧凑技术版）**：对齐 2026-09 样张《上交所新竞价新综业技术调整要点》（800px），模板见 `templates/theme-v2-dark.html`。
> - **V3（明蓝大字号新规宣贯版）**：对齐 2026-11 两份样张《北交所股票交易新规要点》与《新三板风险提示要点》（820px），模板见 `templates/theme-v3-light.html`（含 `.notice-box` 与 `.vs-table`）。
> - **V3.1（2026-11-24）**：新增科技平台需求评审纪要抓取链路（`query_requirement.reviewMinutes` → 确认摘要 → 出图），详见 `references/review-minutes-ingestion.md`。
> - **V3.2（2026-11-24）**：新增按史诗编号查询下辖需求能力（史诗接口 + 大宽表双路径取并集），详见 `references/epic-demand-query.md`。
> - **V3.3（2026-11-24）**：抽离独立双主题模板；新增 JSON 结构化构建器 `scripts/build_poster.py`；`render_poster.py` 改用元素级精准截图并内置合规脱敏/溢出 Lint；`query_epic_demands.py` 登录态按最新 `mtime` 轮询、统一共享缓存 `~/.cache/gtht/sheet_rows_cache.pkl` 并支持旧缓存降级。
> - **V3.4（2026-11-24）**：补充多需求合并出图汇总规则；新增 Step 3.5 成图视觉自检闭环。
> - **V3.5（2026-11-24）**：新增 **主题 C：一屏竖版（`onescreen`）** 高密度双栏速览模板（820px，手机一屏高清不压缩），移除无用的 PDF 与分段切图逻辑。
> - **V3.6（2026-11-26）**：沉淀**海报精修规则库** `references/poster-polish-rules.md`（13 条默认规则 + 出图自检清单 + 微调速查表），把 PG202204-0325 多轮微调经验固化为首次出图默认行为；工作流新增 Step 2.5 精修自检门禁。规则覆盖：重磅卡三行与日期星期核实、"无改造"显式标注、验证归入业务关注、对照表优先、双版本同步、监管分级精简、内部代号脱敏、删除项防复活。
> - **V3.7（2027-01-01）**：① `build_poster.py` 新增 `--dual` 参数，**单份 JSON 一键双出**（`v3` 长图 + `onescreen` 群分享竖版，支持 `onescreenOverrides` 微调），终结双版人肉同步；② `render_poster.py` 升级合规与微信防糊 Lint：新增内部表名/字段名、内部文件号/接口号、部署域代号、**日期星期日历校验**、**`_meta.excludedPoints` 删除项防复活拦截**、以及微信高宽比/体积预警与 Pillow 无损压缩；③ 新增 Step 1c **本地 MD 直读**（直连 `100_Projects/监管评估/` 与 `100_Projects/需求分析/`）；④ Step 4 默认归档至 `100_Projects/监管评估/png/`（保留 `.json`）并自动附带 **3 行微信群配套转发文案**。

---

## 一、主题选择决策表（Step 0）

| 维度 | 主题 B（`v3` 明蓝大字号·长图） | 主题 C（`onescreen` 一屏竖版·速览） | 主题 A（`v2` 深蓝紧凑·技术长图） |
| :--- | :--- | :--- | :--- |
| **模板文件** | `templates/theme-v3-light.html`（820px，正文 18px） | `templates/theme-v3-onescreen.html`（820px，双栏高密度，高度 ~1400~1700px） | `templates/theme-v2-dark.html`（800px，正文 15px） |
| **适用场景** | 交易所新规/制度完整宣贯、细节丰富的多模块长图 | 企微/微信群一图速览、领导/业务快速通告、手机一屏看完不压缩 | 技术接口改造、系统迁移、实施建议，面向研发/测试/运维 |
| **内容骨架** | 重磅提醒 → 规则核心变化 → 涉及改造系统 → 核心改造要点 → 业务关注 | 紧凑顶栏+Hero → 嵌入式红字提醒条+套数卡 → 规则/系统双栏 → 2 列紧凑模块网格 → 单行 Footer | 重磅发布 → 涉及改造系统 → 市场交互变动 → 技术实施建议 |
| **特有组件** | 金色胶囊、超大提醒卡、SVG 图标卡头、`.sub-block`、`.dict-note`、`.notice-box`、`.vs-table` | 嵌入式时间条、系统套数卡、系统 Pill 标签墙、2 列卡片网格（奇数/对比表自动通栏） | 图标 Chip、悬挂缩进列表、`.notice-box`、`.vs-table`、红色上线标记 |

> 若用户明确要求“一屏竖版 / 一图速览 / 单屏海报”，选主题 C（`onescreen`）；提供了参考 HTML 时以参考 HTML 所属主题为准；其余按上表选择。

---

## 二、标准工作流程 (Standard Workflow)

```
Step 0:  主题判定（新规长图 → v3 / 一屏竖版 → onescreen / 需双版 → --dual / 技术调整 → v2）
Step 1c: [优先] 本地 MD 直读（直接读取 100_Projects/监管评估/*.md 或 100_Projects/需求分析/*.md 提取要点）
Step 1b: [按需] 史诗编号 → 下辖需求清单（scripts/query_epic_demands.py）
Step 1a: [按需] 抓取科技平台评审纪要（mcp__kjptai__query_requirement → 确认摘要）
Step 1:  内容提取与清洗（隐藏单号/人名/表名/文件号/域号、归并低延时域名称、统计系统套数）
Step 2:  生成海报 JSON & HTML（调 scripts/build_poster.py，支持 --dual 一键双出与 _meta.excludedPoints 防复活）
Step 2.5: 精修规则自检（首次出图即套用 references/poster-polish-rules.md 的 13 条默认规则，不等用户逐条指出）
Step 3:  导出 2x Retina PNG + 自动合规/日历/微信防糊 Lint（scripts/render_poster.py --strict）
Step 3.5: 视觉自检闭环（调用 read_file 查看生成的 PNG，巡检标题换行、卡片留白、配色对比与高宽比）
Step 4:  归档与呈现（默认归档至 100_Projects/监管评估/png/ 并保留 .json，嵌入 PNG + 固定附带 3 行微信群转发文案）
```

### 关键步骤门禁

1. **Step 1b（史诗查需求，只读）**：
   - 触发：用户提供 `PG202204-xxxx` / `G202204-xxxx`（自动补 P） / `E26xxxxxxxx`。
   - 运行 `scripts/query_epic_demands.py <史诗编号> [--fresh] [--json]`，双路径取并集展示需求表。
   - **门禁**：让用户指定一条或多条需求号后再进入 Step 1a；需求数 >3 时禁止默认全量合并出图。详见 `references/epic-demand-query.md`。
2. **Step 1a（抓取评审纪要）**：
   - 触发：用户提供 `R26xxxxxxxx` 或要求抓取评审纪要。
   - 调用 `mcp__kjptai__query_requirement(demandId=<需求号>)` 取 `reviewMinutes[]`（仅有标题时先 `searchKey` 列表定位并让用户确认需求号）。
   - **门禁**：`reviewMinutes` 为空或评审未通过时必须先向用户确认；无论何种情况，**先展示"纪要摘要 + 海报栏目映射草案"，用户确认后再出图**。详见 `references/review-minutes-ingestion.md`。
3. **Step 1（内容清洗规范）**：
   - 自动隐去内部 `R26xxxxxx` / `PGxxxxxx-xxxx` 单号与人名工号（如 `吴进-125360`）。
   - 低延时系统带域变体（如 `低延时交易系统(两融创新域)`）一律归并为**低延时交易系统**。
   - 统计系统套数（如"共覆盖 **22 套系统**"），重点系统加粗深蓝，段末保留灰色脚注。
   - 若复刻网页编辑器导出的 HTML，剔除所有 `data-page-node-id` / `data-dm-*` / `data-pnid-*` / `__dm_*` 脏属性。
4. **Step 2 & Step 3（推荐 JSON 一步出图）**：
   - **优先使用 `scripts/build_poster.py`**：只需构造结构化 JSON，自动统计系统套数、自动映射 SVG/Emoji 图标、严格复用 `templates/` 样式表，并可加 `--render` 一步导出 PNG。
   - 仅在需要非常规自由排版时，才读取 `templates/theme-v3-light.html` 或 `templates/theme-v2-dark.html` 直接编辑 HTML。
   - `render_poster.py` 默认执行合规脱敏 Lint（检出内部单号、人名工号、残留 `【】` 占位符、未归并低延时域名、脏属性、横向溢出、超长高度），加 `--strict` 可在违规时阻断导出。
5. **Step 2.5（精修规则，首次出图即默认应用）**：
   - 生成 HTML 前/后，逐条套用 `references/poster-polish-rules.md` 的 13 条默认规则——**不等用户逐条指出**。
   - 高频项：重磅卡只留核心三行且日期含星期（用 `date` 命令核实）、未改造模块显式标注"（无改造）"、验证归入业务关注、比例变化用对照表、系统列名统一格式、不暴露参数代号/文件号、用户删过的观点不复活。
   - **门禁**：用户说"删了/不要体现/标注没改/两版一致/加粗"等微调时，先查该文档的「八、用户微调速查表」按标准动作执行，避免每轮重复沟通。
   - 多版本产出（长图 + 群分享竖版）时，两版内容链必须同步、都过 `--strict`；详见规则库「四、双版本同步规则」。

---

## 三、命令行参考 (CLI Usage)

> 本机务必使用内置 venv Python（系统 `python3` 未安装 `playwright` / `requests`），且在沙箱环境下执行浏览器/外部脚本需关闭沙箱限制。

```bash
PY=/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python
SKILL=/Users/wujin/.workbuddy/skills/gtht-notice-poster

# 1. [推荐] 单份 JSON → 一键双出（v3 长图 + onescreen 群分享竖版）并强制合规 Lint
$PY $SKILL/scripts/build_poster.py poster.json -o poster.html --dual --render --strict [--scale 2]

# 1b. 单主题构建（支持 --theme v3|v2|onescreen 一键切换）
$PY $SKILL/scripts/build_poster.py poster.json -o poster.html --render [--theme onescreen] [--strict] [--scale 2]

# 2. 已有 HTML → 导出 2x Retina PNG（支持 --exclude-terms 防删除项复活）
$PY $SKILL/scripts/render_poster.py <html路径> [输出png路径] [--width N] [--scale N] [--strict] [--no-lint] [--exclude-terms "词1,词2"]

# 3. 按史诗编号查询下辖需求（只读，接口 + 大宽表双路径；共享缓存 ~/.cache/gtht/sheet_rows_cache.pkl）
$PY $SKILL/scripts/query_epic_demands.py PG202204-0243 [--fresh] [--json] [--session <storage_state.json>]
```

### `build_poster.py` JSON 结构速查

```json
{
  "theme": "v3",
  "dept": "技术研发部 · 交易结算业务创新组",
  "badge": "新规要点",
  "title": "北交所股票交易新规要点",
  "subTitle": "规则核心变化 · 涉及改造系统 · 核心改造要点",
  "announcement": {
    "label": "重磅提醒",
    "title": "北交所股票交易新规",
    "action": "",
    "date": "8月31日 星期一 正式实施",
    "note": ""
  },
  "coreChanges": ["变化点一（8月31日实施）", "变化点二（实施时间另行通知）"],
  "systems": {
    "list": ["集中交易系统", "低延时交易系统", "柜台系统"],
    "count": 22
  },
  "sections": [
    {
      "banner": "核心改造要点",
      "modules": [
        {
          "icon": "shield",
          "title": "权限管理",
          "items": [
            {"lead": "要点短语", "text": "支持 **深蓝强调**、__黑粗__、!!红字!!"}
          ],
          "subBlocks": [
            {
              "title": "权限参数",
              "items": [
                {
                  "text": "新增权限字典项：",
                  "dict": [{"label": "字典代码", "value": "Z000281"}],
                  "nested": ["子说明 1", "子说明 2"]
                }
              ]
            }
          ],
          "vsTable": {
            "oldHeader": "原规则",
            "newHeader": "新规则",
            "rows": [["原逻辑", "新逻辑"]]
          },
          "notice": "灰度/生效时间注意事项"
        }
      ]
    }
  ],
  "footer": [
    "以上内容供内部参考，具体业务规则以交易所及公司正式制度文件为准。",
    "涉及多系统联动改造，请各相关系统按分工推进实施。"
  ]
}
```

### 语义图标映射表（`icon` 字段可用值）

| `icon` 值 | 语义场景 | V3 (SVG) | V2 (Emoji) |
| :--- | :--- | :--- | :--- |
| `chart` | 行情 / 数据 / 统计 | 柱状图 | 📊 |
| `warning` | 风险 / 弹窗 / 警示 / 下线 | 警告三角 | ❕ |
| `shield` | 权限 / 认证 / 网关 | 盾牌 | 🛡 |
| `doc` | 配置 / 参数 / 文档 / 文件接口 | 文档 | 📄 |
| `plus` | 委托 / 申报 / 新增字段 | 加号方框 | ➕ |
| `building` | 业务关注 / 系统 / 表格 | 网格 | 🏢 |
| `info` | 实施建议 / 补充说明 | 信息圆标 | ℹ️ |

---

## 四、目录结构与参考文档

- `templates/theme-v3-light.html`：主题 B（V3 明蓝大字号 820px 长图）标准完整模板。
- `templates/theme-v3-onescreen.html`：主题 C（一屏竖版 820px 双栏速览）标准完整模板。
- `templates/theme-v2-dark.html`：主题 A（V2 深蓝紧凑 800px 长图）标准完整模板。
- `scripts/build_poster.py`：JSON → HTML/PNG 结构化构建器。
- `scripts/render_poster.py`：Playwright 2x Retina 精准元素截图器 + 合规脱敏/溢出 Lint。
- `scripts/query_epic_demands.py`：史诗编号 → 下辖需求双路径只读查询脚本。
- `references/review-minutes-ingestion.md`：科技平台评审纪要抓取契约、9 项栏目映射、清洗规则与确认模板。
- `references/epic-demand-query.md`：史诗编号双路径查询契约、编号容错、登录态与缓存口径。
- `references/poster-polish-rules.md`：**海报精修规则库**——13 条默认规则、出图自检清单、用户微调速查表；首次出图即套用，避免多轮微调。
- `references/samples/bse-trading-rules-infographic.html`：北交所股票交易新规要点样张（820px，22 套系统）。
- `references/samples/新三板风险提示.html`：新三板风险提示要点样张（820px，15 套系统，已清洗）。
