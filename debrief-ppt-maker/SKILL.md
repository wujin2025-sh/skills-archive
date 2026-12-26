---
name: debrief-ppt-maker
description: 专业述职PPT制作技能。根据用户提供的工作大纲，基于默认模板自动生成完整HTML述职演示文稿。触发词：述职PPT、述职报告、工作汇报PPT、季度总结PPT、年度述职、阶段汇报、slide_edit、slide_present。
disable: false
---


# Debrief PPT Maker

本技能旨在帮助用户快速、高质量地将零散工作内容整理成结构清晰、视觉精美的述职报告PPT（HTML格式，浏览器预览）。

## 内容展开顺序规范（四大模块 · 2026-12-08 用户定稿）

> 述职内容一律按"先讲做了什么 → 再讲做到什么程度 → 最后讲下一步怎么改"的四段式展开。**本规范优先级高于下方「标准页面清单」的历史 S 编号排列。自动化脚本的落位（P07/P08 指标 → P09/P10 数字化）已符合本顺序，无需改 layout 数字。**

| 序 | 模块 | 内容范围 | Q4 定稿对应页（13 页） |
|---|---|---|---|
| ① | **核心专项** | 当季 3~6 个业务专项，每专项 1 页（KPI 顶栏 / 场景 / 机制 / SCQA）；如监管应急、还款逻辑深化、QFII 专项、信创内切数据迁移 | P03~P06 |
| ② | **需求指标与交付实证** | 本季度需求指标看板 + 版本集成发布情况；核心史诗量化看板默认省略（与专项页重复） | P07~P08 |
| ③ | **数字化与效能治理** | 产品经理个人驾驶舱（截图实证）+ AI 技能体系与知识治理（提效与红线制度化） | P09~P10 |
| ④ | **后续规划与难点讨论** | 后续工作规划（五阶递进蓝）→ 难点与创新点讨论（压轴）→ 结语 | P11~P13 |

**顺序铁律**：

1. 目录四大模块卡片按 ①→④ 排列，模块名与页码区间同步；每个 pill 的章节号连续。
2. ② 模块内部顺序固定：`需求指标看板 → 版本集成发布 → 史诗量化看板`（**史诗看板默认省略**：专项页已给史诗数字时视为重复，2026-12-09 定稿；仅独立增量洞察才保留第三页）。
3. ③ 模块必须排在 ② 之后、④ 之前——**旧版曾把驾驶舱/AI 前置到需求指标之前，已废弃**。
4. ④ 模块内部固定"规划 → 难点讨论 → 结语"，讨论页压轴衔接 Q&A，结语页不加落款。
5. **自动化脚本已适配**：`build_quarter_pages.py` / `insert_quarter_pages.py` 的落位已符合本顺序——指标看板替换母版 P7、版本发布插 P8，数字化页自然顺延到 P09/P10，即「②指标 → ③数字化」。**`quarter_config.json → layout` 的 `kpi_page=7` / `release_page=8` / `insert_before=SLIDE 8` 数字保持不变，改了反而破坏顺序。** 2026-12-08 已把配置与脚本的模块命名统一为「需求指标与交付实证」。

## 默认模板

**模板路径**：`/Volumes/Macintosh HD_Data/Gemini/PPT/模板：2026年XX季度工作述职（姓名）.pptx`

**模板规格**：
- 幻灯片尺寸：10" × 5.62"（1280×720px）
- 封面/结语 layout：slideLayout2，背景图 tpl_image4.png（国泰海通 Logo + 上海天际线深蓝底）
- 内页 layout：slideLayout3，白色背景 + 品牌页眉

## 模板配色体系（国泰海通品牌色）

| Token | 用途 | 色值 |
|-------|------|------|
| 主蓝深 | 页眉色块、深色英雄卡、标题 | `#1F497D` |
| 主蓝亮 | 按钮、卡片左边框、柱状图主色 | `#0C72BB` |
| 品牌蓝 | 分割线、图标、次级装饰 | `#4F81BD` |
| 深蓝2 | 标题文字、序号徽章 | `#004E97` |
| **战果红（新增）** | **浅底核心大数字、环比增长胶囊、正文关键成果词高亮** | **`#D9232E`（备选 `#E53935`）** |
| **五阶递进蓝（新增）** | **规划页左侧模块色块（由深至浅五阶明度递进）** | **`#133962` ➔ `#1E4E87` ➔ `#2E6BB0` ➔ `#8FA3C0` ➔ `#B8C5D6`** |
| 正文灰 | 副标题、PM元数据栏、页脚 | `#999999`（正文次级 `#666666`） |
| 背景色 | 内页底色 | `#FFFFFF` |
| 卡片底 | 内容卡片背景 | `#f5f8fc`（浅冰蓝渐变 `#eef5fc`） |

## 核心工作流

### Step 1：模板背景提取

使用 Python zipfile 从 PPTX 提取背景图到输出目录：

```python
import zipfile, os
pptx_path = '/Volumes/Macintosh HD_Data/Gemini/PPT/模板：2026年XX季度工作述职（姓名）.pptx'
out_dir   = '/Volumes/Macintosh HD_Data/Gemini/PPT/'
with zipfile.ZipFile(pptx_path, 'r') as z:
    media = [f for f in z.namelist() if f.startswith('ppt/media/') and not f.endswith('/')]
    for mf in media:
        data = z.read(mf)
        with open(out_dir + 'tpl_' + os.path.basename(mf), 'wb') as fp:
            fp.write(data)
```

关键文件：
- `tpl_image4.png` → **封面/结语背景**（国泰海通 Logo + 上海天际线）
- `tpl_image3.jpeg` → 备用建筑背景图

### Step 2：PPTX 坐标转 px

EMU 转换公式（9144000×5143500 EMU = 1280×720 px）：

```python
sw, sh = 9144000, 5143500
pw, ph = 1280, 720
def emu_to_px(x,y,cx,cy):
    return round(x*pw/sw,1),round(y*ph/sh,1),round(cx*pw/sw,1),round(cy*ph/sh,1)
```

**封面关键坐标（px）**：

| 元素 | left | top | width | height | 字号 |
|------|------|-----|-------|--------|------|
| 标题区（居中） | 55 | 158 | 1159 | 154 | 50px bold |
| 汇报人 | 519 | 366 | 243 | 56 | 26px |
| 中国·上海 | 388 | 632 | 174 | 48 | 21px |
| 年月 | 730 | 632 | 175 | 48 | 21px |

**结语关键坐标（px）**：

| 元素 | left | top | width | height | 字号 |
|------|------|-----|-------|--------|------|
| 感谢聆听（居中） | 53 | 278 | 1189 | 130 | 36px bold |

### Step 3：HTML 骨架规范

#### 封面/结语 —— 模板原版

以 tpl_image4.png 全覆盖为背景，仅修改汇报人姓名，其余文字保持模板原样。
文字全部用 position:absolute 精确叠放，字体：微软雅黑/Microsoft YaHei，颜色：#fff。

> ⚠️ 封面/结语：**只改汇报人姓名**，其他文字（标题/城市/年月/感谢语）保持模板原样。

#### 内页（S2~S8）—— 模板白底风格

**页眉 HTML**：

```html
<div class="hdr">
  <!-- 左侧品牌色块 113x68px -->
  <div style="width:113px;height:68px;background:linear-gradient(90deg,#1F497D,#0C72BB);flex-shrink:0;display:flex;align-items:center;justify-content:center;">
    <span style="color:#fff;font-size:11px;font-weight:700;letter-spacing:1px;">国泰海通</span>
  </div>
  <span class="ht">章节标题 | SECTION TITLE</span>
  <span class="hn">姓名 | 部门</span>
</div>
```

**内页 CSS**：

