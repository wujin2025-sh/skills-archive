# HTML/CSS 版式骨架与模板坐标参考（编写 HTML 时按需查阅）

## 1. 模板背景提取与封面/结语坐标

- 模板路径：`/Volumes/Macintosh HD_Data/Gemini/PPT/模板：2026年XX季度工作述职（姓名）.pptx`（1280×720px，EMU `9144000×5143500`）
- 提取 `ppt/media/` 下 `tpl_image4.png`（封面/结语背景，国泰海通 Logo + 上海天际线）到输出目录。
- **封面/结语铁律**：以 `tpl_image4.png` 全覆盖为背景，**只改汇报人姓名与汇报年月**（封面年月写**汇报发生月**，如 Q3 写 `2026年10月`），结语仅保留居中两行 `感谢聆听！` / `Thanks for listening！`（36px bold 白字，不加落款与承诺行）。

| 区域 | 元素 | left | top | width | height | 字号 |
| :--- | :--- | :-: | :-: | :-: | :-: | :--- |
| 封面 | 标题区（居中） | 55 | 158 | 1159 | 154 | 50px bold |
| 封面 | 汇报人 | 519 | 366 | 243 | 56 | 26px |
| 封面 | 中国·上海 / 年月 | 388 / 730 | 632 | 174 / 175 | 48 | 21px |
| 结语 | 感谢聆听两行居中 | 53 | 278 | 1189 | 130 | 36px bold |

## 2. 核心专项「少字多图」5 类纯 CSS 组件

CSS 源文件：`references/viz_components.css`；实战样例：`references/viz_samples/*.html`（仅作结构参考，数字/措辞按当季源 md 重写）；注入/替换工具：`scripts/viz_helper.py`。

| 组件 class | 适用内容 |
| :--- | :--- |
| `.viz-flow` + `.viz-node`(.hi/.ok/.warn) + `.viz-arw` | 链路、优先级、因果传递、系统流转 |
| `.viz-tl` + `.viz-tls` + `.viz-dot`(.done/.run/.next) | 时间轴、分期梯队、里程碑 |
| `.viz-bars` + `.viz-br/.viz-bl/.viz-bt/.viz-bf(.soft/.mist)/.viz-bv` | 分布、占比、多分类数量对比（分段和=总数） |
| `.viz-mat` + `.viz-mc` | 并列清单（≤6 项）、能力矩阵 |
| `.viz-chips` + `.viz-chip`(.hot/.ok/.gold) | 关键词、口径、难点标签 |

## 3. 内页基础 CSS

