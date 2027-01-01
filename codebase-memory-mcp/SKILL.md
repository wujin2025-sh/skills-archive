---
name: codebase-memory-mcp
description: 高性能 AI 代码库知识图谱与记忆引擎（GTHT 证券五库实战版）。通过 Tree-sitter AST 持久化 SQLite 知识图谱，内置集中交易(jzjy)/集中清算(jzqs)/低延时(dys)/参数中心(cszx)/全局风控(grc)五大核心库精确路由、证券 C++ GBK 兜底与已知源码盲区表、4 套亚秒级 BA 查询配方及索引瘦身运维命令。触发词：codebase-memory、代码图谱、查调用链、爆炸半径、影响范围、索引代码库、图谱体检。
disable: false
---

# Codebase Memory MCP（GTHT 五大核心代码库实战手册）

> 基于 [DeusData/codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp)（本机二进制 `~/.local/bin/codebase-memory-mcp`，v0.10.0）。
> 通用调用优先级（Scout/Verify/Auditor 证据层级与 `check_index_coverage`）遵循全局规则，本手册聚焦 **GTHT 五大库精确路由、C++ 避坑配方与索引运维**。

---

## 一、本机 5 大核心代码库精确路由表（免每次盲跑 `list_projects`）

| 业务系统简称 | 图谱 `project` 精确名 | 本地源码根目录 | 规模参考（节点 / 边） |
| :--- | :--- | :--- | :--- |
| **集中交易 (`jzjy`)** | `Volumes-Macintosh-HD_Data-Project-jzjy-spbsrc` | `/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc` | 37.3 万 / 140 万 |
| **集中清算 (`jzqs`)** | `Volumes-Macintosh-HD_Data-Project-jzqs-src-src` | `/Volumes/Macintosh HD_Data/Project/jzqs/src/src` | 43.5 万 / 196 万 |
| **低延时 (`dys`)** | `dys` | `/Volumes/Macintosh HD_Data/Project/dys/branches/master/tree` | 6.4 万 / 18.8 万 |
| **参数中心 (`cszx`)** | `jygl_sys_cszx` | `/Volumes/Macintosh HD_Data/Project/jygl/jygl_sys` | 27.6 万 / 98.5 万 |
| **全局风控 (`grc`)** | `Volumes-Macintosh-HD_Data-Project-grc` | `/Volumes/Macintosh HD_Data/Project/grc` | 1.85 万 / 12.4 万 |

> ⚠️ 已知项目名易混点：低延时当前注册名为短名 `dys`（非长路径名）；参数中心为 `jygl_sys_cszx`。新增/重命名仓库后可用 `~/.local/bin/codebase-memory-mcp cli --json list_projects` 核对。

---

## 二、证券 C++ 源码专属避坑与已知盲区

1. **GBK / GB18030 中文编码兜底**：`jzjy`/`jzqs`/`cszx` 大量老 C++ 文件为 GBK 编码，直接用 UTF-8 搜中文注释或报错文案会零命中或读出乱码。查字符串字面量/中文报错时回退到 Python GBK 检索：
   ```bash
   python3 -c '
   import os, sys
   kw = sys.argv[1].encode("gb18030")
   for r, _, fs in os.walk(sys.argv[2]):
       for f in fs:
           if f.endswith((".cpp", ".h", ".c", ".pc", ".sql", ".xml")):
               p = os.path.join(r, f)
               data = open(p, "rb").read()
               if kw in data: print(p)
   ' "客户保证金比例无效" "/Volumes/Macintosh HD_Data/Project/jzjy/spbsrc"
   ```
2. **已知源码覆盖盲区（命中即秒标 🔴，禁止反复空跑）**：
   - **`dys` 仓缺失 `biz_impl/business/rzrq/`**：图谱 coverage 为 0 节点，`MarginAvailableChecker`（`abf::te::rzrq`）仅有调用点、无内部三级优先级实现源码。
   - 任何涉及负向结论（“系统没这个逻辑”）或完整影响面声明前，必须对候选路径调用一次 `check_index_coverage`。

---

## 三、4 套亚秒级 BA 高频查询配方（防 23 秒慢查询）

> **性能红线**（本机 i7-8750H / 16GB / v0.10.0 实测）：
> - **必须走常驻 MCP**（热调用 170~580ms），严禁用 `cli` one-shot 循环（每次冷启动 2.3~10s）；
> - **严禁无起点全边 Cypher**（如 `MATCH (n)-[r:CALLS]->(m) RETURN ... LIMIT 10` 在 1.4M 边上耗时 ~23s），务必先用 `search_graph` / `search_code` 锁定起点。

1. **按功能号查处理入口**（如 `124305` / `144036`）
   - `search_code(project=..., query="124305")` 定位路由/宏定义文件 ➔ `search_graph(project=..., name_pattern=".*Handler.*")` 锁函数 ➔ `trace_path(direction="outbound", depth=2)` 看核心业务动作链。
2. **查库表/参数读写影响面**（如 `creditmargin` / `marginratefund`）
   - `search_code(project=..., query="creditmargin")` 定位读写文件 ➔ 对命中的 DAO/Processor 函数执行 `trace_path(direction="inbound", depth=3)` 追全量上游调用方。
3. **改函数爆炸半径评估**
   - `search_graph` 拿到精确 `qualified_name` ➔ `trace_path(function_name=..., direction="inbound", depth=3)` + `get_code_snippet` 精读关键分支 + `check_index_coverage` 核验盲区。
4. **SVN/Git 更新后增量刷新索引**
   - 调用 `index_repository(repo_path="<源码根目录>")`，完成后调用 `index_status` 核对最新生成代次（generation）。

---

## 四、MCP 工具速查（v0.10.0 共 15 个真实工具名）

- **索引与覆盖**：`index_repository`、`index_status`、`list_projects`、`delete_project`、`check_index_coverage`
- **检索与精读**：`search_graph`（含 `semantic_query` 参数）、`query_graph`（Cypher）、`search_code`、`get_code_snippet`、`get_graph_schema`、`get_architecture`
- **追踪与治理**：`trace_path`、`detect_changes`、`ingest_traces`、`manage_adr`

> ⚠️ 旧文档里的 `search_symbols` / `trace_dependencies` / `analyze_impact` / `find_dead_code` / `cypher_query` 均非真实工具名，调用会报 unknown tool。

---

## 五、亚 10ms 五库快查脚本与新鲜度体检（scripts/）

绕开 `cli` 2~10s 冷启动与 23s 慢 Cypher，直接只读连 SQLite（`?mode=ro`）：

```bash
SKILL=/Users/wujin/.workbuddy/skills/codebase-memory-mcp

# 1. 亚 10ms 五库并行检索符号/文件（支持 all|jzjy|jzqs|dys|cszx|grc）
python3 $SKILL/scripts/fast_graph_query.py search MarginAvailableChecker --repo all
python3 $SKILL/scripts/fast_graph_query.py callers GetMarginRate --repo dys --depth 2
python3 $SKILL/scripts/fast_graph_query.py callees CheckRisk --repo dys --depth 2
python3 $SKILL/scripts/fast_graph_query.py file margin_trading_security_trader --repo dys

# 2. 五库图谱新鲜度与异常大表一键体检（检出 STALE 过期库与 lsp_surface 等异常大表）
python3 $SKILL/scripts/check_freshness.py

# 3. 查看版本 / 3D 视图 / 升级
~/.local/bin/codebase-memory-mcp --version
~/.local/bin/codebase-memory-mcp --ui=true --port=9749
curl -fsSL https://raw.githubusercontent.com/DeusData/codebase-memory-mcp/main/install.sh | bash
```
