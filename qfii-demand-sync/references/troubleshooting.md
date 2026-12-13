# 排错参考

## 1. 腾讯文档 MCP 工具未注册 / 网络超时

**现象**：deferred tool index 里查不到 `mcp__tencent-docs__*`；curl docs.qq.com 超时；mcporter 无响应。

**根因**：sandbox 代理 `127.0.0.1:60017` 可能整体 502；Node fetch 默认不读代理环境变量。

**解决**：走系统企业代理（aTrust，`scutil --proxy` 可查），并启用 Node 环境代理：

```bash
cd /Users/wujin/.workbuddy/skills/tencent-docs && \
NODE_USE_ENV_PROXY=1 HTTP_PROXY=http://172.16.0.11:3128 HTTPS_PROXY=http://172.16.0.11:3128 \
http_proxy=http://172.16.0.11:3128 https_proxy=http://172.16.0.11:3128 \
mcporter call tencent-docs <工具名> --args '<JSON>'
```

- 验证代理生效：`mcporter list tencent-docs` 能列出全部工具
- docs.qq.com 经代理返回 401 = 连通（只差鉴权），token 在 `~/.mcporter/mcporter.json` 的 Authorization 字段
- 若连接器上游失效，可先 `reconnect_plugin` 重连 `tencent-docs@workbuddy-connector-plugins-official`

## 2. CSV 读取导致行号错位（重要）

**现象**：用 `return_csv:true` 读取，回读校验时对不上，误判某需求单元格为空（曾误判 R2604220010）。

**根因**：CSV 模式会跳过空行，导致 CSV 行号与表格真实 row 不一致。

**解决**：核对具体单元格必须用 `return_csv:false`，从返回的 `cells` 数组里取每个 cell 的 `row`/`col` 精确对齐。脚本 `read_cells()` 已采用此方式。

## 3. L 列「API 有值但前端显示空白」

**现象**：`get_cell_data` 读到 L 列有值（如 `20261120`），但用户在腾讯文档前端看到该格空白，刷新无效。

**排查结论**：
- 非合并单元格（`get_merged_cells` 无结果）
- 数据在 API 与 JS 引擎（`operation_sheet`）中都正确
- 根因是**单元格残留异常样式/数字格式遮挡渲染**（如字体色、自定义数字格式 `;;;`）

**解决**：
1. 用 `sheet.clear_range_style` 清除该格样式
2. 用 STRING 类型重写 `20261120`
3. 脚本统一用 STRING 写入，避免 NUMBER 类型被写成科学计数法

**补充**：截图里表格显示行号 = API row + 1（row0 是表头）。定位单元格时不要把截图行号当 0-based 直接用。

## 4. 大宽表字段映射速查

大宽表缓存 `wide-table-query/scripts/downloads/.sheet_cache.json` 结构：`data.data` 为行数组。关键字段：

| 含义 | 字段 |
|---|---|
| 需求编号 | `demandId` |
| 需求名称 | `demandName` |
| 系统名 | `storySystemName` |
| Story状态 | `storyStatusName` |
| 验收结果 | `storyBusName` |
| 计划生产排期 | `planProdLineDate` |
| **版本排期（独立字段）** | `storyPlanLineName` |
| 版本排期日期 | `storyPlanLineDate` |

多系统需求按 `storySystemName` 含「低延时交易系统」优先取主记录。

## 5. 缓存时效

大宽表缓存 5 分钟有效。脚本默认 `--fresh` 强制拉取（约 45s）保证最新；快速复核用 `--no-fresh`。

## 6. 单元格 value_type 取值陷阱（重要）

`get_cell_data`（`return_csv:false`）返回的每个 cell 有 `value_type`。读取值必须按 value_type 判定，**不能简单用 string_value 为空就回退 number_value**：

| value_type | 取值字段 | 说明 |
|---|---|---|
| `STRING` | `string_value` | 普通文本 |
| `RICH_STRING` | `string_value` | **D 列需求链接是此类型**，URL 在 string_value（也在 rich_string[].link_url） |
| `NUMBER` | `number_value` | 数字 |
| `""`（空） | 无 | **空单元格**：string_value=""、number_value=0、value_type=""；必须视为空，不要回退取 number_value=0 |

曾两次踩坑：① 未处理 RICH_STRING 导致 D 列 demandId 提取不到；② 空单元格回退取 number_value=0 导致回读把空值读成 "0" 误报差异。脚本 `cell_value()` 已按上表处理。

## 7. set_range_value 参数格式

`values` 为对象数组，每项结构：

```json
{"row": 11, "col": 11, "value_type": "STRING", "string_value": "20261120"}
```

- 清空单元格：写 `string_value:""`（value_type 保持 STRING）
- 数字型排期值一律用 STRING 写入（与正常单元格一致，避免科学计数/渲染异常）