```css
.slide{width:1280px;min-height:720px;position:relative;overflow:hidden;background:#fff;}
.hdr{width:100%;height:68px;background:#fff;display:flex;align-items:center;border-bottom:2px solid #4F81BD;}
.hdr .ht{color:#004E97;font-size:13px;font-weight:600;letter-spacing:1px;padding-left:12px;}
.hdr .hn{color:#999;font-size:12px;margin-left:auto;padding-right:20px;}
.ftr{position:absolute;bottom:0;left:0;right:0;height:36px;background:#fff;border-top:1px solid #e0e8f0;display:flex;align-items:center;padding:0 20px;}
.ftr .fo,.ftr .fp{color:#999;font-size:11px;letter-spacing:1px;}
.ftr .fp{margin-left:auto;}
.bp{padding:22px 48px 24px 48px;height:calc(720px - 68px - 36px);display:flex;flex-direction:column;}
.stitle{display:flex;align-items:center;gap:12px;margin-bottom:16px;flex-shrink:0;}
.stitle .bar{width:5px;height:28px;background:linear-gradient(180deg,#0C72BB,#1F497D);border-radius:3px;}
.stitle h2{font-size:21px;font-weight:700;color:#004E97;}
.stitle .tag{font-size:11px;background:rgba(12,114,187,0.1);color:#0C72BB;border:1px solid rgba(12,114,187,0.3);border-radius:3px;padding:2px 8px;margin-left:8px;font-weight:600;}
.hl-red{color:#D9232E;font-weight:700;}
/* 高管总览条 */
.exec-summary-bar{background:linear-gradient(90deg,#102a45,#1F497D,#0C72BB);border-radius:6px;padding:12px 20px;display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;color:#fff;flex-shrink:0;}
.exec-item{display:flex;align-items:center;gap:12px;}
.exec-item .ei-val{font-size:24px;font-weight:800;color:#ffe082;font-family:Arial,sans-serif;line-height:1;}
.exec-item .ei-text{font-size:12px;color:#fff;line-height:1.35;}
.exec-divider{width:1px;height:26px;background:rgba(255,255,255,0.25);}
/* SCQA 卡片 */
.scqa-box{background:#fff;border:1px solid #dce8f5;border-radius:6px;padding:8px 12px;margin-bottom:8px;flex-shrink:0;}
.scqa-tag{font-size:10.5px;font-weight:700;padding:1px 6px;border-radius:3px;margin-right:6px;display:inline-block;}
.tag-s{background:#ffebee;color:#c62828;} .tag-a{background:#e3f2fd;color:#1565c0;} .tag-r{background:#e8f5e9;color:#2e7d32;}
/* 3浅1深 KPI 顶栏 */
.kpi-3l1d-grid{display:grid;grid-template-columns:1fr 1fr 1fr 0.95fr;gap:14px;margin-bottom:16px;flex-shrink:0;}
.kpi-light-card{background:linear-gradient(135deg,#eef5fc,#f7fbff);border:1px solid #d5e4f5;border-left:4px solid #0C72BB;border-radius:6px;padding:10px 16px;display:flex;flex-direction:column;justify-content:space-between;}
.kpi-light-card .kl-val{font-size:30px;font-weight:800;color:#D9232E;font-family:Arial,sans-serif;line-height:1;}
.kpi-dark-card{background:linear-gradient(135deg,#133962,#1F497D);border-radius:6px;padding:10px 16px;color:#fff;display:flex;flex-direction:column;justify-content:space-between;}
.kpi-dark-card .kd-val{font-size:32px;font-weight:800;color:#fff;font-family:Arial,sans-serif;line-height:1.05;}
/* 五阶递进蓝规划页 */
.planner-list{flex:1;display:flex;flex-direction:column;justify-content:space-between;gap:12px;}
.planner-row{flex:1;display:flex;align-items:stretch;gap:16px;}
.planner-tag{width:210px;flex-shrink:0;border-radius:4px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:10px 14px;text-align:center;color:#fff;}
.planner-tag.tag-step-1{background:#133962;} .planner-tag.tag-step-2{background:#1E4E87;} .planner-tag.tag-step-3{background:#2E6BB0;} .planner-tag.tag-step-4{background:#8FA3C0;} .planner-tag.tag-step-5{background:#B8C5D6;color:#133962;}
.planner-content.dashed-box{flex:1;border:1.5px dashed #4F81BD;border-radius:4px;background:#fbfdff;padding:10px 18px;display:flex;flex-direction:column;justify-content:center;gap:5px;}
/* 难点与建议对照 */
.cs-container{flex:1;display:flex;flex-direction:column;justify-content:space-between;gap:18px;}
.cs-row{flex:1;display:grid;grid-template-columns:1fr 1.35fr;gap:18px;align-items:stretch;}
.cs-box{display:flex;align-items:stretch;background:#f7faff;border:1px solid #dce8f5;border-radius:4px;overflow:hidden;}
.v-badge{width:38px;background:#004E97;color:#fff;display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:700;text-align:center;flex-shrink:0;}
.v-badge-sol{background:#0C72BB;}
```

## 4. 截图嵌入规范
- 图片先 `cp` 至 HTML 同目录并用相对路径引用；采用 `grid-template-columns: 1fr 1.6fr` 左指标/右截图双栏；
- 截图容器：`border-radius:10px; box-shadow:0 4px 20px rgba(0,60,120,0.15); border:1px solid rgba(12,114,187,0.15)`；下方加 10px `#999` 来源标注。
- 8 套完整版式示例（`layout_3light_1dark_matrix` / `layout_dual_hero` / `layout_ai_bar_chart` / `layout_steady_ops` / `layout_domain_planner` / `layout_challenge_solution` 等）如需逐行参考，可查同目录 `references/viz_samples/` 或备份原稿。
