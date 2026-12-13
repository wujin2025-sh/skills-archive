#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
md_preflight.py —— 评审前四检（gtht-accept-review Step 3.5 自动化增强）

背景（2026-12-08 R2612080034 实测驱动）：
  该单评审前 query_flow.py --check-md 只比「平台 updateTime vs MD updated」，而 updated 只有
  日期粒度（2026-12-08），平台同日 15:49 由提交人改稿新增了一行原文「涉及交易系统：低延时、
  集中交易、顶点、华锐」，靠日期比对无法判定「本地是否已含该行」，最终是人工调 query_requirement
  拉 descriptionVersions 后肉眼比对才发现。同时人工还发现共同受理人 coReceiver 未同步进本地
  front matter、平台 wishDate 与纪要「预计上线日期」差一个月。

本模块把上述四类检查一次跑完，落地四项优化：
  检1（权威）内容漂移：拉平台 description 与本地 MD 一、二章归一化后逐行比对，
                       精确指出「平台有/本地无」「本地多出」，彻底替代肉眼比对。
  检2（参考）时间漂移：平台 updateTime vs MD front matter updated（支持带时分秒）。
  检3       共同受理人：flow demand.commonReceiver vs front matter co_receiver。
  检4       上线日期冲突：flow demand.wishDate vs MD 纪要「预计上线日期：YYYY年MM月上线」。

用法：
  # 独立运行（自查单份文档）
  python md_preflight.py --md <MD_PATH> --demandId R26xxxxxxx
  python md_preflight.py --md <MD_PATH> --demandId R26xxxxxxx --skip-diff   # 跳过检1（省 1 次 API）

  # 由 query_flow.py --check-md 自动调用（复用同一 url/headers，不重复鉴权）
  query_flow.py --demandId R26xxxxxxx --parse --check-md <MD_PATH>