```css
.slide{width:1280px;min-height:720px;position:relative;overflow:hidden;background:#fff;}
.hdr{width:100%;height:68px;background:#fff;display:flex;align-items:center;border-bottom:2px solid #4F81BD;}
.hdr .ht{color:#004E97;font-size:13px;font-weight:600;letter-spacing:1px;padding-left:12px;}
.hdr .hn{color:#999;font-size:12px;margin-left:auto;padding-right:20px;}
.ftr{position:absolute;bottom:0;left:0;right:0;height:36px;background:#fff;border-top:1px solid #e0e8f0;display:flex;align-items:center;padding:0 20px;}
.ftr .fo{color:#999;font-size:11px;letter-spacing:1px;}
.ftr .fp{color:#999;font-size:11px;margin-left:auto;}
.bp{padding:22px 48px 24px 48px;height:calc(720px - 68px - 36px);display:flex;flex-direction:column;}
.stitle{display:flex;align-items:center;gap:12px;margin-bottom:16px;flex-shrink:0;}
.stitle .bar{width:5px;height:28px;background:linear-gradient(180deg,#0C72BB,#1F497D);border-radius:3px;}
.stitle h2{font-size:21px;font-weight:700;color:#004E97;letter-spacing:0.5px;}
.stitle .tag{font-size:11px;background:rgba(12,114,187,0.1);color:#0C72BB;border:1px solid rgba(12,114,187,0.3);border-radius:3px;padding:2px 8px;margin-left:8px;font-weight:600;}
.stat-box{text-align:center;background:linear-gradient(135deg,#1F497D,#0C72BB);border-radius:8px;padding:13px 14px;color:#fff;box-shadow:0 4px 12px rgba(12,114,187,0.12);}
.card{background:#f5f8fc;border-radius:6px;border-left:4px solid #0C72BB;padding:15px 18px;display:flex;flex-direction:column;}
.badge{display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;background:#0C72BB;color:#fff;border-radius:50%;font-size:11px;font-weight:700;flex-shrink:0;}
.pfill{height:8px;border-radius:4px;background:linear-gradient(90deg,#1F497D,#0C72BB);}
.flex-fill{flex:1;}

/* 新增：高管工作总览条 (Executive Summary Strip - 避免流水账的首要手段) */
.exec-summary-bar{background:linear-gradient(90deg,#102a45,#1F497D,#0C72BB);border-radius:6px;padding:12px 20px;display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;color:#ffffff;box-shadow:0 3px 10px rgba(0,0,0,0.08);flex-shrink:0;}
.exec-item{display:flex;align-items:center;gap:12px;}
.exec-item .ei-val{font-size:24px;font-weight:800;color:#ffe082;font-family:Arial,sans-serif;line-height:1;}
.exec-item .ei-text{font-size:12px;color:#ffffff;line-height:1.35;}
.exec-divider{width:1px;height:26px;background:rgba(255,255,255,0.25);}

/* 新增：SCQA 专项解构标签 (用于核心专项，取代单纯清单罗列) */
.scqa-box{background:#ffffff;border:1px solid #dce8f5;border-radius:6px;padding:8px 12px;margin-bottom:8px;flex-shrink:0;}
.scqa-tag{font-size:10.5px;font-weight:700;padding:1px 6px;border-radius:3px;margin-right:6px;display:inline-block;}
.tag-s{background:#ffebee;color:#c62828;} /* 问题难点-红 */
.tag-a{background:#e3f2fd;color:#1565c0;} /* 实施方法-蓝 */
.tag-r{background:#e8f5e9;color:#2e7d32;} /* 实施效果-绿 */

/* 新增：板块条块规划组件 (layout_domain_planner - 垂直撑满无下部空洞 + 五阶同色系明度递进) */
.planner-list{flex:1;display:flex;flex-direction:column;justify-content:space-between;gap:12px;margin-bottom:4px;}
.planner-row{flex:1;display:flex;align-items:stretch;gap:16px;}
.planner-tag{width:210px;flex-shrink:0;border-radius:4px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:10px 14px;text-align:center;color:#ffffff;box-shadow:0 2px 6px rgba(0,0,0,0.06);}
.planner-tag.tag-dark,.planner-tag.tag-step-1{background:#133962;}
.planner-tag.tag-navy,.planner-tag.tag-step-2{background:#1E4E87;}
.planner-tag.tag-blue,.planner-tag.tag-step-3{background:#2E6BB0;}
.planner-tag.tag-cyan,.planner-tag.tag-step-4{background:#8FA3C0;color:#ffffff;}
.planner-tag.tag-step-5{background:#B8C5D6;color:#133962;} /* 第5阶浅雾蓝配深藏青字，确保高对比度 */
.planner-tag .tag-badge{font-size:10px;background:rgba(255,255,255,0.2);padding:1px 6px;border-radius:2px;margin-bottom:4px;letter-spacing:0.5px;}
.planner-tag.tag-step-5 .tag-badge{background:rgba(19,57,98,0.12);color:#133962;}
.planner-tag .tag-title{font-size:13.5px;font-weight:700;letter-spacing:0.5px;line-height:1.35;}
.planner-content.dashed-box{flex:1;border:1.5px dashed #4F81BD;border-radius:4px;background:#fbfdff;padding:10px 18px;display:flex;flex-direction:column;justify-content:center;gap:5px;}
.p-item{font-size:12.2px;color:#333333;line-height:1.55;display:flex;align-items:flex-start;}
.p-num{font-weight:700;color:#004E97;margin-right:6px;flex-shrink:0;}

/* 新增：高管极简编号页眉 + 左下角加粗深蓝装饰锚点 (Executive Minimal Header) */
.hdr-exec{width:100%;height:64px;background:#fff;display:flex;align-items:center;justify-content:space-between;padding:0 48px;border-bottom:1.5px solid #4F81BD;position:relative;}
.hdr-exec::after{content:"";position:absolute;left:48px;bottom:-2.5px;width:72px;height:4px;background:#1F497D;}
.hdr-exec .he-title{font-size:24px;font-weight:700;color:#1F497D;letter-spacing:0.5px;display:flex;align-items:baseline;gap:14px;}
.hdr-exec .he-num{font-family:Arial,sans-serif;font-weight:800;color:#1F497D;}
.hdr-exec .he-brand{font-family:Arial,sans-serif;font-size:13px;font-weight:700;color:#7a8a9e;letter-spacing:1.5px;}

/* 新增：双层标题之「一句话成果副标题 + PM元数据栏」 (Sub-headline & Meta Strip) */
.sub-headline-wrap{margin-bottom:14px;flex-shrink:0;}
.sub-headline-title{font-size:19px;font-weight:700;color:#1a2533;letter-spacing:0.3px;line-height:1.35;}
.sub-headline-meta{font-size:11.5px;color:#666666;margin-top:4px;display:flex;align-items:center;gap:14px;}
.sub-headline-meta .meta-sep{color:#cccccc;}
.hl-red{color:#D9232E;font-weight:700;} /* 正文与指标战果红高亮 */

/* 新增：版式A - 常规工作/基本盘稳健运行页 (layout_steady_ops) */
.ops-top-strip{background:#f2f7fd;border:1px solid #d0e1f9;border-radius:8px;padding:10px 24px;display:grid;grid-template-columns:repeat(4,1fr);align-items:center;margin-bottom:14px;flex-shrink:0;}
.ops-kpi-item{display:flex;align-items:center;justify-content:center;gap:12px;border-right:1px solid #bfd4f2;}
.ops-kpi-item:last-child{border-right:none;}
.ops-pie-icon{width:34px;height:34px;border-radius:50%;background:conic-gradient(#1F497D 0% 72%, #8eb4e3 72% 100%);border:2px solid #fff;box-shadow:0 2px 5px rgba(31,73,125,0.15);flex-shrink:0;}
.ops-kpi-label{font-size:13px;font-weight:700;color:#333;margin-bottom:2px;}
.ops-kpi-val{font-size:22px;font-weight:800;color:#D9232E;font-family:Arial,sans-serif;line-height:1.1;}
.ops-kpi-unit{font-size:13px;font-weight:700;color:#333;margin-left:2px;}
.ops-3col-grid{flex:1;display:grid;grid-template-columns:repeat(3,1fr);gap:16px;align-items:stretch;margin-bottom:12px;}
.ops-col-card{background:#f4f8fd;border:1px solid #d6e4f5;border-radius:6px;display:flex;flex-direction:column;overflow:hidden;}
.ops-col-hdr{background:linear-gradient(90deg,#1F497D,#2E6BB0);color:#ffffff;font-size:14.5px;font-weight:700;text-align:center;padding:8px 12px;letter-spacing:1px;clip-path:polygon(8px 0,100% 0,calc(100% - 8px) 100%,0 100%);margin:6px 10px 4px 10px;border-radius:2px;}
.ops-col-body{padding:8px 14px 12px 14px;font-size:11.5px;color:#333;line-height:1.55;flex:1;display:flex;flex-direction:column;gap:6px;}
.ops-bottom-pills{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;flex-shrink:0;}
.ops-pill-card{background:#f8fbff;border:1px solid #dce8f5;border-radius:6px;padding:6px 14px;display:flex;align-items:center;justify-content:space-between;}
.ops-pill-tag{background:#1F497D;color:#fff;font-size:11.5px;font-weight:700;padding:3px 12px;border-radius:3px;}
.ops-pill-stat{font-size:12px;color:#333;font-weight:600;}

/* 新增：版式B - 3浅1深非对称KPI顶栏 + 2x2能力建设矩阵 (layout_3light_1dark_matrix) */
.kpi-3l1d-grid{display:grid;grid-template-columns:1fr 1fr 1fr 0.95fr;gap:14px;margin-bottom:16px;flex-shrink:0;}
.kpi-light-card{background:linear-gradient(135deg,#eef5fc,#f7fbff);border:1px solid #d5e4f5;border-left:4px solid #0C72BB;border-radius:6px;padding:10px 16px;display:flex;flex-direction:column;justify-content:space-between;}
.kpi-light-card .kl-title{font-size:13px;font-weight:700;color:#1a2533;}
.kpi-light-card .kl-num-row{display:flex;align-items:baseline;justify-content:space-between;margin:4px 0;}
.kpi-light-card .kl-val{font-size:30px;font-weight:800;color:#D9232E;font-family:Arial,sans-serif;line-height:1;}
.kpi-light-card .kl-unit{font-size:12.5px;font-weight:700;color:#333;}
.kpi-light-card .kl-sub{font-size:11px;color:#666666;}
.kpi-dark-card{background:linear-gradient(135deg,#133962,#1F497D);border-radius:6px;padding:10px 16px;color:#ffffff;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 4px 12px rgba(19,57,98,0.18);}
.kpi-dark-card .kd-title{font-size:13px;font-weight:700;color:#e0edff;}
.kpi-dark-card .kd-val{font-size:32px;font-weight:800;color:#ffffff;font-family:Arial,sans-serif;line-height:1.05;margin:4px 0;}
.kpi-dark-card .kd-sub{font-size:11px;color:rgba(255,255,255,0.75);}
.matrix-2x2-grid{flex:1;display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:14px;align-items:stretch;}
.matrix-cap-card{border:1.5px dashed #7fa6d6;border-radius:6px;background:#fbfdff;display:flex;flex-direction:column;overflow:hidden;}
.matrix-cap-hdr{background:linear-gradient(90deg,#dceaf9 0%,#eef5fc 65%,#ffffff 100%);border-bottom:1px solid #d0e1f5;padding:7px 14px;display:flex;align-items:center;justify-content:space-between;border-left:4px solid #0C72BB;}
.matrix-cap-hdr .mc-title{font-size:14px;font-weight:700;color:#004E97;display:flex;align-items:center;gap:6px;}
.matrix-cap-hdr .mc-slogan{font-size:11.5px;font-style:italic;font-weight:600;color:#1F497D;}
.matrix-cap-body{padding:10px 14px;font-size:11.8px;color:#333;line-height:1.58;display:flex;flex-direction:column;gap:6px;flex:1;justify-content:center;}

/* 新增：版式C - 一深一浅双英雄数据卡 + 环比红胶囊 + 星标里程碑 (layout_dual_hero) */
.dual-hero-grid{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-bottom:14px;flex-shrink:0;}
.hero-card-dark{background:linear-gradient(135deg,#133962,#1E4E87);border-radius:8px;padding:14px 20px;color:#ffffff;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 4px 14px rgba(19,57,98,0.16);}
.hero-card-dark .hd-top{display:flex;align-items:baseline; gap:12px;}
.hero-card-dark .hd-name{font-size:15px;font-weight:700;color:#ffffff;}
.hero-card-dark .hd-tag{font-size:11.5px;color:#cbe0ff;}
.hero-card-dark .hd-main-val{font-size:40px;font-weight:800;color:#ffffff;font-family:Arial,sans-serif;line-height:1.1;margin:6px 0;}
.hero-card-dark .hd-main-unit{font-size:15px;font-weight:700;margin-left:6px;}
.hero-card-dark .hd-footer{border-top:1px solid rgba(255,255,255,0.2);padding-top:8px;display:grid;grid-template-columns:1fr 1fr;font-size:12px;color:#e0edff;}
.hero-card-dark .hd-footer b{font-size:16px;color:#ffffff;margin-left:6px;}
.hero-card-light{background:#f3f7fc;border:1px solid #d0e1f5;border-radius:8px;padding:14px 20px;display:flex;flex-direction:column;justify-content:space-between;}
.hero-card-light .hl-main-row{display:flex;align-items:center;justify-content:space-between;margin:4px 0;}
.hero-card-light .hl-val{font-size:38px;font-weight:800;color:#D9232E;font-family:Arial,sans-serif;line-height:1;}
.hero-card-light .hl-unit{font-size:14px;font-weight:700;color:#D9232E;margin-left:4px;}
.growth-pill{background:#D9232E;color:#ffffff;font-size:11.5px;font-weight:700;padding:4px 12px;border-radius:16px;line-height:1.2;text-align:center;box-shadow:0 2px 6px rgba(217,35,46,0.25);}
.hero-card-light .hl-sub-list{border-top:1px solid #dce8f5;padding-top:6px;display:flex;flex-direction:column;gap:3px;font-size:11.5px;color:#444;}
.hero-card-light .hl-sub-row{display:flex;justify-content:space-between;}
.star-milestone-box{flex:1;border:1px dashed #8eb4e3;border-radius:6px;background:#fbfdff;padding:12px 16px;display:flex;flex-direction:column;justify-content:space-around;gap:8px;}
.star-sec-title{display:flex;align-items:center;gap:8px;font-size:13px;font-weight:700;color:#004E97;margin-bottom:3px;}
.star-icon{width:18px;height:18px;border-radius:50%;background:#1F497D;color:#fff;font-size:10px;display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;}

/* 新增：版式D - AI智能体双栏卡 + 底部原生CSS柱状图看板 (layout_ai_bar_chart) */
.ai-top-2col{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:14px;flex-shrink:0;}
.ai-agent-card{border:1.5px dashed #7fa6d6;border-radius:6px;background:#fbfdff;overflow:hidden;display:flex;flex-direction:column;}
.ai-agent-hdr{background:linear-gradient(90deg,#0C72BB,#2E6BB0);color:#ffffff;font-size:14.5px;font-weight:700;padding:8px 16px;display:flex;align-items:center;gap:8px;}
.ai-agent-body{padding:10px 16px;font-size:11.8px;color:#333;line-height:1.55;display:flex;flex-direction:column;gap:6px;flex:1;}
.ai-sub-label{font-size:12.5px;font-weight:700;color:#1F497D;margin-top:2px;}
.ai-chart-panel{flex:1;background:#f5f9fe;border:1px solid #dce8f5;border-radius:6px;padding:10px 20px;display:flex;flex-direction:column;justify-content:space-between;}
.ai-chart-badge{background:#1F497D;color:#ffffff;font-size:12.5px;font-weight:700;padding:4px 14px;border-radius:3px;align-self:flex-start;clip-path:polygon(0 0,100% 0,calc(100% - 8px) 100%,0 100%);}
.ai-chart-groups{flex:1;display:grid;grid-template-columns:1.2fr 1fr;gap:32px;align-items:end;padding:8px 12px 4px 12px;}
.bar-group{display:flex;flex-direction:column;height:100%;justify-content:space-between;}
.bar-group-title{font-size:12px;font-weight:700;color:#1F497D;text-align:center;margin-bottom:6px;}
.bar-items-row{display:flex;align-items:flex-end;justify-content:space-around;height:110px;border-bottom:1.5px solid #8FA3C0;padding:0 10px;}
.bar-col{display:flex;flex-direction:column;align-items:center;gap:4px;}
.bar-val{font-size:12px;font-weight:800;color:#1a2533;font-family:Arial,sans-serif;}
.bar-pillar{width:38px;background:linear-gradient(180deg,#0C72BB,#1F497D);border-radius:3px 3px 0 0;}
.bar-lbl{font-size:11px;color:#555;margin-top:4px;text-align:center;}
.bar-group-foot{font-size:11px;color:#555;text-align:center;margin-top:6px;font-weight:600;}

/* 新增：难点与建议对照组件 (layout_challenge_solution - 垂直撑满居中) */
.stitle-banner{display:flex;align-items:center;gap:14px;margin-bottom:18px;flex-shrink:0;}
.stitle-banner .badge-num{width:42px;height:32px;background:#004E97;color:#ffffff;font-size:19px;font-weight:700;display:flex;align-items:center;justify-content:center;border-radius:4px;}
.stitle-banner h2{font-size:21px;font-weight:700;color:#004E97;letter-spacing:0.5px;}
.cs-container{flex:1;display:flex;flex-direction:column;justify-content:space-between;gap:18px;margin-bottom:6px;}
.cs-row{flex:1;display:grid;grid-template-columns:1fr 1.35fr;gap:18px;align-items:stretch;}
.cs-box{display:flex;align-items:stretch;background:#f7faff;border:1px solid #dce8f5;border-radius:4px;overflow:hidden;box-shadow:0 2px 6px rgba(12,114,187,0.03);}
.cs-pain{border-left:4px solid #1F497D;}
.cs-sol{border-left:4px solid #0C72BB;background:#fdfefe;}
.v-badge{width:38px;background:#004E97;color:#ffffff;display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:700;line-height:1.35;letter-spacing:1px;flex-shrink:0;padding:6px 0;text-align:center;}
.v-badge-sol{background:#0C72BB;}
.cs-text{padding:14px 18px;flex:1;display:flex;flex-direction:column;justify-content:center;}
.cs-title{font-size:13.8px;font-weight:700;color:#004E97;margin-bottom:6px;line-height:1.4;}
.cs-desc{font-size:12px;color:#444444;line-height:1.6;}
.cs-bullet-list{margin:0;padding-left:16px;font-size:12px;color:#444444;line-height:1.6;}
.cs-bullet-list li{margin-bottom:4px;}
```

### Step 4：截图嵌入规范

用户提供系统截图时，先将图片 cp 到 HTML 同目录，再使用左指标/右截图双栏布局：
- 比例：`grid-template-columns: 1fr 1.6fr`
- 截图容器：`border-radius:10px; box-shadow:0 4px 20px rgba(0,60,120,0.15); border:1px solid rgba(12,114,187,0.15)`
- 来源标注：`数据来源：XXX平台 YYYY-MM ~ YYYY-MM`（10px #999）

> ⚠️ 截图与 HTML 文件须在**同一目录**，使用相对路径。

### Step 5：大文件写入（绕过工具长度限制）

HTML > 10KB 时，**必须用 run_command + Python** 写入，禁止直接用工具参数传递超长字符串：

```bash
python3 /tmp/write_ppt.py
# write_ppt.py 内容：
# html = """..."""
# with open('/path/to/output.html','w',encoding='utf-8') as f: f.write(html)
```

### Step 6：HTML 转 PDF 规范

本技能支持通过 Playwright 渲染引擎，将生成的 HTML 页面高保真地转换输出为 PDF 矢量文档。

