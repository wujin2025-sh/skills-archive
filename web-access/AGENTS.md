# Web Access (Google Antigravity Adaptation)

通过本机日常浏览器（任意 Chromium 内核，按用户数据目录选定）的 CDP 连接完成浏览器与深度联网任务，面向 **Google Antigravity（反重力）** 架构深度适配，Node.js 22+，无需启动独立自动化浏览器。

- 使用流程、工具路由与子代理分治规范 → `SKILL.md`
- 环境检查、已有服务复用与后台启动 → `scripts/check-deps.mjs`
- 浏览器身份（数据目录路径，旧值 chrome / edge 等按平台映射）、偏好与端口发现 → `scripts/browser-discovery.mjs`
- 首次配置：列应用数据根目录的最外层文件夹名、在指定文件夹内探测数据目录 → `scripts/browser-probe.mjs`
- 本地多浏览器书签与历史记录检索（Chrome / Dia / Arc / Tabbit / Brave / Edge） → `scripts/find-url.mjs`
- 用户数据位置（`~/.web-access/`）与旧版本数据一次性迁移 → `scripts/user-data.mjs`
- HTTP API、标签页生命周期和服务维护门 → `scripts/cdp-proxy.mjs`
- 页面中的 iframe（列举、在其中执行、坐标点击路由到跨进程 iframe 的子 session）→ `scripts/page-frames.mjs`
- 唯一 CDP 连接所有者、并发握手、命令结算 → `scripts/cdp-connection.mjs`
- 跨平台集中维护 → `scripts/proxy-maintenance.mjs`
- API 契约 → `references/cdp-api.md`
- 回归验证 → `node --test scripts/check-deps.test.mjs scripts/cdp-connection.test.mjs scripts/cdp-proxy.test.mjs scripts/proxy-maintenance.test.mjs scripts/browser-discovery.test.mjs scripts/browser-probe.test.mjs scripts/page-frames.test.mjs scripts/user-data.test.mjs`（临时副本、临时 HOME、假浏览器和随机本机端口，不操作用户浏览器与真实用户数据）

## 核心约束

1. **Antigravity 安装位置**：推荐全局安装于 `~/.gemini/config/skills/web-access/`（Windows 为 `%USERPROFILE%\.gemini\config\skills\web-access\`），或项目级 `.agents/skills/web-access/`。
2. **与 Claude Code 等多 Agent 共存**：`cdp-proxy.mjs` 与 `cdp-connection.mjs` 保持与上游 `eze-is/web-access` v2.6.0 完全相同的协议与 revision 指纹，共享 `127.0.0.1:3456` 长驻服务与 `~/.web-access/`（`config.env`、`site-patterns/`）用户目录。健康的已有服务直接复用，严禁任务前后擅自停止共享服务。
3. **不猜端口、不擅自换浏览器**：日常只读所配置数据目录的 `DevToolsActivePort`（或 `config.env` 显式绑定的 `WEB_ACCESS_CDP_PORT`），不可用即硬错；首次配置只列应用数据根目录文件夹名并询问用户。
4. **Antigravity 子代理与沙盒规范**：并行 CDP 任务必须使用 `invoke_subagent(TypeName: "self")` 或 `run_workflow`（严禁使用无网络/无终端权限的只读 `research` 子代理）；读写 `~/.web-access/` 优先使用 Antigravity 原生 `read_file` / `write_file` / `edit_file` 工具。