退出码：0=四检执行完成（无论有无告警）；1=鉴权/网络/响应解析异常
"""
import argparse
import difflib
import json
import os
import re
import sys
from html import unescape
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kjptai_prepare import (load_server, post, parse_sse,  # noqa: E402
                            initialize_session, _is_session_error)

TOOL_REQ = "query_requirement"

# ---------------------------------------------------------------- 常量与正则

# front matter 的 updated（兼容 `updated: 2026-12-08` 与 `updated: 2026-12-08 17:30[:00]`）
RE_FM_UPDATED = re.compile(
    r"^updated:\s*(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?)", re.M)
RE_FM_CO_RECEIVER = re.compile(r"^co_receiver:\s*(.+?)\s*$", re.M)

# 纪要末行「预计上线日期：YYYY年MM月上线」/「预计上线日期：YYYY-MM-DD」
RE_PLAN_DATE_CN = re.compile(r"预计上线日期[：:]\s*(\d{4})\s*年\s*(\d{1,2})\s*月")
RE_PLAN_DATE_ISO = re.compile(r"预计上线日期[：:]\s*(\d{4})-(\d{2})-(\d{2})")

# 平台原文里的填写占位符（ba-to-dev 生成时会被滤除，比对时两侧都丢弃）
RE_PLACEHOLDER = re.compile(r"^[【\[]\s*填写[^】\]]*[】\]]$")

# 章节标题行（平台 h4 标签与本地 MD 的 #### 标题都会产出这类行，两侧一律丢弃避免误报）
RE_SECTION_TITLE = re.compile(
    r"^[一二三四五六七八九十]+[、.．]\s*(需求背景|需求内容|技术实现|评审纪要)$")

# 章节边界
SEC_START_KEYS = ("一、需求背景", "一.需求背景")
SEC_END_KEYS = ("三、技术实现", "三.技术实现")

# 视为「无」的 front matter 占位写法
NONE_MARKS = {"", "-", "—", "无", "none", "null", "[]"}


# ---------------------------------------------------------------- MCP 调用

def call_tool(url, headers, tool, arguments):
    """无状态直连 tools/call；session 报错才 initialize 兜底（与 query_flow.py 同源策略）"""
    call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments}}
    _sid, raw = post(url, headers, call, None)
    resp = parse_sse(raw)
    if _is_session_error(resp):
        sid = initialize_session(url, headers)
        _sid, raw = post(url, headers, call, sid)
        resp = parse_sse(raw)
    return resp


def _find_key(obj, key, depth=0):
    """深度优先找第一个非空 key 值（兼容 result.content[0].text 与 structuredContent 两种形态）"""
    if depth > 8:
        return None
    if isinstance(obj, dict):
        if key in obj and obj[key] not in (None, "", [], {}):
            return obj[key]
        for v in obj.values():
            r = _find_key(v, key, depth + 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for it in obj:
            r = _find_key(it, key, depth + 1)
            if r is not None:
                return r
    return None


def fetch_platform_description(demand_id, url, headers):
    """拉需求最新 description（HTML 原文）"""
    resp = call_tool(url, headers, TOOL_REQ, {"demandId": demand_id})
    if isinstance(resp, dict) and resp.get("error"):
        raise RuntimeError("query_requirement 调用失败: "
                           + json.dumps(resp["error"], ensure_ascii=False)[:500])
    # 文本形态：content[0].text 里通常嵌 ```json``` 代码块，先尝试取结构化，再回退解析文本
    desc = _find_key(resp, "description")
    if isinstance(desc, str) and desc.strip():
        return desc
    # 结构化取不到时把 text 内容当 JSON 再找一次
    text = _find_key(resp, "text")
    if isinstance(text, str):
        m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S)
        blob = m.group(1) if m else None
        if blob:
            try:
                return _find_key(json.loads(blob), "description") or ""
            except Exception:
                pass
    return ""


# ---------------------------------------------------------------- 文本归一化

def html_to_lines(html):
    """HTML 原文 → 归一化行列表（供与本地 MD 逐行比对）

    归一规则（两侧同源，避免格式噪音误报）：
      - 删除线 <strike>/<del>/<s> 统一为 ~~text~~（保留「已划除」语义，两侧同标记）
      - <br> 与块级标签 → 换行
      - 剥离其余标签、解 HTML 实体、&nbsp; → 空格
      - 逐行 strip、丢空行、丢「【填写...】」占位符、全角空格归一为半角
    """
    s = html or ""
    for tag in ("strike", "del", "s"):
        s = re.sub(r"</?%s\b[^>]*>" % tag, "~~", s, flags=re.I)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</?(?:p|div|h[1-6]|li|ul|ol|tr|td|th|table)\b[^>]*>", "\n", s)
    s = re.sub(r"(?i)<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ")
    s = unescape(s)
    return _normalize_lines(s.splitlines())


def _normalize_lines(lines):
    """行列表归一化：strip / 去空行 / 去占位符 / 去章节标题行 / 全角空格→空格 / 折叠连续空格"""
    out = []
    for ln in lines:
        t = (ln or "").replace("\u3000", " ").replace("\xa0", " ")
        t = re.sub(r"[ \t]+", " ", t).strip()
        if not t:
            continue
        if RE_PLACEHOLDER.match(t):
            continue
        if RE_SECTION_TITLE.match(t):
            continue
        out.append(t)
    return out


def _strip_md_marks(line):
    """剥掉 MD 行内标记（加粗/斜体/行内代码），使与平台纯文本可比"""
    t = line
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"__(.+?)__", r"\1", t)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\1", t)
    return t


def extract_md_sections(md_text):
    """提取本地 MD 的「一、需求背景」+「二、需求内容」并归一化为行列表"""
    lines = md_text.splitlines()
    start = end = None
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s.startswith("#"):
            continue
        body = _strip_md_marks(s.lstrip("#").strip())
        if start is None and any(k in body for k in SEC_START_KEYS):
            start = i + 1
            continue
        if start is not None and any(k in body for k in SEC_END_KEYS):
            end = i
            break
    if start is None:
        return None
    chunk = lines[start:end if end is not None else len(lines)]
    kept = []
    for ln in chunk:
        s = ln.strip()
        if s.startswith("#"):        # 丢掉「二、需求内容」这类小标题行
            continue
        if s.startswith("|") or s.startswith(">"):   # 表格/引用不属于一、二章原文
            continue
        kept.append(_strip_md_marks(s))
    return _normalize_lines(kept)


def read_front_matter(md_text):
    """读取需要的 front matter 字段"""
    fm = {}
    m = RE_FM_UPDATED.search(md_text)
    if m:
        fm["updated"] = m.group(1).replace("T", " ")
    m = RE_FM_CO_RECEIVER.search(md_text)
    if m:
        fm["co_receiver"] = m.group(1).strip().strip("'\"")
    return fm


# ---------------------------------------------------------------- 四检实现

def _diff_lines(platform_lines, local_lines):
    """返回 (仅平台有, 仅本地有, 是否一致)"""
    if platform_lines == local_lines:
        return [], [], True
    only_platform, only_local = [], []
    sm = difflib.SequenceMatcher(None, platform_lines, local_lines)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("delete", "replace"):
            only_platform.extend(platform_lines[i1:i2])
        if tag in ("insert", "replace"):
            only_local.extend(local_lines[j1:j2])
    return only_platform, only_local, False


def _fmt_person(v):
    """共同受理人归一：兼容 '盛浅雨-029709' / {'name':..,'staffId':..} / None"""
    if not v:
        return None
    if isinstance(v, str):
        t = v.strip()
        return None if t.lower() in NONE_MARKS else t
    if isinstance(v, dict):
        name = v.get("userName") or v.get("name") or v.get("receiverName") or ""
        no = (v.get("staffId") or v.get("userNo") or v.get("receiverNo")
              or v.get("userIdNew") or "")
        name, no = str(name).strip(), str(no).strip()
        if name and no:
            return "%s-%s" % (name, no)
        return name or no or None
    if isinstance(v, list):
        parts = [p for p in (_fmt_person(i) for i in v) if p]
        return "，".join(parts) if parts else None
    return str(v)


def _same_person(a, b):
    """姓名+工号任一命中即视为同一人（容忍有无工号/全半角差异）"""
    if not a or not b:
        return False
    na = re.split(r"[-－\s]", a)[0].strip()
    nb = re.split(r"[-－\s]", b)[0].strip()
    if na and na == nb:
        return True
    return a.replace(" ", "") == b.replace(" ", "")


def run_checks(md_path, demand_id, url=None, headers=None, skip_diff=False,
               flow_data=None, quiet=False):
    """执行四检并打印报告。返回结果字典（供上层判断/测试）。

    flow_data：可直接传入已解析的 flow 数据（query_flow.py 已查过，避免重复请求）
    """
    md_path = str(md_path)
    md_text = Path(md_path).read_text(encoding="utf-8")
    fm = read_front_matter(md_text)
    result = {"md": md_path, "demandId": demand_id, "checks": {}, "warnings": []}

    def say(*a):
        if not quiet:
            print(*a, file=sys.stderr)

    say("== Step 3.5 评审前四检（md_preflight）==")

    # ---------- 检 1：内容漂移（权威） ----------
    platform_lines = None
    local_lines = extract_md_sections(md_text)
    if local_lines is None:
        result["checks"]["content"] = {"status": "skip", "reason": "本地 MD 未找到「一、需求背景」章节"}
        say("  检1 内容漂移 : ⚪ 跳过（本地 MD 未找到「一、需求背景」章节）")
    elif skip_diff:
        result["checks"]["content"] = {"status": "skip", "reason": "--skip-diff"}
        say("  检1 内容漂移 : ⚪ 跳过（--skip-diff）")
    else:
        try:
            if url is None or headers is None:
                url, headers = load_server()
            html = fetch_platform_description(demand_id, url, headers)
            if not html:
                result["checks"]["content"] = {"status": "error", "reason": "平台未返回 description"}
                say("  检1 内容漂移 : ⚠️ 无法获取平台 description，未做内容比对")
            else:
                platform_lines = html_to_lines(html)
                only_p, only_l, same = _diff_lines(platform_lines, local_lines)
                if same:
                    result["checks"]["content"] = {
                        "status": "ok", "platformLines": len(platform_lines)}
                    say("  检1 内容漂移 : ✅ 一、二章与平台原文逐行一致（%d 行）"
                        % len(platform_lines))
                else:
                    result["checks"]["content"] = {
                        "status": "drift",
                        "platformLines": len(platform_lines),
                        "localLines": len(local_lines),
                        "onlyPlatform": only_p,
                        "onlyLocal": only_l,
                    }
                    result["warnings"].append("内容漂移")
                    say("  检1 内容漂移 : ⚠️ 一、二章与平台原文不一致（平台 %d 行 / 本地 %d 行）"
                        % (len(platform_lines), len(local_lines)))
                    if only_p:
                        say("      ↓ 平台有、本地无（%d 行，必须补进本地一/二章）:" % len(only_p))
                        for t in only_p[:20]:
                            say("        + %s" % t)
                        if len(only_p) > 20:
                            say("        ... 另有 %d 行" % (len(only_p) - 20))
                    if only_l:
                        say("      ↑ 本地多出、平台无（%d 行，确认是否本地臆造/平台已删）:" % len(only_l))
                        for t in only_l[:20]:
                            say("        - %s" % t)
                        if len(only_l) > 20:
                            say("        ... 另有 %d 行" % (len(only_l) - 20))
        except Exception as e:      # 网络/解析异常不阻塞评审，但明确告警
            result["checks"]["content"] = {"status": "error", "reason": str(e)[:300]}
            say("  检1 内容漂移 : ⚠️ 比对异常（%s），请人工核对" % str(e)[:160])

    # ---------- 公共：flow 侧字段（updateTime / wishDate / commonReceiver） ----------
    fd = None
    if isinstance(flow_data, dict):
        fd = flow_data
    else:
        try:
            if url is None or headers is None:
                url, headers = load_server()
            from parse_flow import _unwrap, extract_data
            resp = call_tool(url, headers, "query_requirement_flow", {"demandId": demand_id})
            fd = extract_data(_unwrap(json.dumps(resp, ensure_ascii=False)))
        except Exception as e:
            say("  [提示] flow 查询失败（%s），检2/3/4 跳过" % str(e)[:120])
    demand = {}
    if isinstance(fd, dict):
        demand = fd.get("demand") or fd.get("requirement") or {}
        if isinstance(demand, list) and demand:
            demand = demand[0] if isinstance(demand[0], dict) else {}

    # ---------- 检 2：时间漂移（参考） ----------
    platform_ut = demand.get("updateTime") if isinstance(demand, dict) else None
    local_upd = fm.get("updated")
    if platform_ut or local_upd:
        say("  检2 时间漂移 : 平台 updateTime = %s / 本地 updated = %s"
            % (platform_ut or "（无）", local_upd or "（无）"))
        status = "unknown"
        if platform_ut and local_upd:
            try:
                from datetime import datetime
                def _p(v):
                    v = v.replace("T", " ")
                    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                        try:
                            return datetime.strptime(v, f)
                        except ValueError:
                            continue
                    return None
                pt, lt = _p(platform_ut), _p(local_upd)
                if pt and lt:
                    if pt > lt:
                        status = "later"
                        say("      ⚠️ 平台晚于本地 updated —— **但日期粒度不可全信**，"
                            "以检1 内容比对结论为准")
                        result["warnings"].append("平台 updateTime 晚于本地 updated")
                    else:
                        status = "ok"
                        say("      ✅ 本地不早于平台，无时间漂移")
            except Exception:
                pass
        if status == "unknown":
            say("      [提示] 时间无法解析，以检1 内容比对为准")
        result["checks"]["time"] = {"status": status,
                                    "platformUpdateTime": platform_ut,
                                    "localUpdated": local_upd}
    else:
        result["checks"]["time"] = {"status": "skip"}

    # ---------- 检 3：共同受理人一致性 ----------
    plat_co = _fmt_person(demand.get("commonReceiver") if isinstance(demand, dict) else None)
    local_co = fm.get("co_receiver")
    if local_co and local_co.lower() in NONE_MARKS:
        local_co = None
    if plat_co is None and local_co is None:
        result["checks"]["co_receiver"] = {"status": "ok", "platform": None, "local": None}
        say("  检3 共同受理人: ✅ 平台与本地均为空")
    elif plat_co and local_co and _same_person(plat_co, local_co):
        result["checks"]["co_receiver"] = {"status": "ok", "platform": plat_co, "local": local_co}
        say("  检3 共同受理人: ✅ 一致（%s）" % plat_co)
    else:
        result["checks"]["co_receiver"] = {"status": "mismatch",
                                          "platform": plat_co, "local": local_co}
        result["warnings"].append("共同受理人不一致")
        say("  检3 共同受理人: ⚠️ 不一致 —— 平台 = %s / 本地 co_receiver = %s"
            % (plat_co or "（无）", local_co or "（无）"))
        if plat_co:
            say("      建议把 front matter 改为： co_receiver: %s" % plat_co)

    # ---------- 检 4：上线日期冲突 ----------
    wish = demand.get("wishDate") if isinstance(demand, dict) else None
    plan = None
    m = RE_PLAN_DATE_CN.search(md_text)
    if m:
        plan = (int(m.group(1)), int(m.group(2)))
    else:
        m = RE_PLAN_DATE_ISO.search(md_text)
        if m:
            plan = (int(m.group(1)), int(m.group(2)))
    wish_ym = None
    if isinstance(wish, str) and re.match(r"^\d{4}-\d{2}", wish.strip()):
        wish_ym = (int(wish[:4]), int(wish[5:7]))
    if wish_ym and plan:
        if wish_ym == plan:
            result["checks"]["plan_date"] = {"status": "ok", "wishDate": wish, "minutes": plan}
            say("  检4 上线日期 : ✅ 一致（平台 wishDate=%s / 纪要=%d年%02d月）"
                % (wish, plan[0], plan[1]))
        else:
            result["checks"]["plan_date"] = {"status": "mismatch", "wishDate": wish, "minutes": plan}
            result["warnings"].append("上线日期不一致")
            import calendar
            from datetime import date, timedelta
            last_day = calendar.monthrange(plan[0], plan[1])[1]
            adv = date(plan[0], plan[1], last_day) - timedelta(days=14)
            say("  检4 上线日期 : ⚠️ 不一致 —— 平台 wishDate = %s / 纪要 = %d年%02d月"
                % (wish, plan[0], plan[1]))
            say("      reviewDeliveryTime 按纪要推算应为 %s（%d-%02d 月末 %d 日 − 14 天）；"
                % (adv.isoformat(), plan[0], plan[1], last_day))
            say("      与平台排期相差 %d 个月，须向用户确认取哪个口径再提交评审"
                % abs((wish_ym[0] * 12 + wish_ym[1]) - (plan[0] * 12 + plan[1])))
    else:
        result["checks"]["plan_date"] = {"status": "skip",
                                         "wishDate": wish, "minutes": plan}
        say("  检4 上线日期 : ⚪ 跳过（平台 wishDate 或纪要预计上线日期缺失）")

    # ---------- 汇总 ----------
    if result["warnings"]:
        say("  —— 三检命中 %d 项告警：%s ——"
            % (len(result["warnings"]), "、".join(result["warnings"])))
        say("  ⇒ 存在告警时：内容漂移请先 /ba-to-dev --force 或手工补齐一/二章；"
            "其余按提示同步 front matter 后继续")
    else:
        say("  —— 四检全部通过，可按当前 MD 评审 ——")
    return result


def main():
    ap = argparse.ArgumentParser(description="评审前四检（内容漂移/时间/共同受理人/上线日期）")
    ap.add_argument("--md", required=True, help="本地 ba-to-dev 需求 MD 路径")
    ap.add_argument("--demandId", required=True, help="需求编号，如 R26xxxxxxx")
    ap.add_argument("--skip-diff", dest="skip_diff", action="store_true",
                    help="跳过检1 内容比对（省 1 次 query_requirement 请求）")
    ap.add_argument("--json", dest="as_json", action="store_true",
                    help="以 JSON 输出结果（供自动化消费）")
    a = ap.parse_args()
    try:
        res = run_checks(a.md, a.demandId, skip_diff=a.skip_diff, quiet=a.as_json)
    except Exception as e:
        print("== ERROR: %s" % str(e)[:500], file=sys.stderr)
        sys.exit(1)
    if a.as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0)


if __name__ == "__main__":
    main()