#### 转换机制
1. **高保真矢量导出**：自动在页面注入 `@page { size: 1280px 720px; margin: 0; }` 并规范 html/body padding，严格执行 `1 slide = 1 page` 打印映射，**彻底消除首尾及中间空白溢出页**。
2. **运行命令**：
```bash
python3 /Users/wujin/.workbuddy/skills/debrief-ppt-maker/scripts/convert_html.py /path/to/slide.html
```

---

## 措辞平实化规范（Plain Wording Rules · 2026-12-07 用户定稿）

> 述职语言须**平实、务实、可验证**，避免口号式、军事化修辞。数字与事实自带说服力，不需要形容词加码。生成任何标题、标签、副标题、KPI 卡与总览条文案前，先按此表过滤。**本规范优先级高于下方叙事法则中的示例话术。**

### 一、禁用词 → 平实替换对照表

| 禁用表述 | 平实替换 | 适用位置 |
|---|---|---|
| 核心战役攻坚 / 攻坚战役 / 硬仗 | 核心专项 | 目录模块标题、总览条 |
| 主刀（主刀攻坚 / 主刀XX） | 牵头实施 / 落实 / 完成 | 角色标签、副标题、ht-tag |
| 破局 / 破局XX | 解决 / 在窗口期内完成 | 卡片标题、讨论页 |
| 收官 / 全量收官 / 专项收官 | 收尾 / 完成 | QFII、迁移、版本页标题与表格 |
| 打法 / 攻坚战法 / 破局战法 | 方法 / 实施方案 | AI 页、目录 desc、卡片标题 |
| 护航 / 保驾 | 核实 / 保障 | 卡片标题 |
| 一屏定调 / 定调 | 总体概览 | 页眉 ht-tag |
| 战果总览 / 一句话战果 | 工作总览 / 一句话成果 | 目录页眉、副标题 |
| 「0 中断 · 0 投诉 · 0 误差」 | 「无中断 · 无投诉 · 无误差」 | SCQA 收口、takeaway |
| 痛点卡点（标签） | 问题难点 | `.tag-s` |
| 终局价值（标签） | 实施效果 | `.tag-r` |
| 消防员/领航员 等职业比喻 | 从被动催问进度转向看板前置暴露风险 | 副标题、正文 |

### 二、标准个人角色标签（定稿）

`牵头统筹` / `牵头实施` / `牵头主责` / `负责实施` —— 禁用「主刀攻坚」「主刀XX」。

### 三、SCQA 标签定稿

`.tag-s`=**问题难点**（红）｜`.tag-a`=**实施方法**（蓝）｜`.tag-r`=**实施效果**（绿）。

### 四、定稿自查

交付前全文 `grep` 检查 `战役|攻坚|主刀|破局|收官|护航|打法|战果|一屏定调|终局|痛点卡点` → 应为 0 处（HTML 注释同步清理）。注意 pypdf 抽取 PDF 文本时字形会映射为部首形（心→⼼、金→⾦），按原字检索会误判未替换，须用部首形复核。

---

## 避开流水账：高手级叙事法则 (Anti-Ledger Protocol)

述职不是“工作日记罗列”，而是证明“业务价值沉淀与组织影响力”。必须严格遵循以下五大叙事法则，**且全篇措辞同时遵循上方「措辞平实化规范」**：

### 法则一：结论先行与双模标题体系（Headline & Sub-headline Rule）
- ❌ **禁止使用空泛模块标题或冗长带冒号的单行标题**：如“核心业务专项一”、“系统优化”，或把长串副标题硬塞进同一个 `<h2>` 导致折行拥挤。
- ✅ **支持两种标准标题模式（按单页信息密度择一使用）**：
  1. **精简标题模式（2026Q3 个人述职定稿）**：`stitle h2` 与卡片标题保持极简短语（如 `集中交易去历史查询`、`产品经理个人驾驶舱`），不带冒号副标题，成果/判断句下沉到正文 `stat-box`、SCQA 卡片与 `list-item`。
  2. **高管双层标题模式（部门/专项述职推荐）**：
     - **一级页眉（`.hdr-exec`）**：左上角 `02  深图一体化投资管理平台`（序号 + 精简模块名），右上角 `GUOTAIHAITONG`，底部分割线左端带 72px 加粗深蓝装饰锚点；
     - **二级成果副标题（`.sub-headline-title`）**：页眉正下方首行用 19px 黑体直接抛出一句话核心成果（如 `项目三季度完成116项需求，同步推进四大能力建设` 或 `商品期货期权累计成交130亿元，债券做市日均5亿元、环比+100%`）；
     - **三级 PM 元数据栏（`.sub-headline-meta`）**：紧跟一行浅灰小字锚定统计边界与总目标（如 `截至时间：2026/9/30  |  年度目标实现：80%`）。

### 法则二：高管工作总览条（Executive Summary Strip）
- 在 S2 目录页顶部，必须设置一条深蓝渐变色高管总览横幅（`.exec-summary-bar`）。
- 提炼 4 个金黄大字核心指标锚点（如 `4大核心专项`、`75项需求平稳推进`、`近100%核心下游适配`、`约28倍 AI追溯提速`），在汇报第 2 页的前 15 秒内直接定调。**锚点数字必须可回溯到源文档，且“100%”仅当全集事实成立时可用（否则用“近100%”）；需求总量含在途时写“平稳推进/闭环管理”，禁止写“全流程上线”。**

### 法则三：SCQA 模型拆解（SCQA Card）
- 专项严禁平铺需求清单，必须使用 SCQA 结构卡片（`.scqa-box`）：
  - **问题难点（红标 `.tag-s`）**：老系统负荷冗余、多系统耦合严重、信创受阻等关键阻碍；
  - **实施方法（蓝标 `.tag-a`）**：统一收口清算侧、双链路拉齐、三方协同机制；
  - **实施效果（绿标 `.tag-r`）**：**“业务无中断 · 客户无投诉 · 数据无误差”**等可验证结果。

### 法则四：管理与生产力范式跃迁（Paradigm Shift）
- **驾驶舱叙事**：突出认知对比——**从被动催问进度转向看板前置暴露风险**（提前 2~3 周）；禁用「消防员/领航员」等职业比喻。
- **AI 生产力叙事**：不谈个人小账，谈**“工程质量红线制度化”**（如链接门禁、双检护栏、状态感知幂等）与端到端自动化流水线，证明个人经验已沉淀为团队基础设施。

### 法则五：指标对比与归因（Attribution & Multiplier）
- 突出倍率反差（如：`85s ➔ 3s（提速约 28 倍）`、`冷加载 58s ➔ 22s（降幅约62%）`、`旧历史库 8.8T ➔ 1.8T（-79.5%）日均压降 70%+`、`手工轮次 -60%`）。**倍率必须验算：提速倍数 = 旧值 ÷ 新值（85÷3≈28），降幅 =（旧−新）÷旧（58→22 降幅 62.07%，写“约62%”而非63%），严禁凭直觉夸大（如把 85s→3s 写成“100 倍+”），否则评审一算即穿帮。**
- 效能度量指标必须给出根本归因（架构解耦减少返工 + 驾驶舱前置暴露 + AI流水线消除损耗）。

### 核心专项「少字多图」规范（2026-12-09 用户定稿 · ① 模块 P03~P06 强制）

> 用户反馈：核心专项文字太多，能用图表示的一律用图、少用文字。**每个专项页正文区禁用大段 `list-item` 堆砌**，改用下方 5 类纯 CSS 图示组件组合。已落地 Q4 四页，可复用资产已固化到 SKILL（见下方「复用资产」）。

**通用结构（每页两栏 viz-grid）**
- 顶部保留：页眉 + 一句话成果副标题（`sub-headline-title`）+ 3浅1深 KPI 顶栏（`kpi-3l1d-grid`）——数字锚点不动。
- 正文区：`<div class="viz-grid">` 两栏，左栏主实施/链路、右栏（`viz-card dark` 左边框 #1F497D）主协同/治理/效果。
- 每栏骨架：`h4`（badge+精简标题）→ `viz-sec` 小标题 → 图示组件 → `viz-chips` 关键词 → `viz-concl` 结论条（`margin-top` 不设 auto，靠 `viz-card` 的 `justify-content:space-around` 均匀铺开，避免下半部空洞）。
- CSS 组件统一追加在第二个 `</style>` 前，标记 `/* VIZ-COMPONENTS · 核心专项少字多图 */`，幂等注入。

**复用资产（2026-12-09 固化，后续季度直接套用）**
- `references/viz_components.css`：5 类组件的最终 CSS（含 `space-around` 均匀分布、结论条不设 `margin-top:auto` 的定稿间距）。由脚本幂等注入到第二个 `</style>` 前。
- `references/viz_samples/*.html`：Q4 四页的 viz-grid 实战片段（p03 保证金 / p04 两融货基与大宗还款 / p05 QFII / p06 Y核心数据迁移），**仅作结构参考**，数字/措辞必须按当季源 md 重写。
- `scripts/viz_helper.py`：注入 + 替换工具。① 只注入 CSS：`python viz_helper.py --html <述职.html> --css-only`；② 替换某页正文：`--slide 3 --body-file p03.html`（`--slide` 与 `--body-file` 顺序一一对应，可多次传）；③ 先 `--dry-run` 验证页边界再落版。首次改动自动备份 `*.bak.viz`。页定位依赖 `<!-- ==== SLIDE n: ==== -->` 注释与页脚条 `<div style="background: #EEF4FB;`，换母版时先 dry-run 确认。

**5 类图示组件（按内容选型，每页组合 2~4 类）**

| 组件 class | 适用内容 | Q4 示例 |
|---|---|---|
| `.viz-flow` + `.viz-node`(.hi/.ok/.warn) + `.viz-arw` | 链路、优先级、因果传递、系统流转 | 保证金取值优先级（个性化−1→证券级→公司兜底 0.8）；低延时→集中交易→集中清算 |
| `.viz-tl` + `.viz-tls` + `.viz-dot`(.done/.run/.next) | 时间轴、分期梯队、里程碑 | 保证金一周窗口 11/22→11/30；QFII 一期~个微六节点；货基六批次 |
| `.viz-bars` + `.viz-br/.viz-bl/.viz-bt/.viz-bf(.soft/.mist)/.viz-bv` | 分布、占比、多分类数量对比 | 三条主线 6/3/3；四系统 9/3/1/1 |
| `.viz-mat` + `.viz-mc` | 并列清单（6 项内）、能力矩阵 | 六类迁移数据；五位一体台账 6 格 |
| `.viz-chips` + `.viz-chip`(.hot/.ok/.gold) | 关键词、口径、难点标签 | 6 系统名、N12(8) 口径、实施效果 |

**铁律**
1. **数字只减不增、口径不变**：图示里的数字必须与源 md / KPI 卡同源；分布条分段之和 = 总数（如四系统 9+3+1+1=14 对应 **14 Story**，不可误标为 10 需求——Q4 曾踩此坑并已修正）。
2. **文字下沉为关键词**：原 `list-item` 的长句拆成 `viz-node .vs` 短标签或 `viz-chip`，单组件文字 ≤ 两行；结论/效果统一收进 `viz-concl`。
3. **配色遵循对比度规范**：深蓝节点 `.hi` 内数字用 `#ffe082` 金、说明用半透明白；浅底 `.ok` 用 `#2e7d32`、`.warn` 用 `#b26a00`；分布条红字 `#D9232E` 仅用于数值。
4. **措辞平实化**：图示标签同样过「禁用词对照表」，用"收口/完成/实施效果"而非"攻坚/收官/战果"。
5. **校验**：重导 PDF 后逐页目视无溢出/重叠，正文区 0 处大段 `list-item`（页面底部的实施节奏横条可保留）。
6. **新增专项页取数（2026-12-09 Q4 去历史查询专项实证）**：新专项的史诗数字用 `epic-statistics` 实取（`$PY ~/.workbuddy/skills/epic-statistics/scripts/epic_stats.py <史诗编号> --json`，约 45s），KPI 顶栏取「需求数量 / 记录数量(Story) / 涉及系统数量」；**状态里的「终止」是记录层历史状态、不等同于专项取消**——用户确认该史诗本季全部收尾时，深蓝卡写"全部收尾 ✅"、脚注注明口径，不写"在途/未完成"。分布条取系统分布 top5，其余合并；矩阵取 Q3 沉淀的表级适配数据（需与 md 同源）。插入新页务必联动：目录① pills +1 与标题区间顺延、后续页脚 `NN/总页数` 与 `ht-num` 全 +1、压轴讨论页 logo-box 章节号单独 +1。
7. **史诗数字必须 kjpt 交叉复核后再上版（2026-12-09 PG202204-0259 漏统计实证）**：大宽表会漏需求——PG202204-0259 宽表仅 10 需求 / 14 Story / 4 系统，kjpt 实有 12 需求（漏 2 条信管系统需求 R2607300056/R2607300060），修正后为 **12/16/5**、系统分布补"信用业务管理 2"。**任何史诗上版前，用 `mcp__kjptai__query_requirement`（`searchKey`= epic 标题关键词如"Y核心系统内切"或 `epicIds`）核对需求清单，与宽表取并集**，差异逐条查 `demandId` 确认史诗归属/系统。改动某一个史诗数字时，务必全篇联动：该专项页 KPI 顶栏/标题/takeaway/分布条/芯片/口径条 + 目录页史诗合计 KPI（如 34/62→36/64）+ 难点讨论页系统数 + md 概述/速览表/专项章/看板表/明细/归因/规划/挑战 所有提及处，改完 grep 旧数字确认 0 残留。

### 非专项页「减字增图」扩展规范（2026-12-12 用户定稿 · ②/③/④ 模块适用）

> 继核心专项实现少字多图后，②/③/④ 模块同样遵循"能用图表示不用表格/长句、文字只留关键结论"的原则，提升全篇视觉吸引力：

