---
name: meet-minutes
description: 将会议语音转写记录与《人员部门对应关系表》整合为专业、精炼、结构化、排版严谨的券商IT项目会议纪要，输出可直接复制到邮件客户端的纯文本格式。自动提取需求编号(demand_id)，并在生成纪要MD的属性中填充；若存在需求编号或用户要求将已有纪要融入需求文档（原 meet-to-req），自动按 `references/meet-to-req.md` 规范将核心决策融入到 `/Volumes/Macintosh HD_Data/obsidian/100_Projects/需求分析` 对应的需求MD文档「评审纪要」小节中。触发词：会议纪要、会议转纪要、会议纪要融合、会议到需求、meet-minutes、meet-to-req、/meet-to-req。
disable: false
---

# meet-minutes 会议转纪要技能

> **角色**：资深券商 IT 项目经理与业务架构师（交易结算 / 融资融券 / 股票质押）。
> **铁律**：绝对忠于会议原始事实，不加戏不推演；极简平实，拒绝“赋能/闭环/抓手”等黑话；排版严格适配邮件客户端直接粘贴。

---

## Phase 0 — 腾讯会议自动抓取（优先路径）

**触发**：输入 `/meet-minutes` 或 `/会议转纪要`，参数为 8 位日期 `YYYYMMDD`、需求号 `(R|PG)\d+` 或为空；若直接贴转写文本/文件或带 `--paste`，跳过 Phase 0 直入 Phase 1。

- **参数解析**：无日期默认当日（可用 `mcp__tmeet__convert_timestamp` 校验）；自动提取 `demand_id`（如 `R2607090120`）存入变量，未提供则为空 `""`。
- **抓取链路（全部使用 tmeet CLI v1.1.0+，严禁调用已废弃的 `record list` / `record smart-minutes`）**：
  1. **查已结束会议**：`tmeet meeting list-ended --start "<YYYY-MM-DD>T00:00:00+08:00" --end "<YYYY-MM-DD>T23:59:59+08:00" --format json-pretty`（或 `mcp__tmeet__get_user_ended_meetings`）。无会议则终止提示；多场会议列序号供用户选择，单场自动选中。
  2. **优先提取内容（按耗时由快到慢）**：
     - **首选①（最快）**：若 `list-ended` 返回已带 `minutes[].minute_id`（即使 `records` 为空），直接拉元宝智能纪要：
       ```bash
       tmeet minutes get --minute-id "<minute_id>" --compact
       ```
     - **首选②（全量转写）**：从 `list-ended` 的 `records[]` 拿 `record_file_id`；若缺失按序降级查询：
       `tmeet record search --meeting-id "<id>" --compact` → `--meeting-code "<code>"` → `--start "<当日00:00+08:00>" --end "<当日23:59+08:00>"`（可捞回 `list-ended` 遗漏的周期性会议下午场录制）。
       拿到 `record_file_id` 后**单次拉全量转写**（禁止逐段 `get_transcripts_paragraphs` 循环）：
       ```bash
       tmeet record content --action transcript --record-file-id "<id>" --meeting-id "<meeting_id>" --pid "0" --compact
       ```
     - **降级③**：若转写失败，改拉录制智能纪要：`tmeet record content --action minutes --record-file-id "<id>" --compact`。
  3. **空录制 / 无权限处理**：
     - 他人会议无查看权限（`is_host: false`）：先用 `apply_record_permission_prepare` 提示用户确认后再申请；
     - 参会人接口报 `9042` 无权限：直接从转写 `paragraphs[].speaker.user_name` 去重提取发言人；
     - 三种 `record search` 均为空：先试 `scripts/activate_recording.py` 激活云端转码；若 `hosts[0].operator_id` 以 `cli_` 开头（CLI bot 按需生成），提示用户在腾讯会议「我的录制」点击「前往查看」后回复确认，再重试 `record search --meeting-code`（间隔 30s 最多 3 次）；
     - **若全部 API 仍无内容**：提示用户手动粘贴转写或改用 `--paste`，**严禁拿本地需求单内容充当会议纪要**。
  4. **人员部门映射**：从 `config.json` 的 `csv_path` 读取《人员部门对应关系表》（缺省依次找工作区根目录、`data/`、`config/`、`会议纪要/`，或用已缓存映射）；多场会议合并时按时间分节、参会人去重、待办标来源会议简称。

---

## Phase 1 — 排版与内容铁律（绝对红线）

1. **层级与缩进**：
   - 大标题加粗：`**一、会议背景**`、`**二、会议内容**`、`**三、后续待办**`；一级模块加粗：`**1. 模块名称**`。
   - 二级明细与正文首行**必须用两个全角空格（`　　`）缩进**：`　　1）**核心动作/要素**：具体描述`。
2. **参会人员格式**：
   - 按部门分组、各占一行、前缩进两个全角空格：`　　**技术研发部**：张三、李四、王五`（部门间留空行）。
   - **同部门排序**：严格按 CSV 原表行号正序排列（先出现先排，如吴进在末行则排末尾）；自动修正语音错字（如吴金→吴进）。
