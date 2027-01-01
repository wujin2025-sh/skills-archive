---
name: gtht-req-design-doc
description: '基于低延时/QFII 两融等专项笔记、会议纪要、常青规范与腾讯在线文档，生成券商系统总体设计文档，采用两阶段工作流（Phase1 生成 Markdown 内容草稿 → 用户评审完善 → Phase2 生成正式 .doc 文档）。支持腾讯在线文档（docs.qq.com）补充完善：用户提供链接后读取内容并提炼有价值信息补充进设计文档。Triggers: "生成设计文档"、"设计文档初稿"、"系统总体设计"、/gtht-req-design-doc、腾讯文档链接（docs.qq.com）补充完善。'
disable: false
---

# GTHT 需求设计文档生成（gtht-req-design-doc）

> **定位**：将本地专项笔记、会议纪要、常青规范与腾讯在线文档综合沉淀为面向研发/测试/业务三方的**系统总体设计文档**。（单条科技平台 `req_id` 需求文档请改用 `/ba-to-dev`。）

---

## 🔄 Phase 1：生成 Markdown 内容草稿

1. **素材聚合**：检索 `100_Projects/需求分析/`、`300_Resources/会议纪要/`、`200_Knowledge/` 常青规范，按主题聚合。
2. **标准骨架**（可按主题裁剪）：
   - 修订记录表（首行 V0.1 初稿）→ 术语与缩略语表（不编号）→ 概述与背景 → 总体架构设计 → 功能模块设计 → 接口设计 → 参数设计 → 数据流转与关键规则 → 非本组负责系统（仅列目标与责任方，不替其细化）→ 待确认事项（逐项列责任方与 `[N]` 来源）→ 风险与合规要点 → 参考文献（GB/T 7714，不编号）。
3. **写作与格式红线**：
   - **合规红线（严禁源码细节）**：严禁出现源文件名（`.cpp`/`.h`）、代码行号、源码路径与代码变量名；允许保留设计级标识符（表名、参数名、配置文件名、功能号）。清理无关关联需求时须同步清零其所有交叉引用。
   - **忠于事实**：未明确的系统名/接口号/表名字段统一标 `（具体实现以研发设计为准）`，绝不编造。
   - **标题与术语精简**：章节标题去掉括号补充说明（细节移入正文首句）；各 H2 开头加 1~2 句 `>` 导读段；正文用中文系统全称（不加 `(jzjy)`/`(dys)` 等拼音缩写，系统代号如 CTE 仅限架构图与交互表；"自研低延时"仅在与厂商对比时使用）。
   - **图表优先与统一编号**（选图、配色与宽高比规范见 [references/diagram_guide.md](./references/diagram_guide.md)）：
     - 流程/判定/拓扑/数据流/时序优先用 Mermaid，控制理想宽高比 `0.3 ≤ ratio ≤ 3.0`（防 Word 渲染过矮/超高）；
     - 全文手动统一编号：**图编号置图下方**（`**图N　标题**`）、**表编号置表上方**（`**表N　标题**`），元数据表不编号；脚本已禁用自动图注，勿依赖自动提取。
   - **表格注解与学术引用**：表格阅读说明（列标记/口径）放表格上方；正文来源统一用上标 `^[N]^`（文末「参考文献」按 GB/T 7714 列 `[EB/OL]`/`[Z]`/`[S]`，严禁在正文中散落含代理 IP/端口的技术过程注记）。
4. **落盘与门禁暂停**：输出至 `100_Projects/设计文档/<主题>系统总体设计.md`，呈现草稿后**必须暂停等待用户评审确认**，未经确认不得进入 Phase 2。

---

## 🌐 腾讯在线文档补充完善（Phase 1 评审中随时触发）

1. **按品类读取**（依赖 `tencent-docs` 技能，严禁跨品类）：
   - 提取 `file_id`（`sheet`→`sheet-mcp`、`doc`→`doc-mcp`、`slide`→`slide-mcp`，或主服务 `get_content`）；先 `python3 tencentdocs.py tdoc_init` 确认 `READY`，查 `tdoc_schema` 后再 `tdoc_call`。
   - **出网代理 `502` / 超时兜底**：查询当前系统代理（`networksetup -getwebproxy "Wi-Fi"`，勿硬编码），验证 `curl -x http://<代理> https://docs.qq.com/openapi/mcp` 返回 `401` 后，**同时覆盖大小写四套代理变量**调用：
     ```bash
     HTTPS_PROXY=http://<代理> HTTP_PROXY=http://<代理> http_proxy=http://<代理> https_proxy=http://<代理> \
       python3 tencentdocs.py tdoc_call <service> <tool> '[json_args]'
     ```
   - 读取仍失败时**如实告知用户**（建议稍后重试或粘贴/导出 xlsx），严禁臆造。
2. **融合与留痕**：将有价值的规则、参数、接口、边界并入对应章节，更新修订记录表，在文末「参考文献」增列在线文档条目（标题 + URL + 访问日期）。

---

## 📄 Phase 2：生成正式 Word（.docx）文档

**触发**：用户明确确认定稿（如“确认，生成 doc”），先在 Phase 1 MD 更新 V1.0 定稿修订行，再调用 `design_doc_to_docx.py`：

```bash
/Users/wujin/.chat/runtimes/darwin-x64/python/versions/3.13.12/bin/python3 \
  /Users/wujin/.workbuddy/skills/gtht-req-design-doc/design_doc_to_docx.py \
  "<input.md>" "<output.docx>" \
  --title "文档标题" --epic "PG202204-xxxx" \
  --author "吴进" --dept "技术研发部" --date "YYYY-MM-DD" \
  --ref-doc "/Volumes/Macintosh HD_Data/WorkBuddy/tmp/PG202204-0215-低延时银保节点余券划转T+1可用方案设计概要.docx"
```

- **可选参数**：`--subtitle`（副标题）、`--skip-mermaid`（无图加速）。
- **自动完成与校验**：脚本内置 Mermaid 高清渲染、pandoc 转换（`-inline_notes -implicit_figures`）、封面/修订表/目录/多级编号、缺失样式补全、表格列宽与图片尺寸美化，以及 `verify_docx_integrity()` 完整性检查（发现告警须修复后再交付）。修改脚本参数或排障时查阅 [references/docx_script_notes.md](./references/docx_script_notes.md)。
- **落盘与登记**：输出 `100_Projects/设计文档/<主题>系统总体设计.docx`，并在 `999_Meta/log.md` 追加一行记录（含在线文档来源）。