1. **需求指标看板页（② 模块）**：采用**双图并排**（`grid-template-columns: 1fr 1.4fr`）——左栏放「全年受理需求趋势（Q1–Q4）」柱状图（进行时季度用红色虚线边框标示），右栏放「当季版本排期交付分布」柱状图；底部口径说明压缩为 1 行，删去柱状图下方重复数字脚注。
2. **版本集成发布页（② 模块）**：右侧「与上季同口径对比」**禁用纯文字表格**，改用**上季 vs 本季双向对比条形图 + 变化幅度胶囊**（版本数 / 发版次数 / 单版平均次数），结论收口为 1 句前置管控要点。
3. **AI 技能与知识治理页（③ 模块）**：提效模块配**横向耗时对比条**（如传统手工长条 vs AI 流水线短条）+ 4 步方法芯片；底部知识治理卡片用**双栏结构**（左：一级分类芯片；右：分季入库三阶段流程链），避免纯文本留白。
4. **后续工作规划页（④ 模块 · 五阶递进蓝）**：右侧 5 个虚线框**禁用 `1) ... 2) ...` 长句堆砌**，按内容选型为微图表与角色卡片：
   - 专项上线类 → 3 节点迷你流程链（`.viz-flow`）；
   - 分支收口/续跑类 → 主干收口 vs 续跑双栏卡；
   - 规模盘点/迁移类 → **横向堆叠占比条**（盘点结构分布 + 接管状态分布）；
   - 团队推广/驾驶舱类 → 产品 / 开发 / 测试 **三角色视图卡片** + 绩效导向高亮卡。
5. **核心专项防重复精简**：① 模块底部总结横条仅提炼交付节奏与核心结论，不逐字重复上方时间轴/流程图已有节点；驾驶舱页同步保持与系统实际一致的 Tab 数（如 `8 Tab`，含缺陷明细面板）。

---

## 标准页面清单与精选版式库

四大模块固定顺序：**① 核心专项 → ② 需求指标与交付实证 → ③ 数字化与效能治理 → ④ 后续规划与难点讨论**（2026-12-08 用户定稿，见文首「内容展开顺序规范」）。标准为 10~14 页高光体系，支持按内容灵活组合（Q3 实战 13 页；Q4 实战 14 页——2026-12-09 先删除与前四页重复的史诗量化看板页、再补入「集中交易去历史查询专项」页，核心专项扩为 5 个）。

> 表中"S 编号"为**模块内版式速查编号**；自动化脚本 `quarter_config.json` 的 `kpi_page=7` / `release_page=8` 落位已符合新顺序（指标在前、数字化顺延其后），无需调整。

| 模块 | 页 | 类型 | 推荐版式 | 叙事重点 |
|------|----|------|---------|---------|
| — | S1 | 封面 | 原版封面 | `tpl_image4.png` + 极简大标题 + 汇报人/部门/日期（**不加定调副标题**） |
| — | S2 | 目录与总览 | **极简目录 + 工作总览条 (`agenda-clean-grid`)** | 顶部 4 大核心指标 + 中部四大模块极简章节导航（不提前剧透长段正文，避免二次阅读疲劳） |
| ① 核心专项 | S3 | 核心专项①（全景交付） | **`layout_3light_1dark_matrix` KPI 顶栏 + 图示正文（viz-grid）** | **3浅1深非对称KPI顶栏（红字高亮+深蓝目标卡）+ 正文改用流程链/时间轴/矩阵图示（少字多图，见「核心专项少字多图规范」）** |
| ① 核心专项 | S4 | 核心专项②（业务成果） | **`layout_dual_hero` KPI 顶栏 + 图示正文（viz-grid）** | **一深一浅双数据卡 + 正文改用分布条/流程链/芯片图示（少字多图，见「核心专项少字多图规范」）** |
| ① 核心专项 | S4b | **核心专项③~⑤**（数量按当季实际） | **`layout_3light_1dark_matrix` / `layout_dual_hero` KPI 顶栏 + viz-grid 图示正文** | **每个专项 1 页，版式同上；2026-12-09 Q4 扩为 5 个专项（保证金 / 两融还款 / QFII / 去历史查询 / Y内切）。新增专项页后：目录①模块 pills +1、标题区间 P03~P0N 顺延、后续所有页脚与章节号 +1、全篇总页数 +1** |
| ② 需求指标与交付实证 | S7 | 本季度需求指标看板 | **数据看板与机制归因** | 需求平稳流动 + 流动效率 + 根本归因（页面标题 2026-11-11 定稿）；**由 `build_quarter_pages.py --quarter` 按季度配置自动生成** |
| ② 需求指标与交付实证 | **S8 (新增)** | **版本集成发布情况** | **4 KPI + 月度双系列柱状图 + 系统分布 + 月度明细卡 + 口径脚注** | 与 S7 同属目录「需求指标与交付实证」模块；数据取全连接文档中心《各系统发版汇总》在线文档，规则见下方专章（2026-11-11 新增）；**与 S7 同由一条命令生成** |
| ② 需求指标与交付实证 | S8b | **核心史诗量化看板**（可选，默认省略） | 总览表 + 系统分布 + 明细 + 数据解读 + 口径边界 | 大宽表 `epic-statistics` 实取，紧接版本发布之后；**2026-12-09 用户定稿：当史诗数字已在前面专项页 KPI 顶栏/图示中出现时视为重复、默认省略此页**（Q4 即因此删除）。仅当史诗维度有独立增量洞察（如跨专项对比、资源分布）才保留 |
| ③ 数字化与效能治理 | S5 | 数字化实践（个人驾驶舱） | **管理范式跃迁三栏卡** | 冷加载 -62% + 过去vs现在对比 + 3 级穿透 |
| ③ 数字化与效能治理 | S6 | AI 生产力 | **`layout_ai_bar_chart` / 流水线双栏** | **上半部「技术架构+业务场景」双智能体卡 + 下半部原生CSS柱状图（规模+同比增幅）** |
| ④ 后续规划与难点讨论 | **S9 (战略)** | **后续工作规划** | **`layout_domain_planner` (五阶递进蓝)** | **实战还原：五阶同色系渐变模块色卡 + 虚线编号推进路线图** |
| ④ 后续规划与难点讨论 | **S10 (压轴讨论)** | **难点创新点讨论** | **`layout_discuss_qa`（置于后续工作规划之后）** | **实战还原：左「难点1/2」（蓝字标题+1/2分点）+ 右「建议」（向团队/领导提建设性方案，自然衔接Q&A）** |
| — | S12 | 结语 | 原版结语 | `tpl_image4.png` + 感谢聆听居中 |

### 高级版式 HTML 骨架速查

#### 1. 高管工作总览条 (`exec-summary-bar`)
```html
<div class="exec-summary-bar">
  <div class="exec-item">
    <div class="ei-val">3 大</div>
    <div class="ei-text"><b>核心专项</b><br>去历史查询 / 两融流转 / Y内切</div>
  </div>
  <div class="exec-divider"></div>
  <div class="exec-item">
    <div class="ei-val">73 项</div>
    <div class="ei-text"><b>需求平稳推进</b><br>全流程闭环管理，业务无中断</div>
  </div>
  <div class="exec-divider"></div>
  <div class="exec-item">
    <div class="ei-val">近100%</div>
    <div class="ei-text"><b>核心下游适配率</b><br>300+ 表梳理，信创干净基线</div>
  </div>
  <div class="exec-divider"></div>
  <div class="exec-item">
    <div class="ei-val">约28倍</div>
    <div class="ei-text"><b>AI 源码追溯提速</b><br>85s ➔ 3s，全链路闭环</div>
  </div>
</div>
```

#### 2. SCQA 解构卡片 (`scqa-box`)
```html
<div class="scqa-box">
  <span class="scqa-tag tag-s">问题难点</span>
  <span style="font-size:11.5px; color:#c62828;">老系统日终负荷沉重，外围 16 系统耦合严重，信创改造动弹不得。</span>
</div>
<div class="scqa-box">
  <span class="scqa-tag tag-r">实施效果</span>
  <span style="font-size:11.5px; color:#2e7d32;"><b>业务无中断 · 客户无投诉 · 数据无误差</b>，为信创切换清除主要障碍。</span>
</div>
```

#### 3. 板块条块规划矩阵 (`layout_domain_planner` —— 五阶递进蓝)
```html
<div class="planner-list">
  <!-- 从 tag-step-1 到 tag-step-5 实现同色系由深至浅五阶明度递进 -->
  <div class="planner-row">
    <div class="planner-tag tag-step-1">
      <span class="tag-badge">核心业务域</span>
      <span class="tag-title">深图<br>一体化投资管理平台</span>
    </div>
    <div class="planner-content dashed-box">
      <div class="p-item"><span class="p-num">1)</span> 推进商品期货期权全量业务迁移，年内实现商品业务估值单轨运行。</div>
      <div class="p-item"><span class="p-num">2)</span> 推进沪深北非竞价业务技术研发，达到O32替代上线标准。</div>
    </div>
  </div>
</div>
```

#### 4. 难点与对策对照 (`layout_challenge_solution`)
```html
<div class="stitle-banner">
  <div class="badge-num">08</div>
  <h2>重点难点与改进反思</h2>
</div>
<div class="cs-container">
  <div class="cs-row">
    <div class="cs-box cs-pain">
      <div class="v-badge">难<br>点<br>1</div>
      <div class="cs-text">
        <h4 class="cs-title">去历史查询下游系统庞大，跨部门协同壁垒高</h4>
        <p class="cs-desc">历史数据迁移涉及 16 个外围系统、300 余张数据表...</p>
      </div>
    </div>
    <div class="cs-box cs-sol">
      <div class="v-badge v-badge-sol">建<br>议</div>
      <div class="cs-text">
        <ul class="cs-bullet-list">
          <li><b>以机制打破部门壁垒：</b>建立“跟踪邮件 + 在线文档 + 逐系统提醒”机制...</li>
        </ul>
      </div>
    </div>
  </div>
</div>
```

#### 5. 3浅1深非对称KPI顶栏 + 2×2能力建设矩阵 (`layout_3light_1dark_matrix`)
```html
<div class="sub-headline-wrap">
  <div class="sub-headline-title">项目三季度完成116项需求，同步推进四大能力建设</div>
  <div class="sub-headline-meta">
    <span>截至时间：2026/9/30</span><span class="meta-sep">|</span><span>年度目标实现：80%</span>
  </div>
</div>
<div class="kpi-3l1d-grid">
  <div class="kpi-light-card">
    <div class="kl-title">业务需求</div>
    <div class="kl-num-row"><span class="kl-val">116</span><span class="kl-unit">项</span></div>
    <div class="kl-sub">覆盖交易、销售、运营、对客与协同项目</div>
  </div>
  <!-- 其余 2 个 kpi-light-card 略 -->
  <div class="kpi-dark-card">
    <div class="kd-title">年度目标实现</div>
    <div class="kd-val">80%</div>
    <div class="kd-sub">目标完成时间：2026/12</div>
  </div>
</div>
<div class="matrix-2x2-grid">
  <div class="matrix-cap-card">
    <div class="matrix-cap-hdr">
      <span class="mc-title"><span class="badge">01</span> 销售交易重塑</span>
      <span class="mc-slogan">全面提升跨部门协同效能与平台化服务能力</span>
    </div>
    <div class="matrix-cap-body">
      <div>▪ <b>投标分销自研信创二期上线：</b>8月6日，债券投标分销模块移动端功能上线，<span class="hl-red">启动灰度试运行</span>。</div>
    </div>
  </div>
</div>
```

#### 6. 一深一浅双英雄数据卡 + 环比红胶囊 (`layout_dual_hero`)
```html
<div class="dual-hero-grid">
  <!-- 左：深蓝实心英雄卡 -->
  <div class="hero-card-dark">
    <div class="hd-top"><span class="hd-name">商品期货期权</span><span class="hd-tag">完成2家期货公司业务迁移并展业</span></div>
    <div><span style="font-size:12px;color:#cbe0ff;">累计成交金额</span><div class="hd-main-val">130<span class="hd-main-unit">亿元</span></div></div>
    <div class="hd-footer">
      <span>累计委托笔数 <b>4.2 万笔</b></span>
      <span>累计成交笔数 <b>10 万笔</b></span>
    </div>
  </div>
  <!-- 右：浅底红字高增长英雄卡 -->
  <div class="hero-card-light">
    <div><b style="font-size:14px;color:#1F497D;">债券广义做市</b> <span style="font-size:11.5px;color:#666;margin-left:8px;">报价成交金额</span></div>
    <div class="hl-main-row">
      <div><span class="hl-val">5</span><span class="hl-unit">亿元/天</span></div>
      <div class="growth-pill">环比<br>+100%</div>
    </div>
    <div class="hl-sub-list">
      <div class="hl-sub-row"><span>广义做市日均活跃交易员</span><span class="hl-red">48人</span></div>
      <div class="hl-sub-row"><span>意向询价笔数</span><span class="hl-red">1434笔/天 环比+82%</span></div>
    </div>
  </div>
</div>
```

