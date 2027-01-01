---
name: spb-mail
description: '国泰海通版本发布邮件内容生成工具。根据中心+日期，从 SVN 获取当日提交记录（分支级过滤）、 从 Excel 读取 Task 信息、计算升级包
  MD5，生成结构化 TXT + HTML 邮件内容，并支持一键自动保存草稿及发送邮件。 已融合 spb-check：自动定位版本包文件夹并与 excel_output.txt（或
  upt_excel_output.txt）做双向内容核对，核对结果一并写入邮件正文。 支持多中心配置（JZJY集中交易、CSZX参数中心），区分 Task新增/更新
  双模式。 触发词：版本邮件、发布邮件、release mail、版本报告、release report、发版邮件、 生成邮件、邮件内容、发邮件、发送版本邮件、spb-mail、spb-check、版本包比对。'
disable: false
---

# 版本邮件（spb-mail）

从 SVN（分支级过滤）+ Excel + 升级包 ZIP 提取信息并自动执行 `spb-check` 双向核对，生成 `release_report.txt` / `release_report.html`，支持一键存 Coremail 草稿或发送。

## 中心配置

| 中心 | 系统 | 版本前缀 | 数据子目录 | 邮件主题（`add` / `upt`） |
| :--- | :--- | :--- | :--- | :--- |
| `JZJY` | 集中交易 | `SPB_V2.2.19_{日期}` | `jzjy/` | `【版本发布】` / `【版本更新】` + `SPB_V2.2.19_{日期}` |
| `CSZX` | 参数中心 | `CSZX-{日期}` | `jygl/` | `【版本发布】` / `【版本更新】` + `CSZX-{日期}` |

## 工作流程

### Step 1：确定参数与目录
- 参数：`中心`（`JZJY` / `CSZX`）、`日期`（8 位 `YYYYMMDD`）、`类型`（省略=`add` 新增，提及「更新/upt」=`upt`）；缺日期则询问。
- 工作目录：包含 `jzjy/` 和 `jygl/` 子目录的项目根目录。

### Step 2：生成邮件与包内容核对
```bash
cd <项目目录> && python3 ~/.workbuddy/skills/spb-mail/scripts/release_mail.py <中心> <日期> [upt]
```
- 脚本自动完成 SVN 分支日志提取、Excel 读取、ZIP MD5 计算与 **spb-check 双向核对**（比对版本包与 `excel_output.txt` / `upt_excel_output.txt`），输出 `release_report.txt`（首行含 `主题：`）和 `release_report.html`。

### Step 3：汇报摘要并同步 HTML 到对话
1. 简要汇报：版本号 + 中心、Task 数量（新增/更新）、本分支 SVN 提交数、`spb-check` 核对结果（通过/警告/缺失项）。
2. 将 `release_report.html` 核心内容（标题 + Task + MD5 + 变更）同步打印至对话窗口（SVN 路径 >5 条可折叠摘要）。

### Step 4：存草稿 / 发送邮件（用户输入「发邮件 / 存草稿」触发）
- **单一事实源**：收件人/抄送人一律以 [`scripts/recipients.py`](file:///Users/wujin/.workbuddy/skills/spb-mail/scripts/recipients.py) 为准，严禁手抄旧名单。
- **安全红线**：**默认仅存草稿**（不加 `--send`）；仅在用户明确要求直接发送并二次确认收件人/主题后才加 `--send`。
- **Python 环境**：脚本使用 Playwright，macOS 下必须用系统 Python `/usr/local/bin/python3`。

```bash
CENTER=JZJY  # 或 CSZX
TO=$(/usr/local/bin/python3 -c "import sys; sys.path.insert(0,'/Users/wujin/.workbuddy/skills/spb-mail/scripts'); from recipients import RECIPIENTS; print(' ; '.join(RECIPIENTS['$CENTER']['recipients']) + ' ;')")
CC=$(/usr/local/bin/python3 -c "import sys; sys.path.insert(0,'/Users/wujin/.workbuddy/skills/spb-mail/scripts'); from recipients import RECIPIENTS; print(' ; '.join(RECIPIENTS['$CENTER']['cc']) + ' ;')")

cd <项目目录> && /usr/local/bin/python3 ~/.workbuddy/skills/spb-mail/scripts/save_to_draft.py \
  --subject "<邮件主题>" --body-file "release_report.txt" \
  --recipients "$TO" --cc "$CC" [--send]
```
