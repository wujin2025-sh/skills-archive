# `design_doc_to_docx.py` 维护与参数参考（仅修改脚本时查阅）

以下参数与修复均已固化在 `design_doc_to_docx.py` 中，后续迭代脚本时**严禁回退**：

1. **Mermaid 渲染环境**：
   - 使用 Managed Node（`~/.chat/runtimes/darwin-x64/node/versions/22.22.2/bin/node`）+ Homebrew `mmdc`（`/usr/local/Cellar/mermaid-cli/11.15.0/libexec/lib/node_modules/@mermaid-js/mermaid-cli/`）+ Playwright `chromium_headless_shell` + `TMPDIR=/tmp`。
   - 高清参数：`fontSize: 20px`、`--scale 3 -w 3200 -H 1800`。
2. **Pandoc 关键扩展**：
   - 必须带 `-inline_notes`（防止 `^[1]^` 上标被误解析为内联脚注）和 `-implicit_figures`（禁用自动图注，避免与手动 `**图N　标题**` 重复；渲染图片 alt 置空）。
3. **样式与图片显示完整性（防 Word/WPS 空白段落）**：
   - `add_missing_pandoc_styles()` 必须补全 `FirstParagraph`、`BodyText`、`Compact`、`BlockText`、`CaptionedFigure`、`ImageCaption`、`TableCaption`；
   - `beautify_images()` 强制图片段落 `pStyle=CaptionedFigure`，满页宽 `PAGE_USABLE_EMU=14.64cm` 且受 `MAX_HEIGHT_EMU=20cm` 约束（同步更新 `wp:extent` 与 `a:ext`）；
   - `verify_docx_integrity()` 校验全部 `pStyle` 均在 `styles.xml` 有定义、图片宽高合规、`r:embed` 有效。
4. **标题编号、封面与目录**：
   - H1（`numId=0` 不编号）、H2→`ilvl=0`（`1、`）、H3→`ilvl=1`（`1.1`）、H4→`ilvl=2`；移除 Heading 样式自带 `numPr`；`SKIP_HEADING_TEXTS` 跳过「文档修订记录」「术语与缩略语」「参考文献」；编号前合并 run 剥离「（初稿）/（定稿）/（V0.x）」。
   - 封面标题行 `trHeight=4000` twips + 上下 `tcMar=400` twips，禁止 `w:trPr/w:jc`；TOC 域插在封面+修订记录分页符之后、正文之前，`cleanup_empty_paragraphs()` 清理连续空段落。
5. **表格美化现行参数**：
   - 表头灰底 `D9D9D9` + 深蓝字 `1F4E79` 10.5pt 加粗（行高 360 twips）；正文 10pt（最小行高 280 twips）；内边距上下 40 / 左右 108 twips；
   - 斑马纹（≥8 行偶数行）`E8E8E8`；窄表（≤4 列）居中；外框 0.5pt 黑 / 内框 0.25pt `BFBFBF`；
   - 列宽智能分配 `optimize_column_widths()`：中文 2 / 英文 1 权重，`MIN_COL_PCT=0.08`、`MAX_COL_PCT=0.45`、`MIN_COL_TWIPS=700`；
   - 状态列着色：已上线 `2E7D32` / 待上线·SIT·UAT `E65100` / —·不需要 `757575`；
   - 参考文献 `format_references()`：9pt、1.5 倍行距、悬挂缩进 0.74cm。
