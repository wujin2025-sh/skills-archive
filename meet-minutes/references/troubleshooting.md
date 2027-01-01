# meet-minutes 排障与实现参考（按需查阅）

## 1. CLI bot 主持会议（按需生成转写）
- **判定**：`tmeet meeting get --meeting-id "<id>"` 中 `hosts[0].operator_id` 以 `cli_` 开头。
- **原理**：云录制转写默认不自动生成，须先用 `scripts/activate_recording.py` 激活，或由用户在腾讯会议「我的录制」点击「前往查看」触发（通常 1~3 分钟完成），再重试 `tmeet record search --meeting-code "<code>" --compact`（最多 3 次，间隔 30s）。

## 2. Coremail KindEditor 富文本编辑器适配
- 写信页动态创建 `iframe.ke-edit-iframe`（`page.frames` 不含此动态 iframe），脚本通过 `element.content_frame()` 注入 HTML（双换行→`<div>`，单换行→`<br>`，`**加粗**`→`<b>`）并触发 `input`/`change` 事件；兜底 `textarea[name="ml-editor"]`。
- 密码支持明文或 `ENC:<Fernet密文>`（密钥存 `~/.workbuddy/.meeting_skill_key`，权限 600，运行前通过环境变量 `CORMAIL_ENC_KEY` 传入）。
- 两个脚本共享登录态 `~/.workbuddy/.cormail_storage_state.json`。

## 3. `save_to_draft.py --local YYYYMMDD` 说明
- 自动从 `config.json` 的 `save_path`（回退 `raw_transcript_path`）搜索 `YYYYMMDD*` 的 `.md`/`.txt`（同日同主题优先 `.md` 去重），优先取 YAML `topic` 作为标题（跳过章节标题行）。
- 执行 `--local` 时，工作目录需包含《人员部门对应关系表》CSV 或在 `config.json` 中配置 `csv_path` 绝对路径。
