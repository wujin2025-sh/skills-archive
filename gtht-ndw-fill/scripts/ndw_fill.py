#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ndw_fill.py — 国泰海通科技平台 需求分析非开发工作量 (NDW / 价值量) 登记

核心功能与规则：
  1. 【完全独立】：所有依赖（session / config / API）集中管理在 gtht-ndw-fill skill 目录下，开箱即用；
  2. 【默认已完成】：状态字段默认为「已完成」(status=2)；
  3. 【前置校验】：若需求尚未拆分 Story（Story 数量为 0），强制拦截不予登记，防止交付倒挂；
  4. 【半月周期】(2026-10-14 用户固化：周期=登记日所在月半区的完整区间)：
     - 上半月登记 (1日~15日)：开始=当月首个工作日，结束=当月15日（若为周末取之前最近工作日）；
     - 下半月登记 (16日~月末)：开始=下半月首个工作日，结束=当月末工作日；
  5. 【经办主管】：经办人采用 userNo (050599)，自动通过 /getEvaluatorInfo API 关联获取经办人主管/评估人 (周尤珠 033055 / 106881)；
  6. 【智能归属】：优先取需求所属 Story 的实际系统或 storySystem，确保系统 ID 精准对齐；
  7. 【幂等安全】：严格幂等防重与自动纠偏。

用法:
  python3 ndw_fill.py <req_id> [--value 0.3] [--system "低延时交易系统"] [--status 2] [--force] [--dry-run]
  python3 ndw_fill.py --batch "R2608030112:0.3,R2608040048:0.3"
