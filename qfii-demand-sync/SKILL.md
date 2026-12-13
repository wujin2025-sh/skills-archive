---
name: qfii-demand-sync
description: 将「低延时两融QFII内部需求跟踪」腾讯文档需求跟踪表的 J列(计划排期)、K列(需求状态)、L列(版本排期) 按金融科技平台大宽表最新数据批量同步。当用户要求把大宽表的状态/排期批量更新到该需求跟踪表，或提到「同步 J/K/L 列」「更新版本排期/需求状态/计划排期」「刷新需求跟踪表」时使用。脚本自动 fresh 拉取大宽表、读取 D 列 demandId、匹配低延时主系统、批量写回并回读验证。（user）
agent_created: true
allowed-tools:
- Bash
- Read
- Write
disable: false
---

# QFII 需求跟踪表 J/K/L 列同步

## Overview

把腾讯文档「低延时两融QFII内部需求跟踪」→「需求跟踪」子表中每个需求的 **J 计划排期、K 需求状态、L 版本排期** 三列，按金融科技平台大宽表（交易结算核心系统需求集合）的最新数据批量刷新。一条命令完成：fresh 拉取 → 读 D 列 demandId → 匹配低延时交易系统主记录 → 批量写回 → 回读校验。

## When to Use

- 用户要求「同步 J/K/L 列」「更新版本排期/需求状态/计划排期」「按大宽表刷新需求跟踪表」
- 目标表格：`低延时两融QFII内部需求跟踪`，file_id `KhApNaUjIurl`，子表 `需求跟踪` sheet_id `BB08J2`
- 触发词：低延时两融QFII、需求跟踪表、版本排期同步、大宽表批量更新

## Usage

执行封装脚本（默认已指向上述 file_id / sheet_id，默认自动 fresh 拉取最新数据）：

```bash
/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \
  /Users/wujin/.workbuddy/skills/qfii-demand-sync/scripts/sync_columns.py
```

### 参数

| 参数 | 说明 |
|---|---|
| `--file-id` | 腾讯文档 file_id（默认 `KhApNaUjIurl`） |
| `--sheet-id` | 子表 sheet_id（默认 `BB08J2`） |
| `--no-fresh` | 跳过拉取，直接用 5 分钟内的现有大宽表缓存（快速重跑） |
| `--dry-run` | 只打印写入清单，不实际写回（核对口径用） |

### 典型用法

- 常规全量同步（每次都用最新大宽表）：不带参数直接跑
- 刚跑完要复核：加 `--no-fresh` 省去 45s 拉取
- 写前先看会写什么：加 `--dry-run`

## 三列口径（关键，已与用户确认）

| 列 | 字段 | 取值规则 |
|---|---|---|
| **J 计划排期**（col9） | 大宽表 `planProdLineDate` | 纯 `YYYYMMDD`；**有值覆盖、无值保留原值**（如人工填的「待定」） |
| **K 需求状态**（col10） | 大宽表 `storyStatusName` | 只取「低延时交易系统」主记录 |
| **L 版本排期**（col11） | 大宽表 `storyPlanLineName` | **严格口径**：只取独立版本排期字段，为空则清空；不要用 `planProdLineDate` 回退 |

- 一个需求对应多系统时，**只取「低延时交易系统」那条主记录**（无则退而取名称含「低延时」的记录）
- 从 D 列链接正则提取 demandId：`demandId=([A-Z0-9]+)`
- 写入统一用 STRING 类型（与正常显示单元格一致），清空写 `string_value:""`

## 环境与依赖

两条通路，脚本已内置，通常无需人工干预；异常时见 `references/troubleshooting.md`：

1. **大宽表**（`wide-table-query` skill）：`--fresh` 拉全量约 45s，缓存 `scripts/downloads/.sheet_cache.json`。fintech.gtht.com.cn 走直连。
2. **腾讯文档 MCP**（`tencent-docs` skill）：经 mcporter + 企业代理 `172.16.0.11:3128`，需 `NODE_USE_ENV_PROXY=1`。读用 `sheet.get_cell_data`（`return_csv:false`），写用 `sheet.set_range_value`。

Python 环境：`/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python`。

## 输出

脚本分 5 步打印进度，第 5 步输出逐行对账表（row / demandId / J / K / L / 校验结果），末行给出「全部一致 ✓ / 存在差异 ✗」。差异时退出码为 2。

## 注意事项

- 核对单元格必须用 `return_csv:false` 读 `cells` 的 row/col；`return_csv:true` 会跳过空行导致行号错位（曾因此误判 R2604220010 为空）。
- 表格显示行号 = API row + 1（row0 为表头），定位时勿直接对截图行号用 0-based。
- L 列曾出现「API 有值但前端空白」的渲染问题：根因是单元格残留异常样式/数字格式；脚本统一用 STRING 写入。若个别格仍不显示，用 `sheet.clear_range_style` 清除该格样式后重写。
- 大宽表缓存 5 分钟有效；`--fresh` 每次强制穿透缓存保证最新。