#### 7. AI 智能体「架构+场景」双栏 + 底部原生 CSS 柱状图看板 (`layout_ai_bar_chart`)
```html
<div class="ai-top-2col">
  <div class="ai-agent-card">
    <div class="ai-agent-hdr">01 &nbsp;询报价智能体</div>
    <div class="ai-agent-body">
      <div class="ai-sub-label">技术架构建设</div>
      <div>将传统微服务架构升级为 <b>Skill + 自主编排智能体新架构</b>：完成接入、编排、Skill能力、渠道适配、基础服务 <b>5 层架构搭建</b>。</div>
      <div class="ai-sub-label">业务场景落地</div>
      <div>新增询价、风控、撤单、交易确认 <b>4 项交易 Skill 能力</b>，贯通 <b>6 个核心环节</b>。</div>
    </div>
  </div>
  <!-- 02 智能体卡片略 -->
</div>
<div class="ai-chart-panel">
  <div class="ai-chart-badge">阶段性成果</div>
  <div class="ai-chart-groups">
    <div class="bar-group">
      <div class="bar-group-title">用户规模构成</div>
      <div class="bar-items-row">
        <div class="bar-col"><span class="bar-val">120</span><div class="bar-pillar" style="height:42px;"></div><span class="bar-lbl">内部用户</span></div>
        <div class="bar-col"><span class="bar-val">154</span><div class="bar-pillar" style="height:56px;"></div><span class="bar-lbl">机构客户</span></div>
        <div class="bar-col"><span class="bar-val">267</span><div class="bar-pillar" style="height:88px;"></div><span class="bar-lbl">客户侧交易员</span></div>
      </div>
      <div class="bar-group-foot">活跃客户 139 家 · 活跃交易员 214 人</div>
    </div>
    <div class="bar-group">
      <div class="bar-group-title">同比增长幅度 (%)</div>
      <div class="bar-items-row">
        <div class="bar-col"><span class="bar-val">1400%</span><div class="bar-pillar" style="height:85px;"></div><span class="bar-lbl">新增客户</span></div>
        <div class="bar-col"><span class="bar-val">900%</span><div class="bar-pillar" style="height:55px;"></div><span class="bar-lbl">新增交易员</span></div>
      </div>
      <div class="bar-group-foot">新增客户 +14 倍 · 新增交易员 +9 倍</div>
    </div>
  </div>
</div>
```

#### 8. 常规工作/基本盘稳健运行页 (`layout_steady_ops`)
```html
<div class="ops-top-strip">
  <div class="ops-kpi-item">
    <div class="ops-pie-icon"></div>
    <div><div class="ops-kpi-label">系统数量</div><div><span class="ops-kpi-val">28</span><span class="ops-kpi-unit">个</span></div></div>
  </div>
  <div class="ops-kpi-item">
    <div class="ops-pie-icon"></div>
    <div><div class="ops-kpi-label">需求上线</div><div><span class="ops-kpi-val">317</span><span class="ops-kpi-unit">个</span></div></div>
  </div>
  <div class="ops-kpi-item">
    <div class="ops-pie-icon"></div>
    <div><div class="ops-kpi-label">上线版本</div><div><span class="ops-kpi-val">89</span><span class="ops-kpi-unit">个</span></div></div>
  </div>
  <div class="ops-kpi-item">
    <div class="ops-pie-icon"></div>
    <div><div class="ops-kpi-label">周末测试</div><div><span class="ops-kpi-val">9</span><span class="ops-kpi-unit">次</span></div></div>
  </div>
</div>
<div class="ops-3col-grid">
  <div class="ops-col-card">
    <div class="ops-col-hdr">交 &nbsp; 易</div>
    <div class="ops-col-body">
      <div>▪ <b>境内：</b>完成沪深京交易规则调整与G4上线多轮测试...</div>
      <div>▪ <b>境外：</b>提升QFII产品覆盖，新增支持可转债交易与公司行为处理...</div>
    </div>
  </div>
  <!-- 风控与定价 / 资产管理两列略 -->
</div>
<div class="ops-bottom-pills">
  <div class="ops-pill-card"><span class="ops-pill-tag">权益类</span><span class="ops-pill-stat">日均委托量 <span class="hl-red">130万笔</span></span></div>
  <div class="ops-pill-card"><span class="ops-pill-tag">固收类</span><span class="ops-pill-stat">日均委托量 <span class="hl-red">60万笔</span></span></div>
  <div class="ops-pill-card"><span class="ops-pill-tag">商品类</span><span class="ops-pill-stat">日均委托量 <span class="hl-red">3.2万笔</span></span></div>
</div>
```

## 最佳实践

- **封面/结语**：直接用 `tpl_image4.png`，**只改汇报人姓名**，其余文字保持模板原样。
- **内页页眉**：必须有左侧 113×68px 渐变色块（#1F497D→#0C72BB），分割线 #4F81BD。
- **颜色一致性**：禁止使用 #0a2456/#00a8e8/#38d9f5/#0078be/#00a8c8/#0e7ec0 等旧色，统一用配色体系表中的色值。
- **截图引用**：图片先 cp 至 HTML 同目录，再相对路径引用。
- **字体**：微软雅黑/PingFang SC；正文 12-13px；标题 22px；大数字 36-50px。
- **禁止**：padding-bottom 撑高 | 超过 10KB 的工具参数字符串写入。

## 对比度规范（Color Contrast Rules）

生成时必须遵守的对比度铁律，避免"文字隐形"问题：

### 规则一：深色背景 → 只能用白/亮色文字

深蓝背景（`#1F497D`、`#0C72BB`、`#004E97` 及其渐变）上：

| 用途 | 正确色 | 禁止色 |
|------|--------|--------|
| 主要文字/数字 | `#ffffff` | ~~`#4F81BD`~~（太暗，不可见） |
| 次要文字 | `rgba(255,255,255,0.75)` | ~~`#0C72BB`~~（同色系，消失） |
| 图标 | `rgba(255,255,255,0.85)` | ~~`#4F81BD`~~（对比不足） |
| 小标签/子标题 | `#e0edff`（浅冰蓝） | ~~`#4F81BD`~~（深蓝上不清晰） |
| 强调色标签 | `#ffe0a0`（金色系） | ~~`#f5a623`~~（暖色在蓝底略暗） |
| 项目符号 · | `rgba(255,255,255,0.6)` | ~~`#4F81BD`~~（消失） |

### 规则二：浅色背景 → 只能用深色文字

浅色背景（`#EEF4FB`、`#D6E8F5`、`#f5f8fc`、`#fff`）上：

| 用途 | 正确色 | 禁止色 |
|------|--------|--------|
| 正文 | `#3a4a60` | ~~`rgba(255,255,255,0.8)`~~（白字在浅底完全隐形） |
| 次级文字 | `#6a7a90` | ~~`#fff`~~（不可见） |
| 图标 | `#0C72BB` 或 `#1F497D` | ~~`rgba(255,255,255,0.8)`~~（不可见） |
| 标签颜色 | `#f5a623`（金色，OK）/ `#27ae60`（绿，OK） | ~~白色系~~（不可见） |

### 规则三：卡片类型与背景色绑定

| 卡片类型 | 背景 | 文字规则 |
|---------|------|---------|
| 深蓝数据看板 | `linear-gradient(#1F497D,#0C72BB)` | 数字/标签全白 |
| 灰底内容卡 | `#f5f8fc` | 深色文字（`#3a4a60`/`#1F497D`） |
| 白底子卡 | `#ffffff` | 深色文字，border-left 用 `#0C72BB` |
| 高亮结论条 | `linear-gradient(#eaf2fb,#d6eaf8)` | 深色文字（`#1F497D`），**禁止白色** |
| 里程碑深蓝条 | `linear-gradient(#1F497D,#0C72BB)` | 全部用白/半透白，月份标签用 `rgba(255,255,255,0.75)` |

### 规则四：`#4F81BD` 与 `战果红 (#D9232E)` 的正确用法

1. **`#4F81BD`（品牌蓝）仅适合白/浅色背景**，禁止用在深蓝背景上：
   - ✅ 正确：页眉分割线（白底上）、进度条、小 tag 文字（浅底）
   - ❌ 禁止：深蓝背景上的数字、图标、标签（会隐形）
2. **`#D9232E`（战果红）仅用于浅色背景上的核心数字与高亮词，或作为实心胶囊背景配白字**：
   - ✅ 正确：浅蓝/白底卡片（`#f5f8fc` / `#eef5fc` / `#fff`）上的核心大数字、正文加粗红字（`.hl-red`）、红底白字的增长胶囊（`.growth-pill`）
   - ❌ 禁止：直接在深蓝背景（`#1F497D` / `#133962`）上写红字（红蓝撞色刺眼且对比度低；深蓝底上一律用纯白 `#fff` 或浅金 `#ffe082`）
3. **`五阶递进蓝` 第 5 阶浅雾蓝 (`#B8C5D6`) 必须配深藏青文字 (`#133962`)**：
   - 前 4 阶（`#133962`、`#1E4E87`、`#2E6BB0`、`#8FA3C0`）用白色文字 `#ffffff`；第 5 阶因明度高，必须切换为深色文字 `#133962`。

### 快速自查清单（生成后检查）

在完成 HTML 生成后，逐页确认：

- [ ] 深蓝背景上所有文字/数字是否为白色系？
- [ ] `#EEF4FB`/`#f5f8fc` 浅背景上无白色文字？
- [ ] 卡片 border-left 颜色是否使用 `#0C72BB` 而非旧色？
- [ ] 图标颜色与其所在背景是否形成足够对比？
- [ ] 旧色（#00a8e8/#38d9f5/#0078be/#00a8c8/#0e7ec0/#0a2456）是否已全部替换？

---

## 2026 Q3 实战优化要点（已验证，后续汇报直接沿用）

以下要点为 Q3 述职对照核查整改后沉淀，**每次生成时直接执行**：

1. **个人角色标签**：每页 `stitle .tag` 最前标注个人角色（`牵头统筹` / `牵头实施` / `牵头主责` / `负责实施`），避免“全程叙述无主语”，让评审一眼看清个人贡献边界。禁用「主刀攻坚」。
2. **封面年月**：写**述职汇报发生月**（Q3 于 10 月初汇报写 `2026年10月`，Q2 于 7 月汇报写 `2026年7月`），与季度末月份解耦，避免与汇报时间不符。
3. **净工入口径标注**：SIT/UAT 时长若为净工时，必须写“净工时”并指引含等待期口径所在页（如 S2 写“SIT 净工时 1.97 天（含等待期口径详见 P7）”）。
4. **容量/资源成果上版**：`8.8T→1.8T（-79.5%）`、`日均压降 70%+` 这类“卸包袱”指标放在对应专项 stat-box/list-item，比纯表数更有说服力。
5. **不可比基线不编数字**：上季若为定性汇报（无同口径效能数值），禁止编“较上季度提升 X%”；改用季内前后对比（如 Story 拆分 7 次→5 次 -29%、确认轮次 -60%+）。
6. **结束页与模板完全一致**：结语页复刻《2026年第三季度工作述职汇报_xxx.pptx》模板最后一页——封面背景图（`tpl_image4.png`，cover-bg）+ 居中两行 `感谢聆听！` / `Thanks for listening！`（微软雅黑/苹方 36px 加粗白色，letter-spacing 3px/2px，两行 margin-top 4px；27pt=36px 为绝对单位等价，无需按画布等比放大）；**不加落款（部门—姓名）与承诺行**。flex 容器用 `left:53px; top:278px; width:1189px; height:130px; flex-direction:column; align-items:center; justify-content:center;` 使两行组中心与模板一致（页面 47.8% 处）。
7. **需求总量口径**：总量含在途（如 75 = 15 提出 + 60 在途）时，exec-summary 写“平稳推进 · 全流程闭环管理”，**禁止“全流程上线”**。
8. **技术前置单列**：需求数含技术前置/专项工具时明示（如 `20 个核心需求 + 1 项技术前置（独立撤单工具）`），防评审“这 21 个怎么只数出 20 个”的质疑。
9. **不要陈列未实际使用的接口/数量指标**：“41 个 MCP 接口”这类数字听着大气但实际使用寥寥，评审追问即穿帮，**禁止上版**；改用真实消耗、有数据支撑的量（如 Story 拆分调用 7 次→5 次 -29%），保留能力命名（kjptai MCP 需求自动化）但不放虚高计数。
10. **标题一律精简模式（正文页同样适用）**：h2 页面标题与卡片标题都不加「：副标题」（如 `集中交易去历史查询` 而不是 `集中交易去历史查询：卸负荷·清依赖·扫除信创核心路障`），标题末尾不留悬空冒号；成果数据下沉正文 stat-box / SCQA / list-item（2026Q3 定稿）。

---

## 数据一致性核查规范（Data Consistency Audit）

> 本规范源自 2026 Q3 述职实战教训：MD 与 PPT 未做双向数字互查，导致"85s→3s 写成提速 100 倍+"、Story 状态细分与总数矛盾等硬伤险些带进评审。**HTML 定稿与交付前，必须逐条执行以下核查。**

### 核查一：倍率计算公式（Multiplier Formula）

- **提速倍数 = 旧耗时 ÷ 新耗时**。示例：`85s ➔ 3s` = 85÷3 ≈ **28 倍**，不是"100 倍+"。
- **降幅百分比 =（旧 − 新）÷ 旧 × 100%**。示例：58s→22s = 36÷58 ≈ 62.07%，写 "约62%"（不是63%）；四舍五入精度须全文统一。
- 禁止在未完成验算前写入任何"倍 / 跃升 / 数量级"等程度词；拿不准就只写原始值（`85s ➔ 3s`，不写倍数）。

### 核查二：MD ↔ PPT 双向数字互查（Cross-Source Traceability）

- 交付前把源 MD 中**全部数字**抽成清单，逐一核对 PPT 每页 stat-box / 执行摘要 / 正文 / 架构图标签。
- 同一指标在 MD 与 PPT 必须**同值同精度**。本模板的 Q3 基准清单（抽数后逐项打勾）：
```
75 需求 | 15 提出 | 60 进行中 | 26.95 天 | 19.55 天 | 4.55 天 | 1.97 天 | 1.07 天 |
35.04% | 13 需求 16 系统 300+ 表 | 6 大下游（5×100% + 大数据 94.1%）|
339 表 6.16 亿行 150G | 12 需求 16 Story | 23 Story | 20 需求 5 期史诗 12+ 系统 |
58s→22s（约−62%）| 85s→3s（约28倍）| 8.8T→1.8T（−79.5%）日均压降 70%+ | QFII 20编号+1技术前置 | 75项口径=15提出+60在途
```

### 核查三："100%"表述规则（Absolute Claim Guard）

- 仅当指标**全集**均为 100% 时，才允许写 `100%`；只要存在任一非 100% 子项（如"大数据 94.1%"），一律使用 **"近100%"**。
- 若必须保留 100% 大字锚点，须在其 label/注释中给出例外项（如 `核心下游适配率（大数据94.1%）`）。
- 执行摘要与专项页同时检查，防止 S2 写"100%"、S3 正文却出现 94.1% 的当面穿帮。

