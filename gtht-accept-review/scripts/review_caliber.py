#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""review_caliber.py —— 评审交付时间口径解析（纪要口径 / 平台口径，2026-12-15 P1）

背景（R2612150052 实测驱动）：
  同一需求常出现「平台 期望上线 wishDate」与「本地纪要 预计上线日期」相差 1 个月
  （该单：平台 2027-02-28 / 纪要 2027年03月）。原检4 只报不一致、不给处置动作，
  每轮评审都要人工追问一次口径，且追问结论无法留痕（下一轮再问一遍）。

本模块把口径计算抽成单一权威实现，供 md_preflight / kjptai_prepare / query_flow 三处共用：

  - 纪要口径（md）      ：纪要末行「预计上线日期：YYYY年MM月上线」→ 该月月末 − 14 天
  - 平台口径（platform）：平台 wishDate（YYYY-MM-DD）→ 直接 − 14 天

口径留痕（防重复追问）：
  落库后由 kjptai_prepare.py --sync-md 把采用的口径写回 MD front matter
  （`plan_month: YYYY-MM` + `review_delivery_time: YYYY-MM-DD`）。下次检4 读到
  `plan_month` 与纪要一致时，视为「口径已确认」，只做 ℹ️ 提示、不再计入告警。
"""
import calendar
import re
from datetime import date, timedelta

# 纪要末行「预计上线日期：YYYY年MM月上线」/「预计上线日期：YYYY-MM-DD」
RE_PLAN_CN = re.compile(r"预计上线日期[：:]\s*(\d{4})\s*年\s*(\d{1,2})\s*月"
                        r"(?:\s*(\d{1,2})\s*[日号])?")
RE_PLAN_ISO = re.compile(r"预计上线日期[：:]\s*(\d{4})-(\d{2})-(\d{2})")

# front matter 里留痕的口径字段
RE_FM_PLAN_MONTH = re.compile(r"^plan_month:\s*(\d{4}-\d{2})\s*$", re.M)
RE_FM_RDT = re.compile(r"^review_delivery_time:\s*(\d{4}-\d{2}-\d{2})\s*$", re.M)

DEFAULT_DAYS = 14   # 评审预计交付时间 = 上线档期 − 14 天


def month_end(year, month):
    """该月月末日期"""
    return date(int(year), int(month), calendar.monthrange(int(year), int(month))[1])


def extract_plan(md_text):
    """从 MD 提取纪要预计上线档期。

    返回 dict：{"month": "YYYY-MM", "date": date|None, "day_explicit": bool}
    优先级：中文「YYYY年MM月[DD日]」→ ISO「YYYY-MM-DD」；都无则返回 None。
    """
    m = RE_PLAN_CN.search(md_text or "")
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if not (1 <= mo <= 12):
            return None
        if m.group(3):
            try:
                return {"month": "%04d-%02d" % (y, mo),
                        "date": date(y, mo, int(m.group(3))),
                        "day_explicit": True}
            except ValueError:
                pass
        return {"month": "%04d-%02d" % (y, mo), "date": None, "day_explicit": False}
    m = RE_PLAN_ISO.search(md_text or "")
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return {"month": "%04d-%02d" % (y, mo), "date": date(y, mo, d),
                    "day_explicit": True}
        except ValueError:
            return None
    return None


def from_md(md_text, days=DEFAULT_DAYS):
    """纪要口径 reviewDeliveryTime：月份按月末日处理再 − days；已写具体日则直接 − days"""
    plan = extract_plan(md_text)
    if not plan:
        return None
    base = plan["date"] or month_end(int(plan["month"][:4]), int(plan["month"][5:7]))
    return (base - timedelta(days=days)).isoformat()


def from_wish(wish, days=DEFAULT_DAYS):
    """平台口径 reviewDeliveryTime：wishDate（YYYY-MM-DD[ hh:mm:ss]）直接 − days"""
    if not isinstance(wish, str):
        return None
    m = re.match(r"^\s*(\d{4})-(\d{2})-(\d{2})", wish)
    if not m:
        return None
    try:
        return (date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                - timedelta(days=days)).isoformat()
    except ValueError:
        return None


def wish_month(wish):
    """平台 wishDate 的上线月份 YYYY-MM（--wishdate platform 时 plan_month 留痕用）"""
    if not isinstance(wish, str):
        return None
    m = re.match(r"^\s*(\d{4})-(\d{2})", wish)
    return "%s-%s" % (m.group(1), m.group(2)) if m else None


def read_ack(md_text):
    """读取 front matter 里已留痕的口径（plan_month / review_delivery_time）"""
    out = {}
    m = RE_FM_PLAN_MONTH.search(md_text or "")
    if m:
        out["plan_month"] = m.group(1)
    m = RE_FM_RDT.search(md_text or "")
    if m:
        out["review_delivery_time"] = m.group(1)
    return out


def resolve(md_text, wish=None, pref="md", days=DEFAULT_DAYS):
    """口径裁决：返回 dict（供检4 打印 / kjptai_prepare --md 组参 共用）。

    字段：
      pref / days        本次采用的偏好与前置天数
      md / platform      两个口径各自算出的 reviewDeliveryTime（可能为 None）
      chosen             最终采用值：pref 对应口径可用则用它，缺失自动回退另一侧
      caliber            实际生效口径（md|platform|None）
      month              纪要口径月份 YYYY-MM（对比用）
      chosen_month       实际采用口径对应的上线月份 YYYY-MM（--sync-md 留痕用，
                         2026-12-24 修正：platform 口径取平台 wishDate 月份，
                         不再恒取纪要月份，避免与 review_delivery_time 口径分裂）
      conflict           两侧都有值且不相等
      acknowledged       front matter 已留痕任一合法口径（用户已确认，不再追问）
      warn               是否应计入告警（conflict 且未 acknowledged）
    """
    plan = extract_plan(md_text)
    md_rdt = from_md(md_text, days)
    plat_rdt = from_wish(wish, days)
    conflict = bool(md_rdt and plat_rdt and md_rdt != plat_rdt)

    ack = read_ack(md_text)
    month = plan["month"] if plan else None
    ack_rdt = ack.get("review_delivery_time")
    ack_month = ack.get("plan_month")
    recognized_rdt = {x for x in (md_rdt, plat_rdt) if x}
    # 留痕校验：review_delivery_time 与任一合法口径一致即视为已定案
    # （兼容 platform 口径下 plan_month 写平台月份、与纪要月份不同的情形）
    acknowledged = bool(ack_rdt and ack_month
                        and (not recognized_rdt or ack_rdt in recognized_rdt))

    if acknowledged:
        # 口径已定案留痕：以留痕值为权威（--wishdate 不再覆盖，避免两处结论打架）
        chosen = ack_rdt
        if chosen == md_rdt:
            caliber = "md"
        elif chosen == plat_rdt:
            caliber = "platform"
        else:
            caliber = "recorded"
        chosen_month = ack_month
    elif pref == "platform":
        chosen, caliber = (plat_rdt, "platform") if plat_rdt else (md_rdt, "md")
        chosen_month = (wish_month(wish) if caliber == "platform" else month) or month
    else:
        chosen, caliber = (md_rdt, "md") if md_rdt else (plat_rdt, "platform")
        chosen_month = (wish_month(wish) if caliber == "platform" else month) or month
    if chosen is None:
        caliber, chosen_month = None, None

    return {
        "pref": pref,
        "days": days,
        "md": md_rdt,
        "platform": plat_rdt,
        "chosen": chosen,
        "caliber": caliber,
        "month": month,
        "chosen_month": chosen_month,
        "conflict": conflict,
        "acknowledged": acknowledged,
        "warn": bool(conflict and not acknowledged),
    }


# ---------------------------------------------------------------- front matter 回写
# 2026-12-15 P2（优化点 4）：落库成功后把「平台状态 + 采用口径」一次性写回 MD front matter，
# 让下一轮检4 直接转 acknowledged，并把 status 与平台对齐（原流程靠人工 Edit，易漏/易多改）。

FM_FIELD_ORDER = ("status", "review_delivery_time", "plan_month")


def _split_fm(text):
    """拆出 front matter 块：返回 (fm_text|None, body)。无 front matter 返回 (None, text)"""
    m = re.match(r"^---[ \t]*\r?\n", text or "")
    if not m:
        return None, text
    start = m.end()
    m2 = re.search(r"^---[ \t]*\r?\n?", text[start:], re.M)
    if not m2:
        return None, text
    return text[start:start + m2.start()], text[start + m2.start():]


def _set_field(fm, key, value):
    """在 front matter 文本内设置 `key: value`（存在则原地替换，不存在则追加）"""
    pat = re.compile(r"^%s:.*$" % re.escape(key), re.M)
    line = "%s: %s" % (key, value)
    if pat.search(fm):
        return pat.sub(lambda _m: line, fm, count=1)
    if fm and not fm.endswith("\n"):
        fm += "\n"
    return fm + line + "\n"


def sync_front_matter(md_path, status=None, review_delivery_time=None,
                      plan_month=None, touch_updated=True, dry_run=False):
    """把落库结果写回 MD front matter（幂等：值未变化时不写盘）。

    参数任一为 None 表示不动该字段。返回 (changed: bool, details: dict)。
    details 形如 {"status": {"old": ..., "new": ...}, ...}，仅含实际发生变化的字段。
    """
    from datetime import date as _date

    path = str(md_path)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    fm, body = _split_fm(text)
    if fm is None:
        return False, {}

    want = {}
    if status:
        want["status"] = status
    if review_delivery_time:
        want["review_delivery_time"] = review_delivery_time
    if plan_month:
        want["plan_month"] = plan_month
    if touch_updated:
        want["updated"] = _date.today().isoformat()

    details, new_fm = {}, fm
    for key, val in want.items():
        m = re.search(r"^%s:\s*(.*?)\s*$" % re.escape(key), new_fm, re.M)
        old = m.group(1).strip().strip("'\"") if m else None
        if old == str(val):
            continue
        new_fm = _set_field(new_fm, key, val)
        details[key] = {"old": old, "new": str(val)}

    if not details:
        return False, {}
    if dry_run:
        return True, details
    if not new_fm.endswith("\n"):
        new_fm += "\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write("---\n" + new_fm + body)
    return True, details

