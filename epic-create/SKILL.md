---
name: epic-create
description: 根据给定的需求编号或需求 URL，参考 PG202204-0269 等标准史诗，在国泰海通金融科技平台自动创建史诗并绑定需求。史诗名称由需求标题自动精炼，硬上限 10
  个汉字（超长自动压缩不断词）；计划周期默认为当日到 2 个月后，所属工程集、标签与部门自动继承参考史诗。发现高度关联的 2 个及以上需求时应主动提示创建史诗。
disable: false
---


# 史诗自动创建技能 (epic-create)

根据需求编号 (R2604130077) 或需求详情页 URL，自动在国泰海通金融科技平台 (`fintech.gtht.com.cn`) 创建史诗 (Epic)，并自动完成需求关联与属性对齐。

## 功能特性
1. **智能标题精炼**：自动解析需求标题，清除 `【业务需求】`、`【低延时两融】` 等任意 `【…】` 前缀块、`集中营运`、`关于/涉及/针对` 等填充词与 `需求` 后缀，提炼核心史诗名称。
2. **名称长度硬上限 ≤10 汉字**（2026-12-16 用户固化，`MAX_NAME_LEN=10`）：超长时按「剥前缀 → 去冗余修饰词（主动/补充/优化/改造…）→ 域前缀+业务关键词 → 别名域+关键词 → 关键词 → 硬截断」逐级压缩，**禁止出现断词残句**（如「关于低延时两融本笔融」）。`--dry-run` 必须核对名称字数，不满意用 `--name` 覆盖。
3. **要素继承对齐**：参考 `PG202204-0269` 史诗（大新一代需求史诗集合、`CX-两融` 标签、`融资融券部` 等），确保史诗归类规范。
4. **计划周期自动化**：起始时间设为当日 (`YYYY-MM-DD`)，结束时间设为 2 个月后 (`YYYY-MM-DD`)。
5. **全自动关联**：史诗创建成功后，自动调用双层后端接口将需求列表即时绑定至该史诗。
6. **浏览器缓存兼容（2026-12-31）**：`create_epic.py` 在 Playwright 期望的 `chromium_headless_shell` 版本缺失时，自动回退 `~/Library/Caches/ms-playwright/` 下已安装的最新 headless shell（亦可用 `PLAYWRIGHT_CHROMIUM_EXECUTABLE` 指定）。

## ⚡ 主动提示创建史诗（2026-12-16 用户固化，强制行为）

**当在任意工作流中发现「高度关联的 2 个及以上需求」时，必须主动提示用户创建史诗，不得等用户开口。**

判定「高度关联」的任一命中即可：
- **递进关系**：后一需求是前一需求的「补充优化/补充需求/二期/增量」；
- **同业务链路**：同一业务的委托→成交→清算→报送多环节拆分；
- **同主题不同系统**：低延时与集中交易对称改造、多系统同规则对齐；
- **同 Epic 归属**：标题主干高度重合（≥8 字公共子串）或指向同一业务能力。

提示话术（一句话，不啰嗦）：
> 「R2610220133 与 R2610120003 是同一业务链路的递进需求，要一起创建史诗归档吗？」

- **决策权在用户**：只提议、不擅自创建；用户未回应则打住，不反复追问。
- 用户点头后再走本技能创建流程。

> 典型实例：2026-12-16 R2610220133（补充优化）+ R2610120003（前序优化） → 史诗 `PG202204-0331`。


## 使用方法

### 命令行调用
```bash
python3 /Users/wujin/.workbuddy/skills/epic-create/scripts/create_epic.py <需求编号/URL1> <需求编号/URL2> [options]
```

### 参数说明
- `demands`: 1 个或多个需求编号 (如 `R2604130077`) 或需求 URL 链接 (如 `https://fintech.gtht.com.cn/kjpt/DemandManage/details?demandId=R2604130077&flag=1`)
- `--reference`: 参考史诗编号 (默认: `PG202204-0269`)
- `--name`: 自定义史诗名称（如不提供则自动根据需求标题精炼）
- `--dry-run`: 试运行模式，仅进行参数解析与创建预览，不进行实际 API 提交

### 示例
```bash
# 单需求或多需求创建史诗
python3 /Users/wujin/.workbuddy/skills/epic-create/scripts/create_epic.py R2604130077 R2604090030

# 传入需求 URL
python3 /Users/wujin/.workbuddy/skills/epic-create/scripts/create_epic.py "https://fintech.gtht.com.cn/kjpt/DemandManage/details?demandId=R2604130077&flag=1" "https://fintech.gtht.com.cn/kjpt/DemandManage/details?demandId=R2604090030&flag=2"
```