### 核查四：小数精度统一（Precision Lock）

- 同一指标在同一版本内使用**同一精度**：`1.97` 不能写 `1.9`，`1.07` 不能写 `1.0`。
- 摘要页确需简写时，必须加"约"字（如"SIT 约 2 天"），或直接引用精确值。

### 核查五：合计算术自检（Sum Consistency）

- **分类状态之和必须等于总数**。若状态枚举未覆盖全部，用"其余 X 条按排期开发推进中"兜底（正面案例：16 条 Story = 8 UAT + 3 已结束 + 5 推进中；23 条 Story = 5 UAT + 2 验收/走查 + 16 推进中），禁止硬凑分割数字（反面案例：8+3+3+1=15 却宣称总数 16）。
- **环节拆解与端到端总时长**：拆解之和若 ≠ 端到端口径（如 32.19 vs 26.95），必须在该模块内添加口径注释——"分环节独立统计（含等待期），与净交付端到端口径不同，不直接相加"。

### 核查六：同页与跨页自洽（Same & Cross-Slide Coherence）

- 同一指标在 S2 执行摘要与具体专项页必须同值（如"约28倍"在 S2 与 S6 前后一致）。
- 页面底部架构流转图涉及的子项数字，必须与顶部 stat-box 同源（6 大下游 = 5 个 100% + 1 个 94.1%，"近100%"对应的是总和口径）。

### 校验动作（定稿前执行）

1. `search_relative` 全文搜索 `100倍/倍+/近100%/100%` 等关键词，逐一人工复核是否满足核查三；
2. 将 MD 数字清单与 PPT 各页 stat-box 做一次映射核对（核查二）；
3. 对含加法的模块逐项算和（核查五：Story 状态之和 = 总数，缺口用“其余 X 条推进中”补齐）；
4. 确认修改后重新渲染 PDF 并比对预览图，防止文字溢出/换行破坏版式；
5. 逐页检查：stitle 是否带个人角色标签、封面日期是否为述职当月、结语页是否与模板一致（优化要点 1/2/6）、所有页面/卡片标题是否均为精简模式（无“：副标题”残留，优化要点 10）。

---

## 驾驶舱「受理需求」取数规范（2026-12-09 用户定稿 · 权威口径）

> **受理数以个人驾驶舱 MyCockpit 为准，取代旧的「效能度量看板 11-11 快照 13」。** 用户 2026-12-09 明确：通过驾驶舱 `tab=accepted` 明细页统计本季度（下拉 Q4）与全年（下拉「全年」）。旧的 13 是 11-11 时点快照，按同一口径随时间增长到 26，不是算错而是数据过期。

**页面与口径**
- 明细页：`https://fintech.gtht.com.cn/kjpt/boostAiManage/MyCockpit?tab=accepted`
- 下拉筛选：Q1 / Q2 / Q3 / Q4 / 全年（`select` 第一项，value 1~4；全年 = 无 quarter 参数）
- 页面统计卡：受理需求（总数）、其中在途（非终态）、已完结
- 口径原文：**本人受理（含共同受理）的全部需求，不区分需求状态；按需求受理时间 `receive_time` 统计，仅统计本年度数据**

**API（可直接取数，无需逐页翻）**

| 用途 | 端点 | 参数 |
| --- | --- | --- |
| 总览指标卡 | `GET /api/boost-ai-service/myCockpit/overview` | `staffId=125360` → `data.stats.accepted` |
| 季度/全年明细 | `GET /api/boost-ai-service/myCockpit/accepted-demands` | `staffId=125360&year=2026[&quarter=1..4]`；**quarter 省略 / 0 = 全年**；`data.data` 为明细数组，长度即受理数 |

- 认证：会话文件 `.fintech_session.json` 的 `origins[].localStorage[GTJA_TOKEN]` 作为请求头 `token`；`Referer` 填驾驶舱页面。
- **一条命令统计全部**：`python ~/.workbuddy/skills/debrief-ppt-maker/scripts/fetch_accepted_count.py --year 2026 --quarter all`（脚本 `fetch_accepted_count.py` 遍历 Q1~Q4 + 全年，自动校验 Q1+Q2+Q3+Q4=全年；只查单季用 `--quarter 4`，全年用 `--quarter 0` 或省略）。

**2026 实测（统计日期 2026-12-09，staff 125360）**

| 口径 | 受理数 | 月份分布 |
| --- | --- | --- |
| Q1 | 75 | 1月9 + 2月16 + 3月50 |
| Q2 | 78 | 4月28 + 5月21 + 6月29 |
| Q3 | 78 | 7月34 + 8月25 + 9月19 |
| **Q4（本季）** | **26** | **10月11 + 11月9 + 12月6** |
| 全年 | 257 | 75+78+78+26，自洽 |

**回填规则**：季度看板 KPI 卡的「本季度受理需求」用本季度下拉值（**Q4 2026-12-14 实测=28：10月11+11月9+12月8**，随月份增长，不要沿用旧快照 26），口径标注写「本人受理 · <月份分布> · 统计日期 YYYY-MM-DD」；目录概述、总览 pill 的受理数同步；脚注数据来源写「个人驾驶舱 MyCockpit（accepted-demands?year=&quarter= 实测）」。Q4 为进行时，随月份推进数字会增长，季末终值再补一次——**每次重新生成都以 `gen_kpi_live.py` 实时拉取为准，禁止沿用上一版快照数字**。

**坑**：① 总览卡 `accepted` 与季度明细 `quarter=4` 条数应一致（均 26），若不一致以明细为准并复查统计日期；② 该数与「版本排期交付 54」「驾驶舱在途 45」口径不同，不可混用或相加；③ 会话过期（页面跳登录页）须重新导出 storage_state，勿用 probe 脚本的宽表口径替代受理数。

---

## 效能度量页（S7）取数字典 · kjptai MCP（2026-11-11 实测校准）

> ⚠️ **受理数口径已升级**：本节下方「效能看板受理 13 / MCP 提交 11」表为 2026-11-11 历史快照，**受理数现以「驾驶舱受理需求取数规范」为准（Q4 2026-12-14 实测=28，旧 26 为 12-09 快照）**。本节的「上线数（版本排期口径）」部分仍然有效。

> **页面标题（2026-11-11 用户定稿）：`本季度需求指标看板`；禁用旧名「科技平台交付效能度量实证」。**
> **图表产物**：`docs/本季度需求指标看板.svg`（16:9 矢量，可直接插入 PPT）+ 同名 `.html`（浏览器预览/打印）；生成脚本 `~/.workbuddy/skills/debrief-ppt-maker/scripts/gen_kpi_dashboard.py`（数据为 2026Q4 快照，换季度需同步更新脚本内数字）。固定版式：4 张 KPI 卡 + 版本排期柱状图 + 受理月份柱状图 + 状态分布参考条（标注不参与计数）+ 口径脚注。

> **铁律：看板「我提出/受理的需求总数」以科技平台「效能度量」页为准，禁止直接用 MCP 的 `startTime/endTime` 结果当受理总数。**

| 来源 | 时间口径 | 角色口径 |
| --- | --- | --- |
| 效能度量看板 | **最后一次需求受理时间**（横轴标注「需求提交/最后一次受理时间(month)」） | 主受理 + 共同受理，进行中 |
| `query_requirement` | `startTime/endTime` = 需求创建/提交时间；**无受理时间过滤字段** | `mineScope=accepted` |

**实测差异（2026-10 ~ 2026-11，截至 2026-11-11）**

| 月份 | 看板（按最后受理） | MCP（按提交） |
| --- | --- | --- |
| 2026-10 | 11 | 10 |
| 2026-11 | 2 | 1 |
| **合计** | **13** | **11** |

差的 2 条 = 提交时间早于 10 月、但最后一次受理发生在 10/11 月并落到本人名下的需求（受理转派 / 重新受理 / 后加共同受理人）。`receiveTime` 字段确实存在（`query_requirement_flow` 需求对象，例 R2609230112 = `2026-09-24 08:37:12`），但列表接口不暴露该过滤条件。

### 取数规则

1. **受理总数（2026-12-09 起以驾驶舱为准，见「驾驶舱受理需求取数规范」）**：`fetch_accepted_count.py --quarter <n>` 实测本季度受理数回填，旧的「效能看板 13 / MCP 提交 11」对照仅作历史回溯。`mineScope=accepted` = 主受理 OR 共同受理（一次查询即可）；`receiverNames`（主受理）与 `commonReceiverNames`（共同受理）互斥且并集相等，**同时传是 AND，禁止用于 OR 统计**；不用 mineScope 时须分两次查询按需求编号去重。
2. **上线数（2026-11-11 用户最终口径）**：**只看「版本排期」字段，不看需求状态**；范围限定「我受理或共同受理」。`demandStatus` 仅作分布参考，**不参与计数/过滤**。
   - 数据源：交易结算核心系统需求集合大宽表（API `getSheetContent` 实时全量行；宽表为 Story 粒度）。
   - 字段：`storyPlanLineName` / `storyPlanLineDate`（版本排期名称 / 日期）、`demandReceiver`（受理人，主受理 + 共同受理逗号拼接）、`demandId`（去重键）。
   - 过滤链：`demandReceiver` 含本人 → `storyPlanLineDate` 落在季度内 → **排除 `2099-12-31` 与年末 `12-31` 占位值**（对应 BDNEW_3.0 / ZCFC_2026 / DK_V1.6 / 迭代65.0 等长期或历史版本名，Q4 共 9 行 / 8 个需求）→ 按 `demandId` 去重 → **去重后数量即上线数**。
   - 若用户要求「字面只按字段、含占位」，则给出含占位数字（Q4 = 61），并在脚注说明含年末默认占位。默认主口径用排除占位的 54。
   - **禁用**：`demandStatus = 已上线`（用户明确不按状态筛）、`planProdLineDate`（计划生产排期，Q4 实测 99 条，口径不同）、`esDuedate*`（预计上线时间，虚高）、`actualDuedate*`（实际交付验收时间，字段覆盖率低，Q4 仅 16 条，严重低估）。
3. **纯 MCP 复现看板受理数**：用 `query_requirement_flow` 逐条取需求对象 `receiveTime`，按季度区间过滤后按需求编号去重计数。
4. **PPT 口径标注**：写明「数据来源：个人驾驶舱 MyCockpit（accepted-demands 实测）/ 需求集合大宽表；受理口径：本人受理（含共同受理），按需求受理时间落在季度内；上线口径：版本排期日期落在本季度，按需求编号去重，不按需求状态筛选；统计日期 YYYY-MM-DD」。季度未完结时写「进行中 / 非终值」，禁止「全流程上线」。
5. 不要上版 MCP 接口数量等虚高计数（见 Q3 优化要点 9）。

**上线数实测（实时全量 13,072 行，截至 2026-11-11 09:20）**

| 季度 | **上线数（只看版本排期，不看状态）** | 含年末 12-31 占位 | 参考：按状态已上线 | 旧口径（实际交付验收） |
| --- | --- | --- | --- | --- |
| 2026Q4 10/1–12/31 | **54** | 61 | 41 | 16 |
| 2026Q3 7/1–9/30 | **85** | 85 | 81 | 96（不同口径，不可比） |
| 2026 10/1–11/30 | **54** | 54 | 41 | — |

Q4（排除占位）按版本排期分组（去重需求数）：`20261009` 16、`20261023` 15、`20261106` 12、`20261120` 10、其余 3 个小版本 3；分组求和 56，跨版本重复 2 个需求，去重后 **54**。含占位时另有 `BDNEW_3.0` 5、`ZCFC_2026` 2、`DK_V1.6` 1、`迭代65.0` 1，去重后 61。
状态分布（仅供参考，不计数）：Q4 87 行中已上线 63 行，其余为 SIT 测试待排期 12 / SIT 生产测试待排期 4 / 待 SIT 生产测试 4 / 待开发集成 2 / 待 OA 审核 1 / Story 待处理 1；`20261120` 版本 10 个需求均未上线（版本日未到，Q4 为进行时数字）。
**历史修正**：上一版误把「仅标准 8 位日期版本名」子集的 Q3 81/79 当成 Q3 全量；Q3 全量应为 **85**（不看状态）/ 81（已上线）。旧状态口径 41（Q4）与旧验收口径 16 交集 15。

### 版本排期交付分布·实时统计脚本（2026-12-09 新增）

> 用户要求把「版本排期交付分布」的本季度统计做成可复用能力。**脚本**：`~/.workbuddy/skills/debrief-ppt-maker/scripts/fetch_release_distribution.py`。

**命令**
```bash
PY=/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python
S=~/.workbuddy/skills/debrief-ppt-maker/scripts
$PY $S/fetch_release_distribution.py --quarter 2026Q4          # 本季度（本人受理）
$PY $S/fetch_release_distribution.py --quarter 2026Q4 --all-owner   # 全量（不限受理人）
$PY $S/fetch_release_distribution.py --year 2026               # 全年
$PY $S/fetch_release_distribution.py --quarter 2026Q4 --out docs/   # 另存 JSON
```
复用 `probe_quarter_metrics.fetch_rows()` 拉宽表；会话缺失报明确错误。

**统计口径（脚本已固化，与上表基线同源）**
1. 受理人：`demandReceiver` 含本人（默认吴进）；`--all-owner` 取全量。
2. 季度：`storyPlanLineDate` 落在季度首日~末日；`--year` 为全年 1/1~12/31。
3. 占位：排除 `2099-xx-xx` 与年末 `12-31`（`--with-placeholder` 保留）。
4. 分组：按 `storyPlanLineName`（版本排期名），每组按 `demandId` 去重；**分组输出按版本名内日期升序排列**（如 1009→1023→1106→1120→1123热补丁→1204，无日期者排末尾）。
5. 汇总：输出各版本去重需求数 + 分组求和 + 跨版本重复需求数 + **全局去重=交付需求数**。

