---
name: web-access
license: MIT
description: "通过本机日常浏览器共享 CDP Proxy 执行需登录态/反爬的网页抓取与多 Tab 调研，支持检索本地浏览器书签/历史。公开检索用 search_web，性能调试用 chrome-devtools。触发词：/web-access、查浏览历史、查书签。"
metadata:
  upstream: https://github.com/eze-is/web-access
  version: "2.6.0-agy"
---

# web-access Skill（Google Antigravity 深度适配版）

基于 [`eze-is/web-access` v2.6.0](https://github.com/eze-is/web-access) 针对 **Google Antigravity（反重力）** 架构深度适配。默认全局安装路径为 `~/.gemini/config/skills/web-access`（macOS / Linux / Windows PowerShell 均可通过 `$HOME/.gemini/config/skills/web-access` 访问；若安装在当前工作区 `.agents/skills/web-access` 则优先取工作区路径）。

## 一、Antigravity 环境与架构关键事实（必读）

1. **技能脚本路径规则**（Antigravity 不注入 `${CLAUDE_SKILL_DIR}`）：
   - 当你在 `<skills>` 列表中激活并读取本 `SKILL.md` 时，已知本文件所在的实际目录绝对路径（下文统一记为 `<SKILL_DIR>`，如 macOS/Linux 默认全局路径 `/Users/<用户名>/.gemini/config/skills/web-access`，Windows 默认全局路径 `C:\Users\<用户名>\.gemini\config\skills\web-access`，或 `npx skills` 安装路径 `~/.agents/skills/web-access`、项目级 `.agents/skills/web-access`）。
   - **执行脚本时一律把 `<SKILL_DIR>` 替换为该真实绝对路径**（兼容 macOS `zsh`、Linux `bash`、Windows `PowerShell` 与 `CMD`，避免 Windows CMD 下 `$HOME` 或 `~` 未展开报错）。
2. **共享长驻代理与数据目录**：
   - 浏览器偏好与站点经验位于 `~/.web-access/`（Windows 为 `%USERPROFILE%\.web-access\`），不在 skill 目录内，升级不丢数据。
   - `127.0.0.1:3456` 的 `cdp-proxy.mjs` 是长驻后台服务（内置 25 秒连接握手超时防死锁，并与本机其他支持 `web-access` v2.6 的 Agent 共享连接与经验池）。**只要健康可用就直接复用，绝不在前置检查或任务结束时擅自重启或停止它**。
3. **终端沙盒与原生文件工具最佳实践**：
   - `run_command` 可正常访问 `127.0.0.1:3456`、运行 `check-deps.mjs` / `find-url.mjs` 并读写系统临时目录（`/tmp` 或 `os.tmpdir()`）。
   - **读取或写入 `~/.web-access/site-patterns/{domain}.md` 与 `~/.web-access/config.env` 时，优先使用 Antigravity 原生的 `read_file`、`write_file`、`edit_file` 工具**（避免开启 `enableTerminalSandbox` 时跨目录 shell 重定向触发 `EPERM` 或转义损坏）。
   - 调用 `/screenshot` 保存截图时，`file` 参数统一传临时目录路径（如 macOS/Linux 下的 `/tmp/web-access-shot.png`），随后直接用 `read_file` 工具多模态识图。
4. **多浏览器空间（Profile / `browserContextId`）原生隔离**：
   - 若用户同时打开了多个浏览器空间（Profile），`/targets` 会返回每个标签页所属空间的 `browserContextId`。
   - 需要进入某个特定已登录空间新建后台标签页时，直接调用 `POST "http://127.0.0.1:3456/new?context=<browserContextId>"`（body 传目标 URL），即可在该空间内静默新建后台标签页，无需改动或占用用户正在浏览的页面。
5. **安全与合规边界**：
   - 当次对话首次通过 CDP 操作第三方站点前，向用户展示风险提示：
     > 温馨提示：部分站点对浏览器自动化操作检测严格，存在账号封禁风险。已内置防护措施但无法完全避免，继续操作即视为知悉。
   - **严禁绕过验证码或支付门禁**：遇到 CAPTCHA、滑块、扫码、“验证你是真人”等人机验证，或支付确认页面时，**严禁使用任何脚本或自动点击尝试破解绕过**；必须保留当前标签页，告知用户在浏览器中手动完成后再继续。

---

## 二、前置检查（进入 CDP 操作前执行）

在开始 CDP 浏览器操作或查看已有站点经验前，先运行前置检查（已有健康连接会直接复用）：

```bash
node "<SKILL_DIR>/scripts/check-deps.mjs"
```

**Node.js 22+** 必需（使用原生 WebSocket）。

按退出码处理：
- `exit 0` → Proxy 已就绪，同时输出 `~/.web-access/site-patterns/` 下已有的站点经验列表，直接调用 Proxy HTTP API。
- `exit 2` → 尚未配置默认浏览器且无可复用服务，进入首次配置：
  1. 从脚本列出的应用数据根目录文件夹名中认出 Chromium 系浏览器（如 `Google`、`Microsoft Edge`、`BraveSoftware`、`Arc`、`Dia`、`Tabbit`、`Vivaldi`）。
  2. 运行 `node "<SKILL_DIR>/scripts/browser-probe.mjs" <文件夹名>` 探测数据目录与远程调试状态。
  3. 将探测结果告知用户并询问使用哪个（即使只找到一个也要询问）。
  4. 用 `write_file` / `edit_file` 将选定的数据目录（含 `Local State` 的那一层）写入 `~/.web-access/config.env` 的 `WEB_ACCESS_BROWSER=<路径>`。
  5. 若远程调试未开启，提示用户在浏览器地址栏打开 `chrome://inspect/#remote-debugging`（Edge 为 `edge://inspect/#remote-debugging`）勾选 **Allow remote debugging for this browser instance**，再重跑检查。
- `exit 1` → 按 stdout 提示处理（例如先启动对应浏览器再重试，或请用户在浏览器授权弹窗点击「允许」；若属配置错误只需修正 `config.env`，不要停止共享服务）。

集中维护或切换浏览器时使用跨平台维护脚本（忙碌时拒绝停止以保护并发任务）：

```bash
node "<SKILL_DIR>/scripts/proxy-maintenance.mjs" status
node "<SKILL_DIR>/scripts/proxy-maintenance.mjs" restart
```

---

## 三、浏览哲学与 Antigravity 工具调度矩阵

### 1. 四步决策循环（像人一样思考，目标驱动）

- **① 拿到请求，定义成功标准**：先明确什么算完成——需要拿到什么一手信息、完成什么页面交互、达到什么结果？这是后续一切判断的锚点。
- **② 选择最可能直达的起点**：公开关键词用 `search_web`；已知公开静态文章用 `curl` + Jina；需要登录态、交互操作或已知静态方式不可达的反爬平台（小红书、微博、X/Twitter、知乎站内搜索等）→ **直接进浏览器 CDP**，不在静态层浪费轮次。
- **③ 过程证据校验**：每一步结果都是证据而非二元成败。搜索无果可能是目标不存在或入口错了；重试无改善立即换方向。遇到弹窗或登录遮罩，先用 `/eval` 判断目标内容是否已在 DOM 中——没挡住就直取，真挡住了再处理。
- **④ 对照标准完成判断**：确认达成目标后立即停止并清理自建标签页，不过度操作浪费额度。

### 2. Antigravity 全栈联网工具分工（避免工具冲突）

确保信息真实性，**一手来源（官网、官方文档、原始页面、源码）永远优于二手报道**：

| 场景 | 在 Antigravity 中选用的工具 |
|------|------|
| 搜索摘要或关键词结果，发现一手信源入口 | 内置 **`search_web`** 工具 |
| URL 已知的公开文章/博客/文档，需干净正文并节省 Token | `run_command` 调用 `curl -sL "https://r.jina.ai/<URL>"`（Jina Reader，限 20 RPM，适合正文类页面；数据看板/商品页慎用） |
| URL 已知，需原始 HTML 源码（meta、JSON-LD 等结构化字段） | `run_command` 调用 `curl -sL` + Python/Node 提取 |
| **非公开内容、强反爬平台（小红书/X/微博/知乎等）、需日常登录态、自由站内导航交互、多 Tab 后台并发、跨站 iframe、视频抽帧** | **本 Skill 的浏览器 CDP Proxy**（`http://127.0.0.1:3456`） |
| 查找用户本人在本机访问过的页面或组织内网系统地址 | 本 Skill 的 **`find-url.mjs`**（支持 Chrome / Dia / Arc / Tabbit / Brave / Edge） |
| 用户要求在 Antigravity 侧栏内置预览窗打开/展示页面（如 `localhost` 预览） | 内置 **`browser` 子代理**（独立无登录态沙盒 WebView） |
| 前端工程调试、性能剖析（LCP/Trace）、内存快照、CSS/无障碍审计 | **`chrome-devtools` MCP**（注意勿与本 Skill 同时附着操控同一 Tab） |

---

## 四、本地浏览器书签与历史检索（`find-url.mjs`）

当用户指向**本人访问过的页面**（“我刚看过的那篇讲 X 的文章”“上次打开过的 XX 面板”）或**组织内部系统**（公网搜不到的目标）时，检索本地 Chromium 系浏览器书签与历史：

```bash
node "<SKILL_DIR>/scripts/find-url.mjs" [关键词...] [--only bookmarks|history] [--browser chrome|dia|arc|tabbit|brave|edge] [--limit N] [--since 1d|7h|YYYY-MM-DD] [--sort recent|visits]
```

- 关键词空格分词、多词 AND 匹配 `title + url`；默认自动遍历本机所有已安装的受支持浏览器。
- 优先使用 Node.js 22.5+ 内置 `node:sqlite`（无需额外安装 `sqlite3` 命令行，Windows 开箱即用），并连同 `-wal`/`-shm` 复制到临时目录安全查询最新实时浏览记录。

---

## 五、浏览器 CDP Proxy 操作指南

默认在自己创建的**后台标签页**（`/new`）中进行操作，不抢屏幕焦点、不主动触碰用户已有标签页；任务结束必须用 `/close` 关闭自己创建的标签页。

### 1. Proxy HTTP API（`http://127.0.0.1:3456`）

```bash
# 列出已打开的 tab
curl -s http://127.0.0.1:3456/targets

# 创建新后台 tab（URL 必须走 POST body 原样传入；多浏览器空间下可选加 ?context=<browserContextId>）
curl -s -X POST --data-raw 'https://example.com' http://127.0.0.1:3456/new
curl -s -X POST --data-raw 'https://example.com' "http://127.0.0.1:3456/new?context=BROWSER_CONTEXT_ID"

# 页面基础信息（title、url、readyState）
curl -s "http://127.0.0.1:3456/info?target=ID"

# 执行任意 JS（支持 async/awaitPromise；返回可序列化值，大对象用 JSON.stringify）
curl -s -X POST "http://127.0.0.1:3456/eval?target=ID" -d 'document.title'

# 在已有 tab 导航（URL 走 POST body）与后退
curl -s -X POST --data-raw 'https://example.com' "http://127.0.0.1:3456/navigate?target=ID"
curl -s "http://127.0.0.1:3456/back?target=ID"

# 点击：JS click（快）/ CDP 真实鼠标手势 clickAt / 视口坐标点击 clickXY（可点进跨站 iframe 且不激活标签页）
curl -s -X POST "http://127.0.0.1:3456/click?target=ID" -d 'button.submit'
curl -s -X POST "http://127.0.0.1:3456/clickAt?target=ID" -d 'button.upload'
curl -s "http://127.0.0.1:3456/clickXY?target=ID&x=120&y=90"

# 跨站 iframe：先列 frameId，再在指定 iframe 隔离环境内执行 JS
curl -s "http://127.0.0.1:3456/frames?target=ID"
curl -s -X POST "http://127.0.0.1:3456/eval?target=ID&frame=FRAME_ID" -d 'document.body.innerText'

# 文件上传（DOM.setFileInputFiles，直接设置本地文件路径绕过系统对话框）
curl -s -X POST "http://127.0.0.1:3456/setFiles?target=ID" -d '{"selector":"input[type=file]","files":["/path/to/file.png"]}'

# 滚动触发懒加载
curl -s "http://127.0.0.1:3456/scroll?target=ID&y=3000"
curl -s "http://127.0.0.1:3456/scroll?target=ID&direction=bottom"

# 捕获渲染截图到临时目录，再用 read_file 多模态识别（含 <video> 当前帧）
curl -s "http://127.0.0.1:3456/screenshot?target=ID&file=/tmp/web-access-shot.png"

# 关闭自己创建的 tab（严禁关闭用户原有 tab）
curl -s "http://127.0.0.1:3456/close?target=ID"
```

完整端点说明、iframe 坐标换算与错误码排查见 [`references/cdp-api.md`](./references/cdp-api.md)。

### 2. 页面就绪判断与核心技术事实

- **文档加载完成 ≠ 目标内容出现**：`/new` 或 `/navigate` 返回仅代表基础文档加载，SPA 异步渲染、验证页或跳转可能仍在继续。导航后先用 `/eval` 检查目标内容；若尚未出现，在默认 15 秒窗口内观察 URL 与 DOM 变化，确认拿到目标或存在明确阻碍后再下一步。
- **以 DOM 数据结构为单位思考**：折叠区块文字、轮播非当前帧图片、Shadow DOM（`shadowRoot`）内容均可由 `/eval` 直接提取；提取懒加载图片 URL 前先 `/scroll?direction=bottom`。公开媒体下载到本地后用 `read_file` 查看，比全屏截图更准。
- **保留站点内原生完整链接**：站内卡片/条目点击或提取出的 URL 天然携带必需上下文参数（如 `xsec_token`），必须保留完整参数通过 `--data-raw` 传入 `/new` 或 `/navigate`；平台提示“内容不存在”常因手动拼 URL 缺失参数而非内容真被删。
- **登录判断唯一标准——目标内容拿到了吗？** 只有确认未登录导致无法获取目标内容时，才保留页面并告知用户：
  > 当前页面在未登录状态下无法获取[具体内容]，请在你的浏览器中登录 [网站名]，完成后告诉我继续。

---

## 六、并行调研：Antigravity 子代理分治规范

当任务包含多个**相互独立且工作量较大**的调研目标（如同时调研 N 个项目或多个平台）时，鼓励分治给子代理并行执行，兼具速度与主上下文 Token 保护。

- **⚠️ 子代理类型铁律**：在 Antigravity 中调用 `invoke_subagent`（或 `run_workflow`）执行并行联网/CDP 任务时，**必须指定 `TypeName: "self"`**（或使用 `define_subagent` 开启 `EnableWriteTools: true`），**严禁使用 `TypeName: "research"`**！因为 Antigravity 内置的 `research` 子代理运行在无网络、无 `run_command` 的只读沙盒中，无法连接 `127.0.0.1:3456` 或执行 `curl`/`node`。
- **共享 Proxy，Tab 级隔离**：所有 `self` 子代理共享同一个浏览器实例与 `:3456` Proxy，各自 `/new` 创建后台 `targetId`、完成后各自 `/close` 自己的 `targetId`，互不干扰且不停止共享服务。
- **子代理 Prompt 写法（目标导向，避免动词暗示）**：
  - 在子代理 Prompt 中注明：`请先加载并遵循 web-access skill（~/.gemini/config/skills/web-access/SKILL.md）`。
  - 只描述**目标与交付标准**（「调研」「获取」「核实」），避免用「搜索」「爬取」等暗示手段的动词（防止子代理被锚定到 `search_web` 而在反爬站点反复撞墙）。

---

## 七、一手信息核实与站点经验沉淀

### 1. 一手信息核实
搜索引擎只是定位线索的入口，多家二手媒体循环引用同一错误不等于事实。政策法规查发布机构官网、企业公告查官方新闻页、学术声明查原论文、工具用法查官方文档或源码；若仅能获取权威媒体原创报道或单一来源，须向用户明确说明。

### 2. 站点经验（`~/.web-access/site-patterns/{domain}.md`）
- **先读后做**：前置检查输出的 `site-patterns` 列表中若有目标域名，必须先用 `read_file` 读取 `~/.web-access/site-patterns/{domain}.md` 获取先验知识（平台特征、有效 URL 模式、选择器、已知陷阱）。若因网站改版失效，回退通用探索并更新该文件。
- **验证后沉淀**：CDP 操作成功并验证了值得复用的新站点规律后，用 `write_file` / `edit_file` 写入 `~/.web-access/site-patterns/{domain}.md`（只写验证过的事实，标注 `updated` 日期）：

```markdown
---
domain: example.com
aliases: [示例, Example]
updated: 2026-12-01
---
## 平台特征
架构、反爬行为、登录需求、内容加载方式等已验证事实

## 有效模式
已验证的 URL 模式、操作策略、选择器

## 已知陷阱
什么会失败以及为什么
```

## References 索引

| 文件 | 何时加载 |
|------|---------|
| [`references/cdp-api.md`](./references/cdp-api.md) | 需要查看 CDP Proxy 详细端点参数、跨站 iframe 坐标换算、错误处理时 |
| `~/.web-access/site-patterns/{domain}.md` | 确定目标站点且存在匹配经验文件时，用 `read_file` 读取 |