"""
import sys
import os
import re
import json
import time
import tempfile
import argparse
import calendar
from datetime import datetime, timedelta, date
from pathlib import Path

# 确保优先加载当前技能目录下的 session 与 config，保持独立性
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

import session as SESSION
import config

# 系统与 ID 常见映射表
SYSTEM_ID_MAP = {
    "低延时交易系统": "164325248684900500",
    "低延时交易系统(大集中-信创域)": "164325248684900500",
    "低延时交易系统（创新域）": "158674333006900117",
    "低延时全局风控系统": "173208014357600176",
    "集中交易系统": "142891263425277DZ1",
    "集中清算系统": "1539073197362VTA7L",
    "交易参数管理后台系统": "1585110383611MMQ3P",
    "参数中心后台": "1585110383611MMQ3P",
    "参数管理中心后台": "1585110383611MMQ3P",
    # 2026-12-15 R2612150008 实证：前台系统有独立 systemId（历史 NDW 记录命中），
    # 原先缺映射 → 传 --system 时静默落到默认低延时系统，造成所属系统错登
    "交易参数管理前台系统": "1585096414312NEUXG",
    "参数中心前台": "1585096414312NEUXG",
    "参数管理中心前台": "1585096414312NEUXG",
    "证金监管数据报送子系统": "162398553837200127",
    "三方存管系统": "1539073238612ZNY4D",
}

# 经办人与主管工号体系
DEFAULT_ASSIGN_USER_NO = "050599"    # 吴进 系统内用户编号 (可关联到团队)
DEFAULT_ASSIGN_STAFF_ID = "125360"   # 吴进 员工工号
DEFAULT_STATUS_DONE = 2              # 默认状态：已完成 (2: 已完成, 1: 未完成)


def get_stories(demand_id: str) -> list:
    """查询需求下已有的 Story 列表"""
    try:
        res = SESSION.api_get("/demand-service/demandsub/queryStoryDemand", {
            "demandId": demand_id,
            "current": 1,
            "pageSize": 50
        })
        return (res or {}).get("voList", []) or []
    except Exception as e:
        # 2026-11-04 加固：不静默吞错（曾因代理 ReadTimeout 误判「未拆分 Story」拦截登记）
        print(f"[get_stories] 查询 Story 失败({type(e).__name__}: {e})，按空列表处理", file=sys.stderr, flush=True)
        return []


def _first_workday_from(dt: datetime.date) -> datetime.date:
    """从 dt 起向后找第一个工作日（跳过周六周日）"""
    while dt.weekday() >= 5:  # 5=周六, 6=周日
        dt += timedelta(days=1)
    return dt


def _last_workday_of_month(y: int, m: int) -> datetime.date:
    """当月最后一个工作日"""
    last_day = calendar.monthrange(y, m)[1]
    dt = datetime(y, m, last_day).date()
    while dt.weekday() >= 5:
        dt -= timedelta(days=1)
    return dt


def _parse_date(date_str) -> datetime.date:
    """解析 YYYYMMDD / YYYY-MM-DD / YYYY/MM/DD 为 date"""
    if isinstance(date_str, date):
        return date_str
    return datetime.strptime(str(date_str).replace("-", "").replace("/", ""), "%Y%m%d").date()


def compute_ndw_period(fill_date=None) -> tuple:
    """计算非开发工作量的开始时间与完成时间（默认模式：周期=登记日所在月的半区完整区间）

    规则（2026-10-14 用户固化：周期按登记日落在上半月/下半月取对应半区完整区间）：
      - 上半月登记 (1~15日)：开始时间=当月第一个工作日，结束时间=当月15日（若为周六/周日取之前最近工作日）（如 2026-10-14登记 -> 2026-10-01 ~ 2026-10-15）
      - 下半月登记 (16~月末)：开始时间=下半月第一个工作日 (16日及之后首个工作日)，结束时间=当月末工作日（如 2026-10-16登记 -> 2026-10-16 ~ 2026-10-30）
    """
    if fill_date is None:
        fill_date = datetime.now().date()
    else:
        fill_date = _parse_date(fill_date)

    year, month, day = fill_date.year, fill_date.month, fill_date.day

    if day <= 15:
        start_date = _first_workday_from(datetime(year, month, 1).date())
        end_date = datetime(year, month, 15).date()
        while end_date.weekday() >= 5:
            end_date -= timedelta(days=1)
    else:
        start_date = _first_workday_from(datetime(year, month, 16).date())
        end_date = _last_workday_of_month(year, month)

    return start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d")


def compute_first_half_period(fill_date=None) -> tuple:
    """计算「上半个月」工作量周期（版本排期登记固定模式）
    
    规则：
      - 开始时间 = 当月第一个工作日
      - 结束时间 = 当月 15 日（若为周六/周日，取之前最近的工作日）
    示例：2026-09填写 -> 2026-09-01(周二) ~ 2026-09-15(周二)
    """
    if fill_date is None:
        fill_date = datetime.now().date()
    else:
        fill_date = _parse_date(fill_date)

    year, month = fill_date.year, fill_date.month
    start_date = _first_workday_from(datetime(year, month, 1).date())
    end_date = datetime(year, month, 15).date()
    while end_date.weekday() >= 5:
        end_date -= timedelta(days=1)
    return start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d")


def compute_schedule_period(schedule_date) -> tuple:
    """按「计划生产排期」推算工作量周期（排期工作量登记模式）
    
    规则：
      - 开始时间 = 排期日期所在月的第一个工作日（工作量覆盖当月首工作日 ~ 排期日）
      - 结束时间 = 排期日期（若为周六/周日，取之前最近的工作日）
    示例：20261009 -> 2026-10-09 为周五，周期 = 2026-10-01(周四,首个工作日) ~ 2026-10-09
    """
    sd = _parse_date(schedule_date)
    start_date = _first_workday_from(datetime(sd.year, sd.month, 1).date())
    end_date = sd
    while end_date.weekday() >= 5:
        end_date -= timedelta(days=1)
    return start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d")


# 需求详情中可视为「排期」的候选字段（按优先级取第一个非空）
SCHEDULE_FIELD_CANDIDATES = ("wishDate", "launchTime", "esDuedate")


def auto_schedule_from_demand(info: dict) -> str:
    """从需求详情自动提取排期日期（wishDate 期望上线 > launchTime 上线 > esDuedate 研发交付截止），
    返回 YYYY-MM-DD 字符串；全部为空返回空串。"""
    for f in SCHEDULE_FIELD_CANDIDATES:
        v = (info.get(f) or "").strip()
        if v:
            try:
                return _parse_date(v).strftime("%Y-%m-%d")
            except ValueError:
                continue
    return ""


# ---------------------------------------------------------------------------
# 版本排期工作量登记（项目管理类，taskType=2，无需求关联）
# 输入示例：'20261009版本预排期' → 【版本排期】20261009版本预排期 / 项目管理 / 集中交易系统 / 0.3
#           '20261009版本排期'  → 【版本排期】20261009版本排期  / 项目管理 / 集中交易系统 / 0.2
# 参考历史记录：TR2606090003 / TR2607230027（均为 taskType=2、relateType=2、无 demandId）
# ---------------------------------------------------------------------------
VERSION_SCHEDULE_RE = re.compile(r"(\d{4}[-/]?\d{2}[-/]?\d{2})\s*版本(预排期|排期)")
VERSION_SCHEDULE_DEFAULT_VALUE = {"预排期": 0.3, "排期": 0.2}
VERSION_SCHEDULE_SYSTEM = "集中交易系统"


def parse_version_schedule(text: str):
    """解析版本排期输入文本 → (版本日期YYYYMMDD, 类型[预排期|排期], 默认价值量)
    例：'20261009版本预排期' → ('20261009', '预排期', 0.3)
        '20261009版本排期'  → ('20261009', '排期', 0.2)
    无法解析返回 None。
    """
    m = VERSION_SCHEDULE_RE.search(str(text))
    if not m:
        return None
    ver_date = m.group(1).replace("-", "").replace("/", "")
    kind = m.group(2)
    return ver_date, kind, VERSION_SCHEDULE_DEFAULT_VALUE[kind]


def get_existing_ndw_by_title(task_title: str) -> list:
    """按任务标题精确匹配已登记的非开发工作量（接口标题过滤不可靠时回退全量本地匹配）"""
    try:
        res = SESSION.api_post("/task-service/nonDevTask/getNonDevTaskList", {
            "current": 1, "pageSize": 50, "taskTitle": task_title
        })
        records = (res or {}).get("records", []) or []
        if records:
            return [r for r in records if (r.get("taskTitle") or "").strip() == task_title]
    except Exception:
        pass
    # 回退：全量拉取本地精确匹配
    try:
        all_records = []
        for page in range(1, 51):
            res = SESSION.api_post("/task-service/nonDevTask/getNonDevTaskList", {
                "current": page, "pageSize": 100
            })
            page_records = (res or {}).get("records", []) or []
            all_records.extend(page_records)
            total = (res or {}).get("total") or len(all_records)
            if len(all_records) >= total or not page_records:
                break
        return [r for r in all_records if (r.get("taskTitle") or "").strip() == task_title]
    except Exception:
        return []


def _submit_project_workload(task_title: str, system_id: str, sys_name: str,
                             default_value: float, value: float = None,
                             status: int = DEFAULT_STATUS_DONE,
                             assign_user_no: str = DEFAULT_ASSIGN_USER_NO,
                             evaluator_no: str = None,
                             start_date: str = None, end_date: str = None,
                             schedule_date: str = None,
                             period_mode: str = "auto",
                             force_recreate: bool = False,
                             dry_run: bool = False,
                             yes_mode: bool = False,
                             parsed_extra: dict = None) -> dict:
    """项目管理类工作量（taskType=2，无需求关联）通用登记核心
    任务标题/所属系统/默认价值量由调用方给出；幂等按标题精确匹配。
    供版本排期（fill_version_schedule）与版本发布（fill_version_release）共用。
    period_mode：auto=按填写日半月推断；first_half=固定上半月；schedule=按 --schedule 排期推算。
    """
    actual_value = float(value) if value is not None else default_value

    eval_info = get_evaluator_from_platform(assign_user_no)
    evaluator_no = evaluator_no or eval_info["evaluatorNo"]

    # 周期：显式 --schedule 按排期推算；period_mode=first_half 固定上半月；否则默认半月推断
    if schedule_date:
        calc_start, calc_end = compute_schedule_period(schedule_date)
    elif period_mode == "first_half":
        calc_start, calc_end = compute_first_half_period()
    else:
        calc_start, calc_end = compute_ndw_period()
    start = start_date or calc_start
    end = end_date or calc_end

    # 幂等检查与缺陷纠偏（按标题精确匹配）
    existing = get_existing_ndw_by_title(task_title)
    for r in existing:
        if str(r.get("taskType")) == "2":
            has_eval_name = bool(r.get("evaluatorName"))
            is_correct_eval = str(r.get("evaluatorNo")) in [str(evaluator_no), "033055"]
            is_same_period = (r.get("startTime") == start and r.get("endTime") == end)
            is_same_status = (r.get("status") == status)
            is_same_value = abs(float(r.get("reapplicationTaskValue") or 0) - actual_value) < 1e-9
            if has_eval_name and is_correct_eval and is_same_period and is_same_status and is_same_value and not force_recreate:
                return {
                    "ok": True, "skipped": True, "taskTitle": task_title,
                    "reason": "已存在符合规范（含主管评估人、正确周期/价值量/已完成状态）的登记记录",
                    "record": {
                        "id": r.get("id"),
                        "taskNo": r.get("taskNo"),
                        "taskTitle": r.get("taskTitle"),
                        "value": r.get("reapplicationTaskValue"),
                        "status": r.get("status"),
                        "statusName": "已完成" if r.get("status") == 2 else "未完成",
                        "startTime": r.get("startTime"),
                        "endTime": r.get("endTime"),
                        "evaluator": f"{r.get('evaluatorName')}-{r.get('evaluatorStaffId')}",
                        "assign": f"{r.get('assignUserName')}-{r.get('assignUserStaffId')}",
                        "systemName": r.get("systemName")
                    }
                }
            else:
                # 记录不完整或需更新，自动删除重建（仅真落库时）
                if not dry_run:
                    delete_ndw_record(r.get("id"))

    payload = {
        "taskTitle": task_title,
        "taskType": 2,  # 2: 项目管理（版本排期/版本发布类）
        "systemId": system_id,
        "demandId": "",
        "assignUserNo": assign_user_no,
        "reapplicationTaskValue": float(actual_value),
        "evaluatorNo": evaluator_no,
        "status": status,  # 默认 2: 已完成
        "startTime": start,
        "endTime": end,
        "relateType": 2,
        "relateId": ""
    }

    if dry_run and not yes_mode:
        return {"ok": True, "dry_run": True, "taskTitle": task_title, "payload": payload,
                "evaluatorInfo": eval_info, "parsed": parsed_extra or {}}

    resp = SESSION.api_post("/task-service/nonDevTask/addNonDevTask", payload)

    # 去重 re-query：优先从提交响应取 taskNo，取不到再查一次（兼容后端返回结构）
    rec = {}
    if isinstance(resp, dict):
        cand = resp.get("data") if isinstance(resp.get("data"), dict) else resp
        if cand.get("taskNo"):
            rec = cand
    if not rec.get("taskNo"):
        latest = get_existing_ndw_by_title(task_title)
        rec = latest[0] if latest else {}

    return {
        "ok": True,
        "skipped": False,
        "taskNo": rec.get("taskNo", ""),
        "taskTitle": task_title,
        "value": float(actual_value),
        "status": status,
        "statusName": "已完成" if status == 2 else "未完成",
        "period": f"{start} ~ {end}",
        "assign": f"{rec.get('assignUserName', '吴进')}-{rec.get('assignUserStaffId', DEFAULT_ASSIGN_STAFF_ID)}",
        "evaluator": f"{rec.get('evaluatorName', eval_info['evaluatorName'])}-{rec.get('evaluatorStaffId', eval_info['evaluatorStaffId'])}",
        "systemName": rec.get("systemName") or sys_name,
        "data": resp
    }


def fill_version_schedule(text: str, value: float = None,
                          status: int = DEFAULT_STATUS_DONE,
                          assign_user_no: str = DEFAULT_ASSIGN_USER_NO,
                          evaluator_no: str = None,
                          start_date: str = None, end_date: str = None,
                          schedule_date: str = None,
                          force_recreate: bool = False,
                          dry_run: bool = False,
                          yes_mode: bool = False) -> dict:
    """版本排期工作量登记（项目管理类，taskType=2，无需求关联）

    输入：'20261009版本预排期' / '20261009版本排期'
    登记要素：
      - taskTitle = 【版本排期】{输入文本}
      - taskType  = 2（项目管理）
      - systemId  = 集中交易系统
      - 价值量    = 预排期默认 0.3 / 排期默认 0.2（可 --value 显式覆盖）
      - relateType= 2（版本类，无需求），demandId 为空
      - 周期      = 固定当月上半月（开始=当月首个工作日，结束=当月15日或之前最近工作日）；可 --schedule 按排期日期推算
      - 经办/主管评估/状态 与需求分析登记一致（其他不变）
    """
    parsed = parse_version_schedule(text)
    if not parsed:
        return {
            "ok": False, "skipped": True,
            "reason": f"无法解析版本排期输入：{text!r}（期望格式如 20261009版本预排期 / 20261009版本排期）"
        }
    ver_date, kind, default_value = parsed
    task_title = f"【版本排期】{str(text).strip()}"
    system_id = SYSTEM_ID_MAP.get(VERSION_SCHEDULE_SYSTEM, "142891263425277DZ1")
    return _submit_project_workload(
        task_title, system_id, VERSION_SCHEDULE_SYSTEM, default_value, value,
        status=status, assign_user_no=assign_user_no, evaluator_no=evaluator_no,
        start_date=start_date, end_date=end_date, schedule_date=schedule_date,
        period_mode="first_half",
        force_recreate=force_recreate, dry_run=dry_run, yes_mode=yes_mode,
        parsed_extra={"verDate": ver_date, "kind": kind})


# ---------------------------------------------------------------------------
# 版本发布工作量登记（项目管理类，taskType=2，无需求关联）
# 输入示例：'参数中心20260918版本' → 【版本发布】参数中心20260918版本集成发布 / 项目管理 / 交易参数管理后台系统 / 1.0
#           '集中交易20260918版本' → 【版本发布】集中交易20260918版本集成发布 / 项目管理 / 集中交易系统 / 2.5
# 参考：版本发布类集成发布登记（非研发工时，taskType=2、relateType=2、无 demandId）
# ---------------------------------------------------------------------------
VERSION_RELEASE_RE = re.compile(r"(参数中心|集中交易)\s*(\d{4}[-/]?\d{2}[-/]?\d{2})\s*版本")
VERSION_RELEASE_MAP = {
    "参数中心": {"system_name": "交易参数管理后台系统", "default_value": 1.0},
    "集中交易": {"system_name": "集中交易系统", "default_value": 2.5},
}


def parse_version_release(text: str):
    """解析版本发布输入文本 → (系统键, 版本日期YYYYMMDD)
    例：'参数中心20260918版本' → ('参数中心', '20260918')
        '集中交易20260918版本' → ('集中交易', '20260918')
    无法解析返回 None。
    """
    m = VERSION_RELEASE_RE.search(str(text))
    if not m:
        return None
    sys_key = m.group(1)
    ver_date = m.group(2).replace("-", "").replace("/", "")
    return sys_key, ver_date


def fill_version_release(text: str, value: float = None,
                         status: int = DEFAULT_STATUS_DONE,
                         assign_user_no: str = DEFAULT_ASSIGN_USER_NO,
                         evaluator_no: str = None,
                         start_date: str = None, end_date: str = None,
                         schedule_date: str = None,
                         force_recreate: bool = False,
                         dry_run: bool = False,
                         yes_mode: bool = False) -> dict:
    """版本发布工作量登记（项目管理类，taskType=2，无需求关联）

    输入：'参数中心20260918版本' → 交易参数管理后台系统 / 价值量 1.0
          '集中交易20260918版本' → 集中交易系统 / 价值量 2.5
    登记要素：
      - taskTitle = 【版本发布】{输入文本}集成发布
      - taskType  = 2（项目管理）
      - systemId  = 按系统键映射（参数中心→交易参数管理后台系统，集中交易→集中交易系统）
      - 价值量    = 参数中心默认 1.0 / 集中交易默认 2.5（可 --value 显式覆盖）
      - relateType= 2（版本类，无需求），demandId 为空
      - 周期      = 固定当月上半月（开始=当月首个工作日，结束=当月15日或之前最近工作日）；可 --schedule 按排期日期推算
    """
    parsed = parse_version_release(text)
    if not parsed:
        return {
            "ok": False, "skipped": True,
            "reason": f"无法解析版本发布输入：{text!r}（期望格式如 参数中心20260918版本 / 集中交易20260918版本）"
        }
    sys_key, ver_date = parsed
    cfg = VERSION_RELEASE_MAP[sys_key]
    sys_name = cfg["system_name"]
    default_value = cfg["default_value"]
    system_id = SYSTEM_ID_MAP.get(sys_name, "")
    task_title = f"【版本发布】{str(text).strip()}集成发布"
    return _submit_project_workload(
        task_title, system_id, sys_name, default_value, value,
        status=status, assign_user_no=assign_user_no, evaluator_no=evaluator_no,
        start_date=start_date, end_date=end_date, schedule_date=schedule_date,
        period_mode="first_half",
        force_recreate=force_recreate, dry_run=dry_run, yes_mode=yes_mode,
        parsed_extra={"sysKey": sys_key, "verDate": ver_date})


def get_evaluator_from_platform(assign_user_no: str = DEFAULT_ASSIGN_USER_NO):
    """从平台实时查询经办人的团队主管评估人"""
    try:
        res = SESSION.api_get("/task-service/nonDevTask/getEvaluatorInfo", {"assignUserNo": assign_user_no})
        if isinstance(res, list) and len(res) > 0:
            leader = res[0]
            return {
                "evaluatorNo": leader.get("userNo", "033055"),
                "evaluatorStaffId": leader.get("userStaffId", "106881"),
                "evaluatorName": leader.get("userName", "周尤珠"),
                "teamName": leader.get("teamName", "")
            }
    except Exception:
        pass
    # 兜底默认值
    return {
        "evaluatorNo": "033055",
        "evaluatorStaffId": "106881",
        "evaluatorName": "周尤珠",
        "teamName": "交易结算业务创新组"
    }


def get_demand_detail(demand_id: str) -> dict:
    """获取需求详细要素"""
    res = SESSION.api_post("/demand-service/demandsub/queryDemandsubInfo", {
        "demandId": demand_id,
        "userId": DEFAULT_ASSIGN_USER_NO,
        "userName": "吴进"
    })
    return res or {}


def get_existing_ndw(demand_id: str) -> list:
    """查询该需求下已登记的非开发工作量列表"""
    try:
        res = SESSION.api_post("/task-service/nonDevTask/getNonDevTaskList", {
            "current": 1,
            "pageSize": 50,
            "demandId": demand_id
        })
        return (res or {}).get("records", []) or []
    except Exception:
        return []


def delete_ndw_record(record_id: int):
    """删除非开发工作量记录"""
    try:
        return SESSION.api_post("/task-service/nonDevTask/deleteNonDevTask", {"id": record_id})
    except Exception:
        return None


# ---------------------------------------------------------------------------
# dry-run 计划缓存（两段式落库复用，省去重复 API）
# ---------------------------------------------------------------------------
def _plan_path(demand_id: str) -> Path:
    return Path(tempfile.gettempdir()) / f"ndw_{demand_id}_plan.json"


def _write_plan(demand_id: str, plan: dict):
    try:
        _plan_path(demand_id).write_text(json.dumps(plan, ensure_ascii=False, indent=2))
    except Exception:
        pass


def _read_plan(demand_id: str, max_age_sec: int = 1800) -> dict:
    """读取 dry-run 缓存；过期或缺失返回空（落库前重新查询）。"""
    p = _plan_path(demand_id)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text())
        if time.time() - data.get("cached_at", 0) > max_age_sec:
            return {}
        return data
    except Exception:
        return {}


def determine_system_id(info: dict, stories: list = None, specified_system: str = None) -> tuple:
    """推断所属系统 ID 与系统名称
    
    优先级：
      1. 显式指定的系统名称
      2. 需求下已有 Story 的所属系统 (stories[0].systemId)
      3. 需求要素中的 storySystem
      4. 需求标题中的关键字推断
    """
    if specified_system:
        specified_system = specified_system.strip()
        for k, v in SYSTEM_ID_MAP.items():
            if specified_system in k or k in specified_system:
                return v, k
        # 2026-12-15 R2612150008 加固：显式 --system 未命中映射表时，先用需求已有 Story
        # 的系统名做模糊匹配（平台真实系统清单的权威来源），避免静默落到默认低延时系统
        for s in (stories or []):
            s_name = str(s.get("systemName") or "").strip()
            s_id = str(s.get("systemId") or "").strip()
            if s_name and s_id and (specified_system in s_name or s_name in specified_system):
                print(f"[determine_system_id] ⚠️ 「{specified_system}」不在 SYSTEM_ID_MAP，"
                      f"已按需求 Story 系统名匹配为「{s_name}」({s_id})",
                      file=sys.stderr, flush=True)
                return s_id, s_name
        print(f"[determine_system_id] ⚠️ 「{specified_system}」未命中 SYSTEM_ID_MAP 与需求 Story 系统清单，"
              f"将回落默认系统 164325248684900500（低延时交易系统）——请核对 --system 是否写错，"
              f"或先补充 SYSTEM_ID_MAP 映射", file=sys.stderr, flush=True)
        return SYSTEM_ID_MAP.get(specified_system, "164325248684900500"), specified_system

    # 优先从已有 Story 提取系统
    if stories and len(stories) > 0:
        first_s = stories[0]
        s_sys_id = first_s.get("systemId")
        s_sys_name = first_s.get("systemName")
        if s_sys_id and s_sys_name:
            return str(s_sys_id), str(s_sys_name)

    # 其次从需求元数据的 storySystem 提取
    story_sys = (info.get("storySystem") or "").strip()
    if story_sys:
        for k, v in SYSTEM_ID_MAP.items():
            if story_sys in k or k in story_sys:
                return v, k

    summary = (info.get("summary") or "").strip()
    if "证金" in summary:
        return SYSTEM_ID_MAP["证金监管数据报送子系统"], "证金监管数据报送子系统"
    if "参数" in summary:
        return SYSTEM_ID_MAP["交易参数管理后台系统"], "交易参数管理后台系统"
    if "清算" in summary:
        return SYSTEM_ID_MAP["集中清算系统"], "集中清算系统"
    if "低延时" in summary or "两融" in summary:
        # 低延时系统域归属判定（2026-09-10 新增，对齐 ba-to-dev 规则8 / story-split 规则4）：
        # 涉及「个微」「98/98创新域」「创新域」→ 低延时交易系统（创新域）；其余两融/信用业务默认 95 信创域
        if any(kw in summary for kw in ["个微", "98", "创新域"]):
            return SYSTEM_ID_MAP["低延时交易系统（创新域）"], "低延时交易系统（创新域）"
        return SYSTEM_ID_MAP["低延时交易系统(大集中-信创域)"], "低延时交易系统(大集中-信创域)"
    if "集中交易" in summary:
        return SYSTEM_ID_MAP["集中交易系统"], "集中交易系统"

    return SYSTEM_ID_MAP["低延时交易系统(大集中-信创域)"], "低延时交易系统(大集中-信创域)"


def find_local_demand_md(demand_id: str) -> dict:
    """在本地需求分析目录中检索需求 MD 文档并提取 frontmatter 和改造范围"""
    base_dir = Path("/Volumes/Macintosh HD_Data/obsidian/100_Projects/需求分析")
    if not base_dir.exists():
        return {}

    for p in base_dir.glob("*.md"):
        try:
            with open(p, "r", encoding="utf-8") as f:
                content = f.read(4096)

            if demand_id not in content:
                continue

            res = {"path": str(p), "systems": [], "ndw": None}
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    fm_text = parts[1]
                    for line in fm_text.splitlines():
                        if line.startswith("ndw:"):
                            val_str = line.split(":", 1)[1].strip()
                            try:
                                res["ndw"] = float(val_str)
                            except ValueError:
                                pass
                        elif line.startswith("system:"):
                            sys_part = line.split(":", 1)[1].strip()
                            if sys_part.startswith("[") and sys_part.endswith("]"):
                                sys_items = [x.strip() for x in sys_part[1:-1].split(",") if x.strip()]
                                res["systems"].extend(sys_items)
            return res
        except Exception:
            pass
    return {}


def _is_multi_system_demand(local_info: dict, stories: list, info: dict) -> bool:
    """判定需求是否为多系统改造（单系统=0.3 / 多系统=0.5）。判定优先级按事实来源：
    MD front matter system 列表 > 1 → 线上 Story > 1 条 → Story 涉及 > 1 个不同系统
    → 标题含跨系统关键字。任一命中即为多系统档。
    """
    # 1. 本地 MD front matter `system:` 列表（如 [dys, jzjy]）> 1
    if len(local_info.get("systems", [])) > 1:
        return True
    # 2. 线上 Story 数量 > 1
    if stories and len(stories) > 1:
        return True
    # 2.5 Story 涉及 > 1 个不同系统
    if stories:
        distinct_sys = {s.get("systemName") for s in stories if s.get("systemName")}
        if len(distinct_sys) > 1:
            return True
    # 3. 需求标题与内容关键字
    summary = (info.get("summary") or "")
    if any(kw in summary for kw in ["跨系统", "低延时两融", "集中交易与低延时", "低延时与集中交易", "集中交易与集中清算", "清算与交易"]):
        return True
    return False


def _is_support_test_story(stories) -> bool:
    """任一 Story 为配合测试类（单系统联调验证，受理人创建的配合测试）价值量低（0.2）"""
    if not stories:
        return False
    for s in stories:
        s_title = (s.get("summary") or "") + " " + (s.get("storyTitle") or "")
        if "配合测试" in s_title:
            return True
    return False


def infer_ndw_value(demand_id: str, info: dict, stories: list = None, passed_value: float = None,
                    force_md_value: bool = False) -> float:
    """智能推断价值量（优先级，2026-11-23 用户纠正固化「单系统一律 0.3」）：
    **系统档位判定为第一优先级**，MD 笔记属性 ndw 不再盲目覆盖对抗系统事实：
    - 先按实际改造系统数判定「单系统 / 多系统」（_is_multi_system_demand）：
      * **多系统档**（system 列表>1 / Story>1 / Story 跨系统 / 标题含跨系统关键字）：
        取 显式 --value  >  MD ndw（若 >= 0.4 多系统档合理） >  默认 0.5
      * **单系统档**：一律按 **0.3** —— 即便 MD ndw 误填为 0.5（多系统档），
        只要实际为单系统即按 0.3 计算，不受 MD 覆盖；
        显式 --value 优先（支持小缺陷 0.1~0.2）；单 Story 配合测试类按 0.2。
    根因（2026-11-23 实测 R2611160010）：原「MD ndw 最高优先级」导致单系统需求
    被误填的 ndw:0.5 覆盖成多系统档值；现改为系统事实优先、MD 仅作同档位参考。
    ⚠️  --force-md-value（2026-11-26 用户固化，P2 落地点）：当业务方在需求 MD Front Matter
    显式给出超出档位合理范围的 ndw 值（如监管加急需求 ndw:1.5），且用户明确确认以 MD 值为准时，
    **无条件采用 MD `ndw` 值**，跳过系统档位判定与 MD 同档位合理性（>=0.4）过滤；
    仅当 MD 无 ndw 时才回退常规档位推断。适用场景：监管 P1 加急、业务已核定价值量，
    避免「识别到 MD 高值但被档位拦截 → 依赖人工二次询问确认」的额外一轮往返。
    """
    local_info = find_local_demand_md(demand_id)

    # 配合测试类单系统故事价值量低（0.2），优先于系统档位判定
    if _is_support_test_story(stories) and not _is_multi_system_demand(local_info, stories, info):
        # ⚠️ --force-md-value 同样覆盖配合测试 0.2 默认（用户显式 MD 值优先）
        if force_md_value and local_info.get("ndw") is not None:
            return float(local_info.get("ndw"))
        return 0.2

    # ——--force-md-value 强制采用 MD ndw（最高优先级，2026-11-26 固化）——
    if force_md_value:
        md_ndw = local_info.get("ndw")
        if md_ndw is not None:
            return float(md_ndw)
        # MD 无 ndw 时回退常规档位（不静默吞错）

    # ——系统档位判定（第一优先级）——
    if _is_multi_system_demand(local_info, stories, info):
        # 多系统档：显式 --value > MD ndw（仅取 ≥0.4 的多系统档合理值）> 默认 0.5
        if passed_value is not None:
            return float(passed_value)
        md_ndw = local_info.get("ndw")
        if md_ndw is not None and float(md_ndw) >= 0.4:
            return float(md_ndw)
        return 0.5

    # ——单系统档：一律 0.3（用户 2026-11-23 纠正固化），显式 --value 可覆盖（小缺陷）——
    if passed_value is not None:
        return float(passed_value)
    return 0.3


def fill_ndw(demand_id: str, value: float = None, system_name: str = None,
             status: int = DEFAULT_STATUS_DONE,
             assign_user_no: str = DEFAULT_ASSIGN_USER_NO,
             evaluator_no: str = None,
             start_date: str = None, end_date: str = None,
             schedule_date: str = None, by_schedule: bool = False,
             force_recreate: bool = False,
             ignore_story_check: bool = False,
             dry_run: bool = False,
             yes_mode: bool = False,
             my_story: str = None,
             force_md_value: bool = False) -> dict:
    """登记非开发工作量"""
    # 1. 前置强约束：Story 未拆分则不填写（强制重查，防 Story 被删倒挂）
    stories = get_stories(demand_id)
    if not stories and not ignore_story_check:
        return {
            "ok": False,
            "skipped": True,
            "demandId": demand_id,
            "reason": "【前置拦截】该需求尚未拆分 Story，按规范暂不填写非开发工作量。请先完成 Story 拆分后再登记。"
        }

    # 1.5 幂等快速通道（2026-11-04 性能优化）：重复登记时秒级跳过，
    #    已有符合规范记录（taskType=1 且含评估人 + 正确半月周期 + 同状态）直接返回，
    #    免去 get_evaluator_from_platform / get_demand_detail 2 次 API。
    #    仅默认半月周期场景启用（--schedule/--by-schedule 排期登记走原全流程判断）；
    #    --force 强制重建时跳过本通道（需删旧记录重查）。
    existing = get_existing_ndw(demand_id)
    if not force_recreate and not schedule_date and not by_schedule:
        calc_start_f, calc_end_f = compute_ndw_period()
        fast = next((r for r in existing
                     if r.get("taskType") == 1
                     and r.get("evaluatorName")
                     and r.get("startTime") == (start_date or calc_start_f)
                     and r.get("endTime") == (end_date or calc_end_f)
                     and r.get("status") == status), None)
        if fast:
            return {
                "ok": True,
                "skipped": True,
                "demandId": demand_id,
                "reason": "已存在符合规范（含主管评估人、正确半月周期及已完成状态）的价值量记录",
                "record": {
                    "id": fast.get("id"),
                    "taskNo": fast.get("taskNo"),
                    "taskTitle": fast.get("taskTitle"),
                    "value": fast.get("reapplicationTaskValue"),
                    "status": fast.get("status"),
                    "statusName": "已完成" if fast.get("status") == 2 else "未完成",
                    "startTime": fast.get("startTime"),
                    "endTime": fast.get("endTime"),
                    "evaluator": f"{fast.get('evaluatorName')}-{fast.get('evaluatorStaffId')}",
                    "assign": f"{fast.get('assignUserName')}-{fast.get('assignUserStaffId')}",
                    "systemName": fast.get("systemName")
                }
            }

    # 2. 复用 dry-run 计划缓存（两段式落库时跳过重复 API；--yes 不读缓存，单进程完整查）
    plan = _read_plan(demand_id) if not yes_mode else {}
    reuse = bool(plan) and plan.get("stories_count") == len(stories)

    if reuse:
        eval_info = plan.get("evaluator", {})
        evaluator_no = evaluator_no or eval_info.get("evaluatorNo")
        info = plan.get("demand_info", {})
    else:
        eval_info = get_evaluator_from_platform(assign_user_no)
        evaluator_no = evaluator_no or eval_info["evaluatorNo"]
        info = get_demand_detail(demand_id)

    title = (info.get("summary") or "").strip()
    if not title:
        raise ValueError(f"未找到需求 {demand_id} 的详情信息")

    # 吴进创建的 Story 口径（2026-09-21 新增）：价值量评估与所属系统均按「吴进创建的 Story」统计
    # 通过 --my-story <Story编号> 指定，脚本自动定位该 Story 并以其系统为所属系统；
    # 跨系统需求只统计吴进创建的那条 Story，而非需求下全部 Story（如 R2609110103-2 集中清算系统）
    my_stories = []
    if my_story:
        my_stories = [s for s in stories if s.get("id") == my_story or s.get("storyCode") == my_story]

    # 智能推断价值量（多系统改造默认 0.5，单系统默认 0.3；配合测试单系统默认 0.2）
    # 指定 --my-story 时仅按吴进创建的 Story 评估；否则按需求下全部 Story 评估
    # --force-md-value 时无条件采用 MD Front Matter ndw（监管加急/业务已核定价值量场景）
    actual_value = infer_ndw_value(demand_id, info, my_stories or stories, value, force_md_value=force_md_value)

    # 所属系统优先级：显式 --system > 吴进创建的 Story（--my-story）> 默认推断
    if my_stories and not system_name:
        my_s = my_stories[0]
        system_id = str(my_s.get("systemId"))
        matched_sys_name = str(my_s.get("systemName"))
    else:
        system_id, matched_sys_name = determine_system_id(info, stories, system_name)

    # 跨系统判定（2026-09-16 修复：去掉 actual_value>=0.5 启发式判据，单系统高复杂度需求误判如 R2609160070）
    # 正确判据 = 多 Story / 多不同系统 / 标题显式标注跨系统
    distinct_sys = {s.get("systemName") for s in stories if s.get("systemName")}
    is_cross = len(stories) > 1 or len(distinct_sys) > 1 or "跨系统" in title
    # 单系统需求标题前新增【单系统】；跨系统需求标题前新增【跨系统】；已带前缀则不重复叠加
    if is_cross:
        task_title = f"【跨系统】{title}" if not title.startswith("【跨系统】") else title
    else:
        task_title = f"【单系统】{title}" if not title.startswith("【单系统】") and not title.startswith("【跨系统】") else title


    # 计算周期（优先级：显式 --start/--end > --schedule 排期登记 > --by-schedule 自动读排期 > 默认半月推断）
    if schedule_date:
        calc_start, calc_end = compute_schedule_period(schedule_date)
    elif by_schedule:
        auto_sd = auto_schedule_from_demand(info)
        if auto_sd:
            calc_start, calc_end = compute_schedule_period(auto_sd)
        else:
            calc_start, calc_end = compute_ndw_period()
    else:
        calc_start, calc_end = compute_ndw_period()
    start = start_date or calc_start
    end = end_date or calc_end

    # 幂等检查与缺陷纠偏（复用步骤 1.5 快速通道已读取的 existing，避免二次查询）
    for r in existing:
        if r.get("taskType") == 1:  # 需求分析
            has_eval_name = bool(r.get("evaluatorName"))
            is_correct_eval = str(r.get("evaluatorNo")) in [str(evaluator_no), "033055"]
            is_same_period = (r.get("startTime") == start and r.get("endTime") == end)
            is_same_status = (r.get("status") == status)
            is_same_system = (str(r.get("systemId")) == str(system_id))
            
            if has_eval_name and is_correct_eval and is_same_period and is_same_status and is_same_system and not force_recreate:
                return {
                    "ok": True,
                    "skipped": True,
                    "demandId": demand_id,
                    "reason": "已存在符合规范（含主管评估人、正确半月周期及已完成状态）的价值量记录",
                    "record": {
                        "id": r.get("id"),
                        "taskNo": r.get("taskNo"),
                        "taskTitle": r.get("taskTitle"),
                        "value": r.get("reapplicationTaskValue"),
                        "status": r.get("status"),
                        "statusName": "已完成" if r.get("status") == 2 else "未完成",
                        "startTime": r.get("startTime"),
                        "endTime": r.get("endTime"),
                        "evaluator": f"{r.get('evaluatorName')}-{r.get('evaluatorStaffId')}",
                        "assign": f"{r.get('assignUserName')}-{r.get('assignUserStaffId')}",
                        "systemName": r.get("systemName")
                    }
                }
            else:
                # 记录不完整或需要更新系统/状态/周期，自动删除重建（仅真落库时）
                if not dry_run:
                    delete_ndw_record(r.get("id"))

    payload = {
        "taskTitle": task_title,
        "taskType": 1,  # 1: 需求分析
        "systemId": system_id,
        "demandId": demand_id,
        "assignUserNo": assign_user_no,
        "reapplicationTaskValue": float(actual_value),
        "evaluatorNo": evaluator_no,
        "status": status,  # 默认 2: 已完成
        "startTime": start,
        "endTime": end,
        "relateType": 1,
        "relateId": ""
    }

    # 写计划缓存（两段式落库复用 / --yes 追溯）
    _write_plan(demand_id, {
        "cached_at": int(time.time()),
        "stories_count": len(stories),
        "evaluator": eval_info,
        "demand_info": info,
        "payload": payload,
    })

    if dry_run and not yes_mode:
        return {"ok": True, "dry_run": True, "demandId": demand_id, "payload": payload, "evaluatorInfo": eval_info}

    resp = SESSION.api_post("/task-service/nonDevTask/addNonDevTask", payload)

    # 去重 re-query：优先从提交响应取 taskNo，取不到再查一次（兼容后端返回结构）
    rec = {}
    if isinstance(resp, dict):
        cand = resp.get("data") if isinstance(resp.get("data"), dict) else resp
        if cand.get("taskNo"):
            rec = cand
    if not rec.get("taskNo"):
        latest = get_existing_ndw(demand_id)
        rec = latest[0] if latest else {}

    return {
        "ok": True,
        "skipped": False,
        "demandId": demand_id,
        "taskNo": rec.get("taskNo", ""),
        "taskTitle": task_title,
        "value": float(actual_value),
        "status": status,
        "statusName": "已完成" if status == 2 else "未完成",
        "period": f"{start} ~ {end}",
        "assign": f"{rec.get('assignUserName', '吴进')}-{rec.get('assignUserStaffId', DEFAULT_ASSIGN_STAFF_ID)}",
        "evaluator": f"{rec.get('evaluatorName', eval_info['evaluatorName'])}-{rec.get('evaluatorStaffId', eval_info['evaluatorStaffId'])}",
        "systemName": rec.get("systemName") or matched_sys_name,
        "data": resp
    }


def main():
    parser = argparse.ArgumentParser(description="国泰海通需求分析非开发工作量登记")
    parser.add_argument("demand_id", nargs="?", help="需求编号，如 R2608030112")
    parser.add_argument("--value", "-v", "--ndw", type=float, default=None, help="申请价值量 (人月)；MD 笔记属性已填 ndw 时优先取 MD 值，无需传此参数；MD 未填且未指定时自动智能推断：多系统改造默认 0.5，单系统默认 0.3")
    parser.add_argument("--status", type=int, default=DEFAULT_STATUS_DONE, help="状态 (默认 2:已完成，1:未完成)")
    parser.add_argument("--system", "-s", help="所属系统名称")
    parser.add_argument("--my-story", help="吴进创建的 Story 编号（如 R2609110103-2），价值量评估与所属系统均按该 Story 统计（跨系统需求只统计吴进创建的那条 Story）")
    parser.add_argument("--schedule", help="排期日期 YYYYMMDD（排期工作量登记）：工作量周期=排期所在月首个工作日 ~ 排期日")
    parser.add_argument("--by-schedule", action="store_true",
                        help="自动从需求详情读取排期（wishDate>launchTime>esDuedate）推算工作量周期；读不到回退半月推断")
    parser.add_argument("--batch", "-b", help="批量格式: 'R2608030112:0.3,R2608120012:0.5,R2608110032:0.3'")
    parser.add_argument("--version-schedule", "--vs",
                        help="版本排期工作量登记（项目管理类，无需求）：输入如 '20261009版本预排期'(默认0.3) 或 '20261009版本排期'(默认0.2)，系统=集中交易系统")
    parser.add_argument("--version-release", "--vr",
                        help="版本发布工作量登记（项目管理类，无需求）：输入如 '参数中心20260918版本'(默认价值量1/交易参数管理后台系统) 或 '集中交易20260918版本'(默认价值量2.5/集中交易系统)")
    parser.add_argument("--ignore-story", action="store_true", help="忽略 Story 拆分状态强行登记")
    parser.add_argument("--force-md-value", action="store_true",
                        help="强制采用需求 MD Front Matter 的 ndw 值（如监管加急需求 ndw:1.5 超出档位），无条件跳过系统档位判定与 MD 同档位合理性（>=0.4）过滤；MD 无 ndw 时回退常规档位")
    parser.add_argument("--force", action="store_true", help="强制删除旧记录并重新创建")
    parser.add_argument("--dry-run", action="store_true", help="只预览 payload，不实际提交（默认两段式先 dry-run 展示再确认落库）")
    parser.add_argument("--yes", "-y", "--auto", action="store_true",
                        help="预授权直接落库：单进程完成 查→校验→提交，跳过 dry-run 展示与确认轮（仅命令显式 opt-in 启用）")

    args = parser.parse_args()

    if args.batch:
        items = [x.strip() for x in args.batch.split(",") if x.strip()]
        results = []
        for it in items:
            if ":" in it:
                rid, val = it.split(":", 1)
                val = float(val)
            else:
                rid, val = it, args.value
            res = fill_ndw(rid.strip(), value=val, system_name=args.system,
                           status=args.status,
                           schedule_date=args.schedule, by_schedule=args.by_schedule,
                           force_recreate=args.force,
                           ignore_story_check=args.ignore_story,
                           dry_run=args.dry_run and not args.yes,
                           yes_mode=args.yes,
                           my_story=args.my_story,
                           force_md_value=args.force_md_value)
            results.append(res)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    # 自动识别：位置参数若为版本排期/版本发布文本（非 R 需求编号），自动分流
    auto_text = None
    if not args.version_schedule and not args.version_release and args.demand_id \
            and not str(args.demand_id).strip().upper().startswith("R"):
        if parse_version_release(args.demand_id):
            args.version_release = args.demand_id
        elif parse_version_schedule(args.demand_id):
            args.version_schedule = args.demand_id

    if args.version_schedule:
        res = fill_version_schedule(args.version_schedule, value=args.value, status=args.status,
                                    schedule_date=args.schedule,
                                    force_recreate=args.force,
                                    dry_run=args.dry_run and not args.yes,
                                    yes_mode=args.yes)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.version_release:
        res = fill_version_release(args.version_release, value=args.value, status=args.status,
                                   schedule_date=args.schedule,
                                   force_recreate=args.force,
                                   dry_run=args.dry_run and not args.yes,
                                   yes_mode=args.yes)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if not args.demand_id:
        parser.print_help()
        sys.exit(1)

    res = fill_ndw(args.demand_id, value=args.value, system_name=args.system,
                   status=args.status,
                   schedule_date=args.schedule, by_schedule=args.by_schedule,
                   force_recreate=args.force,
                   ignore_story_check=args.ignore_story,
                   dry_run=args.dry_run and not args.yes,
                   yes_mode=args.yes,
                   my_story=args.my_story,
                   force_md_value=args.force_md_value)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
