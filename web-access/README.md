# web-access for Google Antigravity（反重力专属满血联网 Skill）

专为 **Google Antigravity（反重力）** 深度适配的全栈联网与日常浏览器自动化 Skill。

本项目基于开源项目 [`eze-is/web-access` (v2.6.0)](https://github.com/eze-is/web-access) 针对 Antigravity 的全局自定义体系、内置工具生态、`self` 子代理沙盒机制与多浏览器环境完成架构级改造——**开箱即用，无需再让 Agent 临场改代码排坑**。

---

## ✨ 为什么给反重力装它？

Antigravity 原生的 `search_web` 适合查公开网页摘要，内置 `browser` 子代理运行在**无日常登录态的独立沙盒 WebView** 中，而 `chrome-devtools` MCP 采用全局单选页面机制（多任务并发易串台）。装上本 Skill 后，直接补齐三块核心拼图：

| 能力 | 说明 |
|------|------|
| **直连日常浏览器（自带登录态）** | 通过本机 `127.0.0.1:3456` 长驻 CDP Proxy 直连你每天使用的 Chrome / Arc / Dia / Brave / Edge 等任意 Chromium 浏览器，免重复登录直达小红书、X/Twitter、微博、知乎、GitHub、内网系统等 |
| **多子代理后台百页高并发** | 多个 `self` 子代理共享同一个 `:3456` Proxy，按 `targetId` 隔离各自的后台静默标签页，不抢鼠标焦点，闲置 15 分钟自动清理孤儿标签页 |
| **本地多浏览器书签与历史直查** | `find-url.mjs` 支持跨 **Chrome / Dia / Arc / Tabbit / Brave / Edge** 秒查本机浏览历史与书签（一句话找回“刚看过的那篇文章”或公司内网地址） |
| **跨会话站点经验自沉淀** | 自动将验证有效的 URL 规律、DOM 选择器与反爬暗坑按域名沉淀至 `~/.web-access/site-patterns/`，复用先验经验可将常见任务从 13 步/1 分 50 秒缩短至 3 步/12 秒 |
| **全栈智能路由 + Jina 省额度** | 按任务特征在 `search_web`、`curl + r.jina.ai`、CDP Proxy、`browser` 子代理与 `chrome-devtools` MCP 之间精准分工，绝不左右互搏 |
| **与 Claude Code 100% 互通共存** | 保持与上游 `v2.6.0` 完全一致的 `cdp-proxy.mjs` 协议指纹，若本机同时安装了 Claude Code 版 `web-access`，双方无缝共享同一个 `:3456` 代理进程与同一份 `~/.web-access/` 站点经验池 |

---

## 🚀 快速安装（3 选 1）

### 前置准备（只需设置一次）

1. 确保本机已安装 **Node.js 22+**（运行 `node -v` 检查）。
2. 在你主力使用的 Chromium 内核浏览器地址栏打开：
   - Chrome / Arc / Dia / Brave：`chrome://inspect/#remote-debugging`
   - Microsoft Edge：`edge://inspect/#remote-debugging`
3. 勾选 **Allow remote debugging for this browser instance**（看到下方显示 `Server running at: 127.0.0.1:9222` 等监听提示即可；首次连接时浏览器弹出确认框点一次「允许」）。

### 方式一：一句话让 Antigravity 自动安装与适配自检（最推荐，Mac / Windows 通用）

把下面这句话直接发给 Antigravity 对话框：

```text
帮我安装 web-access 技能，仓库地址是 https://github.com/danlxc/web-access-antigravity 。这套技能专为 Antigravity 打造，安装前请先理解它的核心原理和工作逻辑，再结合你的 Agent 架构与我这台电脑的系统、浏览器环境完成全局安装与配置自检，使其真正融入当前环境。
```

### 方式二：macOS / Linux 终端一行安装

```bash
mkdir -p ~/.gemini/config/skills && git clone https://github.com/danlxc/web-access-antigravity.git ~/.gemini/config/skills/web-access
```

### 方式三：Windows（PowerShell）一行安装

```powershell
New-Item -ItemType Directory -Force "$HOME\.gemini\config\skills" | Out-Null
git clone https://github.com/danlxc/web-access-antigravity.git "$HOME\.gemini\config\skills\web-access"
```

安装完成后无需重启 Antigravity，所有工作区自动识别生效；你既可以用自然语言直接下达联网任务，也可以在输入框敲 `/web-access` 显式调用。

---

## 🛠️ 相比 Claude Code 原版做了哪些 Antigravity 专属改造？

如果你直接把原版仓库照搬进 Antigravity，通常会踩到环境变量为空、工具名不存在、子代理无网络权限等坑。本仓库已完成全部底层适配：

1. **移除 `${CLAUDE_SKILL_DIR}` 断层，原生挂载全局技能目录**
   - 统一收敛至 Antigravity 官方全局自定义路径 `~/.gemini/config/skills/web-access`，支持 `/web-access` 斜杠命令唤起与跨项目按需渐进式加载（Progressive Disclosure）。
2. **重写 Antigravity 全栈联网工具矩阵**
   - 移除原版对不存在的 `WebSearch` / `WebFetch` 的调用及“霸道接管一切联网”的冲突描述，精准对齐 Antigravity 的 `search_web`、`curl + r.jina.ai`、CDP Proxy、内置 `browser` 预览子代理与 `chrome-devtools` MCP。
3. **绕开 `research` 子代理只读无网沙盒陷阱**
   - Antigravity 内置的 `research` 子代理运行在无网络、无 `run_command` 的只读沙盒中，无法访问本机 `:3456` 代理。本适配版在规范中强制绑定 `invoke_subagent(TypeName: "self")` 或 `run_workflow` 执行高并发后台多 Tab 调研。
4. **扩展多浏览器书签与历史记录检索（`scripts/find-url.mjs`）**
   - 在原版仅支持 Chrome / Edge 的基础上，新增 **Arc（含 Windows MSIX 路径）、Dia、Tabbit、Brave** 支持；内置 **Node.js 22.5+ `node:sqlite`** 引擎（Windows 无需额外安装 `sqlite3.exe` 开箱即用），并同步拷贝 SQLite `-wal`/`-shm` 实时读取刚刚打开的网页。
5. **修复首次握手超时死锁 + 原生支持多浏览器空间（Profile）隔离**
   - 新增 25 秒 WebSocket 握手超时自动熔断与单次唤醒轮询，避免用户漏看后台授权弹窗时 Proxy 永久卡在 `connecting` 状态死锁；`POST /new?context=<browserContextId>` 原生支持在指定 Chrome 空间内静默新建后台标签页。
6. **对齐终端沙盒（`enableTerminalSandbox`）与跨终端 `<SKILL_DIR>` 规范**
   - 统一采用 `<SKILL_DIR>` 真实绝对路径替换规则（全面兼容 macOS `zsh`、Linux `bash`、Windows `PowerShell` / `CMD` 以及 `npx skills` 安装路径）；规范使用原生 `read_file` / `write_file` 维护 `~/.web-access/` 配置与站点经验，截图统一写入临时目录后多模态直读。

---

## 💡 常用指令与玩法示例

安装后直接在 Antigravity 中对话即可：

- **免登录深度调研**：「用 web-access 帮我同时调研小红书、知乎和 X 上关于 xxx 的真实上手评价，汇总优缺点」
- **找回刚看过的网页**：「帮我从本地浏览器历史里找出我今天看过的那篇讲 DNS 的文章，提炼核心要点」
- **多子代理并发比价/对比**：「开 5 个子代理并行查看这 5 个开源项目的官网文档和最新 Release，做一份对比表」
- **手动执行环境自检或回归测试**：
  ```bash
  # 检查浏览器连接与站点经验列表
  node "$HOME/.gemini/config/skills/web-access/scripts/check-deps.mjs"

  # 查看或重启共享 CDP Proxy 服务
  node "$HOME/.gemini/config/skills/web-access/scripts/proxy-maintenance.mjs" status

  # 运行全量 230 项离线单元测试（不触碰真实浏览器与用户数据）
  cd "$HOME/.gemini/config/skills/web-access" && node --test scripts/*.test.mjs
  ```

---

## ⚠️ 使用须知

- 部分平台对浏览器自动化操作检测较严，存在账号限流或封禁风险，操作敏感社媒平台时建议使用小号。
- 遇到人机验证（CAPTCHA / 滑块 / 扫码）或支付确认页面时，Agent 会保留当前标签页并提示你在浏览器中手动完成后继续。

---

## 📄 License & Credits

- **License**: [MIT](./LICENSE)
- **Upstream**: 致谢原作者 [一泽 Eze](https://github.com/eze-is) 开发的优秀上游项目 [`eze-is/web-access`](https://github.com/eze-is/web-access)。