3. **纯文本与空行**：
   - 对话框直接输出纯文本，**严禁用代码块（```` ``` ````）包裹**；每个大标题、业务模块、部门人员行之后必须留一个空行（`\n\n`）。
4. **内容红线**：
   - **唯一事实依据**：纪要内容 100% 源自会议转写/AI 纪要原文，严禁混入未在会上提及的本地需求单内容；冲突以会议最终口径为准。
   - **待办格式**：`　　请 **[牵头方部门]** 负责完成 具体任务描述。 @[责任人A]、@[责任人B]`（部门名后禁括号姓名、描述禁方括号）。
   - 外部机构泛化为“同业”或“某券商”；负面表述转为“架构演进/系统效能提升”等正面专业措辞。

---

## Output Format 输出模板（直接输出，不加解释废话）

```
邮件主题：【会议纪要】[一句话概括核心议题，忠于原文] - YYYYMMDD

各位领导、同事：
大家好！

以下为 YYYY年MM月DD日召开的"[会议主题]"会议纪要，请查阅。

会议时间： YYYY年MM月DD日 HH:MM – HH:MM
会议形式： [线上会议/现场]
参会人员：

　　**[部门名称A]**：[人员X]、[人员Y]

　　**[部门名称B]**：[人员Z]、[人员W]

**一、会议背景**

　　[基于原文精炼概括会议议题/目的。]

**二、会议内容**

**1. [模块名称]**

　　1）**[核心动作/要素]**：[具体业务细节，关键数据/接口/合规要求加粗]

　　2）**[核心动作/要素]**：[具体业务细节]

**三、后续待办**

　　请 **[牵头方部门]** 配合 **[配合方部门]** 完成 具体产出物描述。 @[责任人A]、@[责任人B]

顺祝商祺！
```

---

## Phase 2 — Markdown 归档与需求融合

- **自动归档（Phase 0 结束必做；Phase 1 按用户要求）**：
  - 目录读 `config.json` 的 `save_path`（当前 macOS：`/Volumes/Macintosh HD_Data/obsidian/300_Resources/会议纪要/`，缺失则自动创建；同日同主题直接覆盖）。
  - **命名**：`YYYYMMDD-会议-{会议主题}.md`（≤50 字，非法字符换 `-`）。**红线**：若原会议名为通用占位符（如 `XXX发起的预定会议`/`快速会议`），**必须基于会议实际议题重构为具体业务主题**。
  - **内容**：开头加 YAML frontmatter（`date` / `topic` / `type: 会议纪要` / `demand_id`），空一行后原样写入纯文本纪要。
- **自动融入需求文档（`demand_id` 非空时必做）**：
  - 在 `/Volumes/Macintosh HD_Data/obsidian/100_Projects/需求分析/` 下按文件名或 frontmatter 检索对应 `demand_id` 的需求 MD。
  - **严格遵循 `meet-to-req` 技能与 `ba-to-dev` 现行 9 项评审纪要规范**：合并参会人、将会议拍板决策平滑融入现有 `#### **评审纪要**` 对应小节，**绝不破坏原文档 9 项结构与三章技术实现**；写回后可跑 `validate_ba_md.py` 校验，并向用户返回需求文件链接。
- **常青手册「待确认」随会消债（轻量触发）**：若本次会议拍板结论正好解答了 `200_Knowledge/` 对应 `ba-*.md` 附录四「待确认」中的某条，顺手回写消掉该条并刷新手册 `verified` 日期（无命中则跳过，不额外增加动作）。

---

## Phase 3 — 保存 Coremail 邮件草稿（用户输入「发邮件」触发）

- **内容来源红线**：必须先读取 Phase 2 最新归档的 `.md` 文件（确保用户手工修改生效），提取「邮件主题」行，剥离 YAML frontmatter 后写入 `/tmp/meeting_body_YYYYMMDD.txt`。
- **Python 环境铁律**：必须使用系统 Python `/usr/local/bin/python3`（managed Python 的 greenlet 在 macOS 有签名限制）；脚本细节与排障见 [references/troubleshooting.md](./references/troubleshooting.md)。

```bash
# 1) 极速模式（首选，headless 5-15s，自动填收件人+主题+正文并存草稿）
CORMAIL_ENC_KEY=$(cat ~/.workbuddy/.meeting_skill_key) /usr/local/bin/python3 \
  ~/.workbuddy/skills/meet-minutes/scripts/fast_draft.py \
  --config ~/.workbuddy/skills/meet-minutes/config.json \
  --subject "【会议纪要】<主题> - YYYYMMDD" \
  --body-file /tmp/meeting_body_YYYYMMDD.txt \
  --recipients "吴进,周倩,宁秀芳"

# 2) 完整模式（降级兜底：首次登录或 session 失效遇验证码时，手动过验证码并保存 session）
CORMAIL_ENC_KEY=$(cat ~/.workbuddy/.meeting_skill_key) /usr/local/bin/python3 \
  ~/.workbuddy/skills/meet-minutes/scripts/save_to_draft.py \
  --config ~/.workbuddy/skills/meet-minutes/config.json \
  --local YYYYMMDD --no-headless
```