**实测（2026-12-09，宽表 26,982 行）**：本人受理 Q4 = `20261120` 11、`20261023` 8、`20261106` 7、`20261204` 7、`20261009` 2、`20261123热补丁` 1，分组求和 **36**、去重 **36**；全量 Q4 分组求和 596、去重 472。

> ⚠️ **与基线的关系（铁律）**：实时口径 36 ≠ 11-11 历史基线 54。原因是 `storyPlanLineDate` 为动态字段——宽表从 11-11 的 1.3 万行涨到 2.7 万行，期间大量需求排期被移出 Q4，版本集合也变了（新增 `20261204`/热补丁）。**两者都是正确的，只是快照时点不同**。**2026-12-09 用户已拍板：PPT 与源 md 改用实时口径、旧基线 54/7 版废弃**；宽表后续仍会变，**2026-12-14 重新生成实测为 41/7 版（新增 20261218 5 项）**，此前 36/6 版为 12-09 快照。每季度据下方「一键实时生成」重取，禁止沿用上一版快照。

### 看板页一键实时生成规范（2026-12-09 用户定稿）

> 用户要求：看板页统计及优化沉淀到 SKILL，后续据此实时生成该季度的实时数据。**权威脚本**：`~/.workbuddy/skills/debrief-ppt-maker/scripts/gen_kpi_live.py`。它把两个权威源（驾驶舱受理数 + 宽表版本分布）合到一条命令，输出数据快照 + 可直接落版的看板页 HTML 片段。

**命令**
```bash
PY=/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python
S=~/.workbuddy/skills/debrief-ppt-maker/scripts
# 1) 拉实时数 + 出快照 JSON + 出 HTML 片段（不落版，先核对）
$PY $S/gen_kpi_live.py --quarter 2026Q4 --out "{PPT工作区}/docs"
# 2) 核对无误后落版（替换 PPT 看板页，自动备份为 *.bak.kpilive）
$PY $S/gen_kpi_live.py --quarter 2026Q4 --out "{PPT工作区}/docs" \
    --apply "{PPT工作区}/2026年四季度个人工作总结_吴进.html"
# 3) 重导 PDF
$PY $S/convert_html.py "{PPT工作区}/2026年四季度个人工作总结_吴进.html"
```

**取数口径（脚本已固化）**
- 受理数 → `fetch_accepted_count.py`：本季 `accepted-demands?quarter=q` 明细条数；全年不带 quarter；四季和=全年自动校验。
- 版本交付 → `fetch_release_distribution.py`：`demandReceiver` 含本人 → `storyPlanLineDate` 落季度 → 排除 2099/12-31 占位 → 按版本名分组、`demandId` 去重；交付数=全局去重，覆盖版本数=分组数。
- 看板页 4 卡固定映射：**本季受理 / 版本排期交付 / 覆盖版本数 / 全年受理**；最高柱 150px。

**看板页展示铁律（2026-12-09 用户定稿，两条均不可违反）**
1. **版本排期一律按日期升序**：柱状图与图注的版本必须按版本名内排期日期升序排列（如 `1009→1023→1106→1120→1123热补丁→1204`），**全量展示，不按数量降序、不合并「其余 N 版」**。实现落点：`fetch_release_distribution.compute()` 的 `groups` 按正则 `20\d{6}` 提取日期升序（无日期排末尾）；`gen_kpi_live.render_fragment()` 柱状图 `bars_data` 全量直出，不再取前 5 + 合并。
2. **页面不展示「含占位 N」**：卡片注脚与口径脚注**均不出现**「含占位 N」字样——占位仅作后台排除规则；`release_with_placeholder` 只保留在快照 JSON / `quarter_config.json` 供复核，不上版。

**落版锚点（关键）**：目标 HTML 看板页须包在一对注释内——
```html
<!-- KPI_LIVE:START -->
<div class="q3kpi-wrap"> … </div>
<!-- KPI_LIVE:END -->
```
`--apply` 只替换两锚点之间内容，不动其它页；无锚点则报错退出、不破坏文件。新季度若从零生成，先在看板页 `q3kpi-wrap` 前后加这对锚点再用 `--apply`。**片段自带 `grid-template-columns:1fr 1.4fr` 双图并排**（2026-12-14 脚本修正：左「全年受理需求趋势」Q4 进行时红色虚线框 + 右「Q4 版本排期交付分布」按日期升序），符合 12-12 减字增图规范；状态构成与版本下方数字脚注已删，脚注不展示「含占位」。

**产物**：`docs/kpi_live_<季度>.json`（快照，含口径/时点/校验）、`docs/kpi_live_<季度>.html`（看板页片段）。

**季度刷新 SOP**：① 跑命令 1 → ② 核对快照（受理四季和、版本分组和=去重数）→ ③ 跑命令 2 落版 → ④ 跑命令 3 出 PDF → ⑤ 目视第 7 页无溢出 → ⑥ 同步源 md 第五章指标表/分布表 + `quarter_config.json → quarters.<季度>.kpi`（release_total / release_with_placeholder / release_version_count / release_groups）。**禁止用估算值；只在用户确认实时口径后落版。**

---

## 2026 Q3 历史季度看板变体（2026-11-11 落地）

- **脚本**：`~/.workbuddy/skills/debrief-ppt-maker/scripts/gen_kpi_dashboard_q3.py`（与 Q4 脚本并列，不改动 Q4 定稿）；支持 `--out` 指定产物目录。
- **产物**：`{PPT工作区}/docs/本季度需求指标看板_Q3.svg`、同名 `.html`、`q3_slide7_inner.html`（述职内页片段，含内联 CSS，插入时需把 `<style>` 拆到主 HTML 的 `<head>`）。
- **落版方式**：替换 `2026年三季度个人工作总结_吴进.html` 的 P7 `.bp` 内容，页眉标题改 `本季度需求指标看板`，目录页 P07 标题 / pill / desc 同步；`convert_html.py` 重导 PDF（12 页）。原 HTML/PDF 备份为 `*_v1_before_kpi.*`。重建时**始终从备份原件读取**再替换，保证幂等、不重复注入 CSS。
- **Q3 版式差异**：历史季度已完结，且暂无与 85 基线自洽的版本排期分组明细，故双图改为「按最后受理时间分布（33/24/18）」+「需求状态构成（60/7/8）」，保留 4 KPI 卡 + 状态分布参考条 + 口径脚注的固定骨架。**禁止为凑「版本排期柱状图」编造分组数字**（违反数据一致性核查五）。
- **数据出处**：受理 75 / 26.95 天 / 19.55 天 / 35.04% / 60·7·8 / 33·24·18 均来自效能度量看板 2026-07~09 原生截图；版本排期交付 85 沿用本节校准基线。60+7+8=75、33+24+18=75，我提出 15 项为子集不重复计数。
- **⚠️ 口径复核待办**：2026-11-11 10:47 用实时宽表（13,073 行）按 `demandReceiver` 含吴进 + `storyPlanLineDate` 落季度 + 排除占位 + 按 `demandId` 去重复现，Q3 = **50**、Q4 = **25**，与本节基线 85 / 54 不一致；整行匹配、含占位、按版本名、按历史受理 ID 回查等变体均无法复现。本次交付沿用用户拍板的 SKILL 基线 85 上版，**后续重算前须先与用户确认上午取数脚本的字段 / 数据源，不要直接替换基线数字**。

---

## 版本集成发布情况（S8）· 与需求指标看板同属「02 模块」（2026-11-11 新增）

> **页面定位**：紧接 S7「本季度需求指标看板」之后，统计本季度版本集成发布情况，图表化呈现。**两页共同纳入目录第 02 模块「需求指标与交付实证」**，形成「需求流动 → 集成发布 → 史诗实证」的交付闭环叙事，整体排在①核心专项之后、③数字化与效能治理之前（2026-12-08 顺序定稿）。

### 一、目录与页码重组规则

| 项 | 规则 |
| --- | --- |
| 02 模块标题 | `需求指标与交付实证（P07 ~ P08）`（**2026-12-09 定稿**：史诗看板页已删、全篇 13 页；旧名「需求指标与版本集成发布」及 `P07~P09/P11` 区间均已废弃） |
| 02 模块导航 pill | `本季度需求指标看板`、`版本集成发布情况` 两项（**2026-12-09 起不再列「核心史诗量化看板」**，该页已删；另加 1 条指标 pill） |
| 02 模块 desc | 写明需求指标与版本发布两个维度（如 `受理 26 项、版本排期交付、本季发版 15 次，交付口径经大宽表实取核验`）；**不再写史诗看板维度**（2026-12-09 定稿） |
| 03 / 04 模块 | ③ 数字化与效能治理、④ 后续规划与难点讨论排在 02 之后，页码区间顺延；模块内 pill 章节号随文档顺序连续重排。**脚本落位已符合新顺序（指标 P07/P08 → 数字化 P09/P10），`layout` 锚点无需调整** |
| 全篇页码 | 页脚 `x / 12` 按文档顺序重排为 `x / 13`（封面/结语无页脚）；`ht-num` 顺延 01~10；**压轴讨论页序号在 `.logo-box` 内（非 `ht-num`），须单独 10→11** |
| 新页页眉 | `ht-num=07`、`ht=版本集成发布情况`、`ht-tag=02 模块 · 交付实证`（2026-12-08 起） |

### 二、数据源与下载方式

- **在线文档**：全连接文档中心《各系统发版汇总》 `https://www.gtht.com.cn/jswps/weboffice/l/spULaQnvVBFlD`
- **登录**：访问任意 `www.gtht.com.cn/jswps/...` 会跳 `login.html`。用 `~/.workbuddy/skills/meet-minutes/config.json` 中 `mail.password`（Fernet，密钥 `~/.workbuddy/.meeting_skill_key`）解密，用户名 `wujin`；选择器 `input[placeholder*='Employee ID']` / `input[placeholder='Password']` / `button:has-text('Login')`。
- **会话复用**：登录后用 `context.storage_state(path=...)` 保存到 `~/.workbuddy/skills/debrief-ppt-maker/scripts/.wps_release_state.json`。**该文件含内网凭据，禁止外传或提交仓库**；后续请求用 `storage_state=` 直接复用。
- **下载 Excel**：打开 `https://www.gtht.com.cn/jswps/kdrive/latest`，定位文本 `各系统发版汇总.xlsx` → 右键 → `Download`（英文界面）→ `expect_download` 保存为 `docs/各系统发版汇总.xlsx`。也可复用 `bcp-progress-tracker/scripts/download_workbook.py` 的同款逻辑。

### 三、取数口径（铁律）

| 维度 | 规则 |
| --- | --- |
| 工作表 | 按季度取 3 个 `各系统{M}月版本`：Q3 = 7/8/9 月；sheet 名可能带尾随空格，先 `strip()` 再匹配 |
| 筛选 | 「发版负责人」(D 列) 含指定人，默认 `吴进` |
| 系统名 | A 列因合并单元格留空时**向下继承**（ffill）；`参数后台` / `参数中心` 按原表保留，**不强行归并**（避免臆断） |
| 版本数 | 有效行（B 版本排期或 D 负责人非空）计数，**按行计** |
| 发版次数 | 「发版次数」(F 列) 求和；非数字按 0 处理 |
| 发版问题 | 「是否有发版问题」(G 列) **仅作参考、不参与版本数计数**；空值不等于「无问题」，只统计已登记 `否/有/是` 的行，并在脚注写明未登记数量 |
| 占比 | `本人版本数 ÷ 全表有效行`，分母与口径必须写进脚注 |
| 严谨性 | 遵循「数据一致性核查」：分组之和 = 总数、同值同精度、不写全集 100% 类绝对表述；**禁止为凑图表编造明细** |

### 四、版式（16:9 图表页）

4 张 KPI 卡（负责版本 / 累计发版次数 / 覆盖系统 / 已登记发版问题）+ 左「月度版本发布分布」双系列柱状图（版本数深蓝 + 发版次数浅蓝，共用刻度）+ 右「按系统分布」横条 + 月度明细三卡（版本数 / 次数 / 系统构成）+ 两行口径脚注（含数据源 URL、工作表、筛选条件、空值说明、下载日期）。配色沿用品牌 token（`#1F497D` / `#0C72BB` / `#D9232E` / `#E6F1FB` / `#85B7EB`）。

### 五、脚本与命令模板（2026-11-11 已升级为按季度一键生成）

> **优先使用统一入口**（详见文末「02 模块按季度自动生成」专章）：
> `python $S/build_quarter_pages.py --quarter 2026Q3 [--refresh] [--probe]`
> 一条命令完成：下载/读取在线表 → 生成两页 SVG/HTML/内页片段 → 幂等落入主 HTML（P7+P8+目录+页码）→ 重导 PDF。

```bash
PY=/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python
S=~/.workbuddy/skills/debrief-ppt-maker/scripts

# 标准用法：按季度重生成 02 模块双页
$PY $S/build_quarter_pages.py --quarter 2026Q3 --refresh --probe
# --refresh  重新登录全连接下载最新《各系统发版汇总》
# --probe    额外输出实时宽表口径探测 JSON（只复核，不覆盖基线）
# --no-insert 只出图不改主 HTML；--no-pdf 不重导 PDF
```

**分步命令（排障时用）**：`fetch_release_workbook.py` → `gen_kpi_dashboard_q.py --quarter` → `gen_release_dashboard.py --quarter --months --tag` → `insert_quarter_pages.py --quarter` → `convert_html.py`。旧脚本 `gen_kpi_dashboard.py`(Q4 快照) / `gen_kpi_dashboard_q3.py`(Q3 快照) / `insert_release_slide.py` 保留供历史回溯，**新任务不要再改它们的硬编码常量**。

**换季度 checklist（新链路）**：① 在 `quarter_config.json → quarters` 补该季度的 `kpi` 基线并置 `ready=true`；② 一条 `build_quarter_pages.py --quarter YYYYQn --refresh`；③ 核对命令输出的「在线数据源变化」提示与目录 02 模块文案；④ 逐页核对页数/页码/无溢出。月份、tag、统计区间、目录页码、章节号、下载日期**全部自动推导，无需手改**。

### 六、2026 Q3 实测基线（现版：下载于 2026-11-11 13:50，一键链路重算）

| 指标 | 值 |
| --- | --- |
| 吴进负责版本 | **10** 个（全表 22 个版本，占 45.5%） |
| 累计发版次数 | **27** 次 |
| 按月 | 7 月 6 版 / 17 次；8 月 1 版 / 1 次；9 月 3 版 / 9 次 |
| 按系统 | 集中交易 5、参数后台 5（合计 10，**2 类**） |
| 发版问题 | 已登记 7 版均「否」→ **0 起**；9 月 3 版该字段为空，未纳入 |

6+1+3=10、17+1+9=27、5+5=10，三组算术自洽。

**⚠️ 数据源变更记录**：13:20 首版中 9 月表 A 列两行写「参数中心」，当时按原表保留为 3 类（集中交易 5 / 参数后台 3 / 参数中心 2），并留了「两者是否同一系统」的待定问题。13:50 重新下载发现维护者已把这两行统一改为「参数后台」，系统数自动变为 2 类。**这实际回答了待定问题**：按最新在线表，不再区分「参数中心」。旧版产物仍保留在 `*_v3_before_quarter_auto.*` 与 `docs/各系统发版汇总_20261111_1320.xlsx`。脚注已改为动态生成系统名，不再硬编码「参数后台 / 参数中心」。

### 七、复盘与已固化优化点

1. **插页幂等**：`insert_release_slide.py` 从母版备份重建，重复执行不会重复插页 / 重复注入 CSS；页码与章节号按文档出现顺序统一重排，避免手工改漏。
2. **压轴页特殊结构**：讨论页序号藏在 `.logo-box` 而非 `.ht-num`，已单独处理，防止顺延时漏改。
3. **空值不美化**：9 月「是否有发版问题」为空，脚注明确「未登记 ≠ 无问题」，避免写出「全季 0 事故」这类被评审一问即穿帮的绝对表述。
4. **图表可读性**：内页柱状图高度按季度最大值放大（系数 205），独立 SVG 固定 0~20 刻度，两者数值一致、比例不同源但不冲突。

---

## 02 模块按季度自动生成（2026-11-11 二次固化）

> **目标**：换季度不改脚本、不手算页码。给定 `--quarter`，一条命令生成并落版「本季度需求指标看板（S7）+ 版本集成发布情况（S8）」双页，自动同步目录 02 模块、全篇页码与章节号。

### 一、一键命令

```bash
PY=/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python
S=~/.workbuddy/skills/debrief-ppt-maker/scripts

$PY $S/build_quarter_pages.py --quarter 2026Q3 --refresh --probe
$PY $S/build_quarter_pages.py --quarter 2026Q4 --refresh        # 换季度：仅此一处变化
```

| 开关 | 作用 |
| --- | --- |
| `--refresh` | 重新登录全连接文档中心下载最新《各系统发版汇总》（默认复用本地 xlsx） |
| `--probe` | 额外输出 `probe_<quarter>.json` 实时宽表口径对照，**只复核、不覆盖基线** |
| `--no-insert` | 只生成两页 SVG/HTML/内页片段，不改主 HTML |
| `--no-pdf` | 不重导 PDF |

缺省即完成：读表 → 两页图表 → 幂等落入主 HTML → 重导 PDF。季度、月份（Q3=7/8/9）、tag、统计区间、已完结/进行中态、下载日期、目录页码、章节号**全部自动推导**。

### 二、脚本清单（均在 `~/.workbuddy/skills/debrief-ppt-maker/scripts/`）

| 脚本 | 职责 |
| --- | --- |
| `build_quarter_pages.py` | **统一编排入口**：按季度串起下列全部步骤，含数据源变化比对 |
| `quarter_config.json` | **唯一配置源**：季度基线、路径、目录锚点与文案模板、页面布局常量 |
| `gen_kpi_dashboard_q.py` | 参数化 S7：季度基线 → SVG / 预览 HTML / `kpi_slide_inner_<tag>.html`；内置一致性校验 |
| `fetch_release_workbook.py` | 内网登录 + 文档中心下载 xlsx（复用 `.wps_release_state.json`，权限 600） |
| `gen_release_dashboard.py` | 参数化 S8：读 Excel → SVG / 预览 HTML / `release_slide_inner_<tag>.html` / `release_stats_<tag>.json` |
| `insert_quarter_pages.py` | 从母版一次性替换 P7 + 插入 P8 + 目录 02 模块改写 + 页码/章节号重排 |
| `probe_quarter_metrics.py` | 实时宽表口径探测，输出对照 JSON（不写配置） |
| `fetch_accepted_count.py` | **驾驶舱「受理需求」取数**（权威口径）：`--year 2026 --quarter 4` 查单季、`--quarter 0` 全年、`--quarter all` 遍历 Q1~Q4+全年并自校验；输出受理数/月份/状态分布 |
| `fetch_release_distribution.py` | **版本排期交付分布·实时统计**：`--quarter 2026Q4` 本季度按版本分组去重需求数（分组求和/跨版本重复/全局去重）；`--all-owner` 全量、`--year 2026` 全年、`--with-placeholder` 含占位；输出不自动覆盖基线 |
| `gen_kpi_live.py` | **看板页一键实时生成（权威）**：`--quarter 2026Q4` 融合驾驶舱受理数 + 宽表版本分布 → 出快照 JSON + 看板页 HTML 片段；`--out docs/` 写产物、`--apply <html>` 按 `KPI_LIVE` 锚点落版并自动备份；后续每季据此刷新，详见「看板页一键实时生成规范」 |
| `viz_helper.py` | **核心专项少字多图**：把 `references/viz_components.css` 幂等注入述职 HTML，并用 `--slide N --body-file f.html` 把指定页 two-col 正文替换为 viz-grid 图示；`--dry-run` 验边界、自动备份 `*.bak.viz` |
| `convert_html.py` | HTML → PDF |
| 旧脚本 | `gen_kpi_dashboard.py`(Q4 快照)、`gen_kpi_dashboard_q3.py`(Q3 快照)、`insert_release_slide.py` 保留回溯，**不再维护其硬编码常量** |

`references/` 复用资产：`viz_components.css`（5 类组件最终 CSS）、`viz_samples/*.html`（Q4 四页图示片段样例，仅作结构参考）。详见「核心专项少字多图规范」。

### 三、配置结构（quarter_config.json）

- `paths`：`out_dir` / `main_html` / **`base_html`（12 页原始母版 `*_v1_before_kpi.html`，插页永远从它重建）** / `xlsx` / `wps_state` / `mail_config` / `mail_key`。
- `release_doc`：在线文档 URL、文档中心 URL、文件名、默认 `owner=吴进`。
- `layout`：`total_pages=13` / `kpi_page=7` / `release_page=8` / `kpi_num=06` / `release_num=07` / `insert_before` 锚点。
- `base_agenda`：母版目录页原文锚点（02 标题/desc、03/04 页码区间与 pill 序号）。**换母版时改这里，不改脚本。**
- `agenda_tpl`：02 模块新标题与文案模板，支持 `{accept} {release} {tag} {versions} {times} {problems}` 占位符，数字由当季配置 + Excel 现场统计注入。
- `quarters.<YYYYQn>`：`ready`（是否可生成）+ `kpi` 基线：`accept_total`、`accept_year_total`、`accept_year_quarters`、`accept_months`、`release_total`、`release_with_placeholder`、`release_version_count`、`release_groups`、`e2e_days`、`it_days`、`flow_eff`、`status`、**`proposed`**、`month_note`、`foot1`、`foot2`。实时值由 `gen_kpi_live.py --quarter <q>` 产出后回填。

**内置门禁**：`ready=false` 或缺任一必需字段 → 直接报错并列出缺失；`sum(accept_months)` 与 `sum(status)` 必须都等于 `accept_total`，否则拒绝生成。遵守「数据一致性核查」「禁止为凑图表编造明细」。

### 四、两条数据链路的边界（铁律）

| 页 | 数据来源 | 自动化程度 |
| --- | --- | --- |
| S7 需求指标看板 | 科技平台**效能度量看板季度截图**（受理数、时长、效率、月份/状态分布）+ 用户拍板的**版本排期基线** | **半自动**：数字写入 `quarter_config.json` 一次，之后按季度复用；脚本不抓取、不估算、不用 probe 值覆盖 |
| S8 版本集成发布 | 全连接文档中心《各系统发版汇总》在线表，按季度取 3 个工作表、筛 `发版负责人` | **全自动**：`--refresh` 登录后下载 xlsx → 解析 → 图表 → 目录文案 |

> 原因：效能度量看板无稳定取数接口，且实时宽表复算与拍板基线存在差异（见第八节）。**任何情况下不得把 probe 值静默写回配置，也不得为缺字段填估算值。**

### 五、新季度接入流程（ Checklist ）

1. 取该季度效能度量看板原生截图，记录受理数、月份分布、状态构成、端到端/IT 交付、流动效率、版本排期交付数。
2. 在 `quarter_config.json → quarters` 新增 `"YYYYQn"` 段，填 `kpi` 全部字段，`ready: true`；未知字段写 `null` 并保持 `ready: false`（脚本会拒绝生成）。
3. 若换了新的述职母版或目录文案，同步 `paths.main_html` / `paths.base_html` / `base_agenda` / `agenda_tpl` / `layout.total_pages`。
4. 跑 `$PY $S/build_quarter_pages.py --quarter YYYYQn --refresh --probe`。
5. 看输出的 **「在线数据源变化」** 提示与目录 02 模块 desc；逐页核对页数、页码、零溢出（第十节）。
6. 汇报时若系统名/分组被维护者改名，带一句说明，旧 xlsx 与旧 HTML/PDF 留备份。

### 六、幂等、目录与页码规则

`insert_quarter_pages.py` **永远从 `base_html`（12 页原始母版）读取**重建，因此重复执行不会重复插页或重复注入 CSS。一次完成：两段 CSS 注入 head → P7 标题/tag/`.bp` 替换 → SLIDE 8 前插 P8 → 02 模块改为「需求指标与交付实证（P07~P08）」双页导航、03/04 模块页码与 pill 序号 +1 → 页脚 `x/13`、`ht-num` 01~10、压轴讨论页 `.logo-box` 内序号 10→11、注释编号顺延。落位即新顺序（②指标 → ③数字化），`layout` 锚点不可改动。生成后校验 `slides == total_pages`，旧标题残留为 0。

### 七、数据源变化自动比对

`gen_release_dashboard.py` 每次输出 `release_stats_<tag>.json`（版本数/次数/系统分布/月度/问题/占比）；`build_quarter_pages.py` 运行前后读取快照，若 `total / times / systems / by_system / by_month / registered / problems / all_versions` 有变化，打印 `⚠ 在线数据源变化: 旧 → 新` 并要求在汇报中说明。**2026-11-11 实测生效**：9 月表「参数中心」被维护者统一改为「参数后台」，系统数 3→2，脚注同步改为动态系统名。

### 八、口径探测与已知差异

`$PY $S/probe_quarter_metrics.py --quarter 2026Q3`：拉实时宽表（本次 13,076 行），按 `demandReceiver` 含吴进 + `storyPlanLineDate` 落季度 + 排除占位 + `demandId` 去重，输出 `probe_<quarter>.json`。**Q3 复算 49 项，与基线 85 不一致，差异仍待与用户确认上午取数脚本字段/数据源后再处理。**

教训已固化：宽表里没有「受理时间」字段，时间类字段多为计划/完成日期，**只允许字段名含 `receiv`/`accept` 时输出受理月份**，否则明确标注「未输出」——绝不把 `demandEsDuedate` 之类误当受理月份（本次已修正）。

### 九、季度配置状态

| 季度 | ready | 说明 |
| --- | --- | --- |
| `2026Q3` | ✅ true | 受理 75 / 排期 85 / 26.95 天 / 19.55 天 / 35.04%；月份 33·24·18，状态 60·7·8，提出 15 项为子集 |
| `2026Q4` | ❌ false | 为进行时，已知受理 13 / 排期 54 / 覆盖版本 7 / 月份 10 月 11、11 月 2；**缺 `status`、`e2e_days`、`it_days`、`flow_eff`、`proposed`**，等效能看板季度数据齐备后补齐并置 true |

### 十、验证清单（每次生成后）

- 主 HTML `.slide` 数 = `total_pages`；P7 标题「本季度需求指标看板」、P8「版本集成发布情况」；旧标题零残留。
- 逐页 `scrollHeight <= clientHeight + 1`（含 `.q3kpi-wrap` / `.rel-wrap` 内层），页脚 `02/13 … 12/13` 连续，`ht-num` 01~10 连续。
- PDF 页数 = `total_pages`，每页均可抽取文本；目录 02 模块含两个页面导航 + 1 条指标 pill。
- 两页独立 SVG/HTML 与内页截图目视检查：数字、柱高、状态条、脚注无重叠截断。

### 十一、复盘与已固化优化点

1. **配置驱动取代硬编码**：Q3 快照脚本里 11 个模块常量、插页脚本里 11 条 `AGENDA_REPL` 全部抽出，换季度只改配置 + 一个参数；一键链路实跑后**除数据源变更影响的 P8 外，其余 12 页渲染文本与交付版逐字一致**。
2. **数据边界写进规范**：明确「发布页全自动 / 指标页半自动」，避免误以为可以全自动抓数而拿错口径上版。
3. **变化可观测**：统计快照比对让在线文档被维护者改名/补录时自动暴露，避免悄悄变数。
4. **口径不误标**：probe 只在字段名可信时输出受理月份，其余明确写「未输出」。
5. **质量门禁内建**：一致性校验（月份和、状态和 = 受理总数）与 `ready` 开关，杜绝为凑版式编数字。
