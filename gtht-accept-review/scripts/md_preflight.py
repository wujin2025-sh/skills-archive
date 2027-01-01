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
  检5（2026-12-25 P2 新增）纪要要素一致性：自动扫描「需求补充说明」承诺的机制是否在
             「各系统改造功能」逐系统落地，以及「2. 改造范围」各系统是否都有对应改造功能块；
             R2612240467 实测：补充说明承诺「审核通过参数生效」，但第 3(2)① 后台仅写
             「查询、修改功能」漏写审核控制，靠人工发现，现由检5 在 prepare 前自动拦截。

具体化：检4 上线日期口径（2026-12-15 P1）
  原检4 只报「平台 wishDate 与纪要预计上线日期不一致」，不给处置动作、不认已确认口径，
  每轮评审都要人工追问一次（R2612150052：平台 2027-02-28 / 纪要 2027年03月，差 1 个月）。
  现由 review_caliber.py 统一裁决：
    · 同时给出两个 reviewDeliveryTime——按纪要（月末 − 14 天）/ 按平台（wishDate − 14 天）
    · --wishdate md|platform 显式指定本次口径（默认 md，纪要才是评审会上确认过的对客档期）
    · front matter 已有 plan_month + review_delivery_time 留痕时视为 acknowledged，
      只 ℹ️ 提示、不再计入告警（配 --sync-caliber / kjptai_prepare.py --sync-md 落痕）

补纪要场景降级（2026-12-31 P2，R2612230036 实测驱动）：
  add_requirement_review_minutes 仅新增会议纪要、不写 reviewDeliveryTime，无需对检4
  做「一次定案」追问。故 run_checks 新增 minutes_only 参数（None=按 flow 状态自动推断，
  「待拆分」即已评审→仅补纪要；--minutes-only/--full-review 可显式覆盖）：该场景下
  检4 口径冲突降级为 ℹ️ 提示，不输出 reviewDeliveryTime A/B 两案、不计入告警。

用法：
  # 独立运行（自查单份文档）
  python md_preflight.py --md <MD_PATH> --demandId R26xxxxxxx
  python md_preflight.py --md <MD_PATH> --demandId R26xxxxxxx --skip-diff   # 跳过检1（省 1 次 API）
  python md_preflight.py --md <MD_PATH> --demandId R26xxxxxxx --wishdate platform
  python md_preflight.py --md <MD_PATH> --demandId R26xxxxxxx --sync-caliber md  # 只留痕口径
  python md_preflight.py --md <MD_PATH> --demandId R26xxxxxxx --minutes-only  # 强制补纪要场景

  # 由 query_flow.py --check-md 自动调用（复用同一 url/headers，不重复鉴权）
  query_flow.py --demandId R26xxxxxxx --parse --check-md <MD_PATH> [--wishdate md|platform]
                [--minutes-only|--full-review]

退出码：0=四检+纪要一致性执行完成（无论有无告警）；1=鉴权/网络/响应解析异常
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
# 兼容两种写法：单行 `co_receiver: 潘首道-020177` / YAML 列表式 `co_receiver:\n  - 潘首道-020177`
RE_FM_CO_RECEIVER = re.compile(r"^co_receiver:\s*(.*?)\s*$", re.M)
RE_FM_CO_ITEM = re.compile(r"^\s+-\s+(.+?)\s*$")

# 纪要末行「预计上线日期：YYYY年MM月上线」/「预计上线日期：YYYY-MM-DD」
RE_PLAN_DATE_CN = re.compile(r"预计上线日期[：:]\s*(\d{4})\s*年\s*(\d{1,2})\s*月")
RE_PLAN_DATE_ISO = re.compile(r"预计上线日期[：:]\s*(\d{4})-(\d{2})-(\d{2})")

# 平台原文里的填写占位符（ba-to-dev 生成时会被滤除，比对时两侧都丢弃）
RE_PLACEHOLDER = re.compile(r"^[【\[]\s*填写[^】\]]*[】\]]$")

# Markdown 水平分隔线 / 纯分隔符（2026-12-15 优化 P1：消除「本地多一行 ---」假告警）
# 命中场景：ba-to-dev 文档 front matter 结束符 `---`、章节间的 `---` 被 extract_md_sections
# 纳入一/二章 chunk，而平台 description 无对应行，误报「本地多出 1 行 ---」。
# 规则：纯 - / * / _ 且长度≥3（允许夹空格），两侧同源丢弃；不影响含文字的正文行。
RE_HRULE = re.compile(r"^\s*(?:-\s*){3,}$|^\s*(?:\*\s*){3,}$|^\s*(?:_\s*){3,}$")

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
        if RE_HRULE.match(t):          # 水平分隔线 ---/***/___，两侧同源丢弃（P1 假告警修复）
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
        val = m.group(1).strip().strip("'\"")
        if not val:
            # YAML 列表式：从 co_receiver: 行之后收集紧邻的 `  - xxx` 项（遇非列表行停止）
            tail = md_text[m.end():].splitlines()
            items = []
            for ln in tail:
                im = RE_FM_CO_ITEM.match(ln)
                if im:
                    items.append(im.group(1).strip().strip("'\""))
                elif ln.strip() == "":
                    continue
                else:
                    break
            val = "、".join(items)
        fm["co_receiver"] = val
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


# ---------------------------------------------------------------- 检5：纪要要素一致性

# 机制规则：(显示名, 补充说明触发词, 落地校验词, 校验粒度)
#   system_block_if_param_maint = 补充说明承诺该机制时，凡「各系统改造功能」中涉及参数
#   维护（查询/修改/设置/录入）的系统块，都必须体现落地词；显式声明「不涉及/不承担」的
#   系统块豁免（且不算已落地），避免「前台写了审核、后台漏写」与「否定被当肯定」双向失真。
MECHANISM_RULES = (
    ("审核通过才生效",
     ("审核通过", "审核生效", "审核后生效", "审核功能", "增加审核"),
     ("审核",), "system_block_if_param_maint"),
    ("灰度切换", ("灰度",), ("灰度",), "global"),
    ("熔断降级", ("熔断",), ("熔断",), "global"),
    ("双路下发", ("双路",), ("双路",), "global"),
)

RE_MINUTES_HEAD = re.compile(r"^#{2,6}\s*\*{0,2}评审纪要\*{0,2}\s*$")
RE_MINUTES_END = re.compile(r"^#{2,6}\s*\*{0,2}(?:相关链接|附录)\*\*?\s*$|^---\s*$")
RE_ITEM_HEAD = re.compile(r"^\s*(\d+)\.\s*\*\*(.+?)\*\*")
RE_SYS_BLOCK = re.compile(r"^\s*\(([1-9]\d?)\)\s*(.+?)[:：]\s*$")
RE_PARAM_MAINT = re.compile(r"参数|额度|阈值|菜单")
RE_MAINT_VERB = re.compile(r"查询|修改|设置|维护|录入|提交")
# 只读/停用语义排除：这类改造不写生效参数，不应要求「审核」字样
RE_PARAM_READONLY = re.compile(r"只读|停用|关闭|移交|迁出|不再作为.*入口|不再提供修改提交|仅查看")
# 显式否定机制归属（如「后台不涉及审核」）：既不算落地，也不报缺漏
RE_NEGATED_MECHANISM = r"(?:不涉及|不承担|不参与|无需|不做|不含|无)[^，。；、\n]{0,6}"


# 「审核」承担侧动作：消费侧表述（「接收审核通过生效的参数」）不算承担审核职责
RE_AUDIT_OWNER = re.compile(
    r"审核(?:操作|提交|功能|控制|入口|流程|人|通过后才生效|通过后参数生效|通过才生效|不通过不生效)"
    r"|增加审核|新增审核|提供审核|开展审核|执行审核|统一审核")
RE_OWNER_PATTERNS = {"审核": RE_AUDIT_OWNER}


def _strip_negated_mechanism(text, token):
    return re.sub(RE_NEGATED_MECHANISM + re.escape(token), "", text)


def _mechanism_landed(text, token):
    pat = RE_OWNER_PATTERNS.get(token)
    return bool(pat.search(text) if pat else token in text)


def extract_minutes_items(md_text):
    """提取评审纪要各编号条目：返回 {1: '正文', 2: ..., 9: ...}，未找到返回 {}"""
    lines = md_text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if RE_MINUTES_HEAD.match(ln.strip()):
            start = i + 1
            break
    if start is None:
        return {}
    items, cur = {}, None
    for ln in lines[start:]:
        s = ln.strip()
        if RE_MINUTES_END.match(s):
            break
        m = RE_ITEM_HEAD.match(ln)
        if m:
            cur = int(m.group(1))
            items[cur] = m.group(2) + "\n" + ln[m.end():]
        elif cur is not None:
            items[cur] += "\n" + ln
    return items


def _split_system_blocks(func_text):
    """把「3. 各系统改造功能」按 (1)/(2)/... 拆成 [(系统名, 块正文), ...]"""
    blocks, cur_name, buf = [], None, []
    for ln in func_text.splitlines():
        m = RE_SYS_BLOCK.match(ln)
        if m:
            if cur_name:
                blocks.append((cur_name, "\n".join(buf)))
            cur_name, buf = m.group(2).strip(), []
        elif cur_name is not None:
            buf.append(ln)
    if cur_name:
        blocks.append((cur_name, "\n".join(buf)))
    return blocks


def check_minutes_consistency(md_text):
    """检5：评审纪要要素一致性（纯本地扫描，零网络开销）。

    返回 {"status": "ok"|"warn"|"skip", "issues": [str], "checked": [str]}。
    """
    items = extract_minutes_items(md_text)
    if not items or 1 not in items or 3 not in items:
        return {"status": "skip", "issues": [], "checked": []}
    supp = items[1]
    funcs = items[3]
    blocks = _split_system_blocks(funcs)
    issues, checked, notes = [], [], []

    # 5a：补充说明承诺的机制，须在各系统改造功能中落地
    for name, triggers, tokens, scope in MECHANISM_RULES:
        if not any(t in supp for t in triggers):
            continue
        checked.append(name)
        if scope == "global":
            if not any(t in funcs or t in items.get(9, "") for t in tokens):
                issues.append("补充说明承诺「%s」，但「3. 各系统改造功能」与「9. 业务关注点」"
                              "均未体现 %s" % (name, "/".join(tokens)))
        elif scope == "system_block_if_param_maint":
            landed = False
            for sys_name, body in blocks:
                clean = body
                for token in tokens:
                    clean = _strip_negated_mechanism(clean, token)
                # 块级肯定体现该机制即视为覆盖（同一系统可能分多条 ①②③ 描述）
                if any(_mechanism_landed(clean, t) for t in tokens):
                    landed = True
                    continue
                for ln in body.splitlines():
                    if (RE_PARAM_MAINT.search(ln) and RE_MAINT_VERB.search(ln)
                            and not RE_PARAM_READONLY.search(ln)
                            and not any(re.search(RE_NEGATED_MECHANISM + re.escape(t), ln)
                                        for t in tokens)):
                        issues.append("补充说明承诺「%s」，但第 3 项「%s」涉及参数维护却未写 %s"
                                      "（须补齐落地表述或显式声明不涉及，避免绕过审核生效）"
                                      % (name, sys_name, "/".join(tokens)))
                        break   # 同一系统块只报一次，避免条目多条时刷屏
            if blocks and not landed:
                issues.append("补充说明承诺「%s」，但第 3 项无任何系统承担该机制（勿把「不涉及」当落地）"
                              % name)

    # 5b：「2. 改造范围」列出的系统，须在「3. 各系统改造功能」有对应块
    scope_line = items.get(2, "")
    scope_systems = [s.strip() for s in re.split(r"[,，、;；\n]", scope_line)
                     if s.strip() and s.strip() not in ("改造范围：", "改造范围:")]
    block_names = [n for n, _ in blocks]
    for sys_name in scope_systems:
        core = re.sub(r"系统$", "", sys_name).strip()
        if not core:
            continue
        checked.append("系统覆盖:" + core)
        if not any(core in bn or bn in sys_name for bn in block_names):
            # 提示级：改造范围可能含非本组配合系统（如账户系统打标）或统一在外围条款说明，
            # 不计入告警，避免误报阻塞评审。
            notes.append("「2. 改造范围」含「%s」，但「3. 各系统改造功能」无独立系统块"
                         "（若为非本组配合系统可忽略）" % sys_name)

    return {"status": "warn" if issues else "ok", "issues": issues,
            "notes": notes, "checked": checked}


def run_checks(md_path, demand_id, url=None, headers=None, skip_diff=False,
               flow_data=None, quiet=False, wishdate_pref="md", minutes_only=None):
    """执行四检并打印报告。返回结果字典（供上层判断/测试）。

    flow_data：可直接传入已解析的 flow 数据（query_flow.py 已查过，避免重复请求）
    wishdate_pref：检4 口径偏好 md|platform（2026-12-15 P1；纪要口径=md 为默认，
                   因为评审纪要才是评审会上确认过的对客档期）
    minutes_only：是否「仅新增会议纪要」场景（2026-12-31 P2）：
                  None=按 flow 状态自动推断（「待拆分」=已评审→仅补纪要）；
                  True/False=由 --minutes-only / --full-review 显式覆盖。
                  为真时检4 冲突降级 ℹ️ 提示，不输出 A/B 两案、不计入告警。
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

    # 是否「仅新增会议纪要」场景（2026-12-31 P2）：None 时按 flow 状态自动推断
    # 「待拆分」=已完成评审，幂等规则只允许 add_requirement_review_minutes（不写交付时间）
    if minutes_only is None:
        flow_obj = fd.get("flow") if isinstance(fd, dict) else None
        state = ((demand.get("boardName") if isinstance(demand, dict) else None)
                 or (flow_obj.get("statusName") if isinstance(flow_obj, dict) else None)
                 or (fd.get("flowName") if isinstance(fd, dict) else None)) if fd else None
        minutes_only = (state == "待拆分")
    result["minutesOnly"] = bool(minutes_only)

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

    # ---------- 检 4：上线日期冲突（口径显式化，2026-12-15 P1） ----------
    # 原实现只报「不一致」不给处置动作，也不认已确认口径 → 每轮评审都要人工追问一次。
    # 现改为 review_caliber 统一裁决：同时给出「按纪要 / 按平台」两个 reviewDeliveryTime，
    # 支持 --wishdate md|platform 显式指定；front matter 已有 plan_month 留痕时视为
    # 口径已确认（acknowledged），只做 ℹ️ 提示、不再计入告警，杜绝重复追问。
    wish = demand.get("wishDate") if isinstance(demand, dict) else None
    cal = None
    try:
        from review_caliber import resolve as _resolve_caliber
        cal = _resolve_caliber(md_text, wish, pref=(wishdate_pref or "md"))
    except Exception as e:
        say("  [提示] review_caliber 不可用（%s），检4 退回不做口径裁决" % str(e)[:120])
    result["reviewDeliveryTime"] = cal
    if cal and (cal["md"] or cal["platform"]):
        if not cal["conflict"]:
            result["checks"]["plan_date"] = {"status": "ok", "wishDate": wish,
                                            "caliber": cal["caliber"],
                                            "reviewDeliveryTime": cal["chosen"]}
            say("  检4 上线日期 : ✅ 两口径一致（平台 wishDate=%s / 纪要=%s）"
                "→ reviewDeliveryTime=%s"
                % (wish or "（无）", cal["month"] or "（无）", cal["chosen"]))
        elif cal["acknowledged"]:
            result["checks"]["plan_date"] = {"status": "acknowledged", "wishDate": wish,
                                            "minutes": cal["month"],
                                            "caliber": cal["caliber"],
                                            "reviewDeliveryTime": cal["chosen"]}
            say("  检4 上线日期 : ℹ️ 平台 wishDate=%s 与纪要 %s 不同，但 front matter "
                "已留痕口径（plan_month）→ 按已确认口径 %s 继续，不重复告警"
                % (wish, cal["month"], cal["chosen"]))
        elif minutes_only:
            result["checks"]["plan_date"] = {"status": "info", "wishDate": wish,
                                            "minutes": cal["month"],
                                            "caliber": cal["caliber"],
                                            "reviewDeliveryTime": cal["chosen"],
                                            "reason": "仅新增会议纪要，不写交付时间字段"}
            say("  检4 上线日期 : ℹ️ 平台 wishDate=%s / 纪要=%s 口径不同，但本次仅新增会议纪要"
                "（不写 reviewDeliveryTime）→ 仅提示、不阻断，无需 --wishdate 定案"
                % (wish, cal["month"]))
        else:
            result["checks"]["plan_date"] = {"status": "mismatch", "wishDate": wish,
                                            "minutes": cal["month"],
                                            "caliber": cal["caliber"],
                                            "reviewDeliveryTime": cal["chosen"],
                                            "reviewDeliveryTimeMd": cal["md"],
                                            "reviewDeliveryTimePlatform": cal["platform"]}
            result["warnings"].append("上线日期口径待定")
            say("  检4 上线日期 : ⚠️ 平台 wishDate = %s / 纪要 = %s 口径不同"
                % (wish, cal["month"]))
            say("      A. 按纪要 %s → reviewDeliveryTime = %s"
                % (cal["month"], cal["md"] or "（算不出）"))
            say("      B. 按平台 %s → reviewDeliveryTime = %s"
                % (wish, cal["platform"] or "（算不出）"))
            say("      处置（一次定案，不重复追问）：把用户选定口径一次性带进连跑确认即可——")
            say("        · 命令行：kjptai_prepare.py --md <MD> --wishdate md|platform"
                "（或 md_preflight.py --wishdate …）")
            say("        · 落库后用 --sync-md 把口径写回 front matter（plan_month + "
                "review_delivery_time），此后本检自动转 acknowledged，不再告警")
    else:
        result["checks"]["plan_date"] = {"status": "skip", "wishDate": wish,
                                         "minutes": cal["month"] if cal else None}
        say("  检4 上线日期 : ⚪ 跳过（平台 wishDate 或纪要预计上线日期缺失）")

    # ---------- 检 5：纪要要素一致性（2026-12-25 P2 新增，纯本地零网络） ----------
    mc = check_minutes_consistency(md_text)
    result["checks"]["minutes_consistency"] = mc
    if mc["status"] == "skip":
        say("  检5 纪要一致性: ⚪ 跳过（评审纪要小节或第 1/3 项缺失）")
    elif mc["status"] == "ok":
        say("  检5 纪要一致性: ✅ 机制落地与改造范围系统块逐项对应（%d 项）"
            % len(mc["checked"]))
    else:
        result["warnings"].append("纪要要素一致性")
        say("  检5 纪要一致性: ⚠️ 命中 %d 项不一致（prepare 前须补正本地 MD 评审纪要）:"
            % len(mc["issues"]))
        for issue in mc["issues"]:
            say("      - %s" % issue)
    for note in mc.get("notes", []):
        say("  检5 纪要一致性: ℹ️ %s" % note)

    # ---------- 汇总 ----------
    if result["warnings"]:
        say("  —— 四检+纪要一致性命中 %d 项告警：%s ——"
            % (len(result["warnings"]), "、".join(result["warnings"])))
        say("  ⇒ 存在告警时：内容漂移请先 /ba-to-dev --force 或手工补齐一/二章；"
            + ("" if minutes_only else "上线日期口径按检4 结论（必要时带 --wishdate 定案）；")
            + "纪要要素不一致请先补正评审纪要从属系统/机制描述；其余按提示同步 front matter 后继续")
    else:
        say("  —— 四检+纪要一致性全部通过，可按当前 MD %s ——"
            % ("补纪要" if minutes_only else "评审"))
    return result


def sync_co_receiver(md_path, plat_co):
    """把平台共同受理人写回本地 MD front matter（单行规范格式），供落库后同步调用。

    2026-12-15 优化 P2：原流程落库后由人工补 co_receiver，检3 下轮仍告警；本函数
    把该同步动作固化——接受 `姓名-工号` 或 `姓名A-工号A、姓名B-工号B`，统一写成
    `co_receiver: 值`（库内主流单行格式，多人用 `、` 分隔）。

    返回 (changed: bool, old: str|None, new: str|None)。幂等：值一致时不写盘。
    """
    path = Path(md_path)
    text = path.read_text(encoding="utf-8")
    plat_co = (plat_co or "").strip()
    m = RE_FM_CO_RECEIVER.search(text)
    old = None
    if m:
        old = m.group(1).strip().strip("'\"")
        if not old:
            tail = text[m.end():].splitlines()
            items = []
            for ln in tail:
                im = RE_FM_CO_ITEM.match(ln)
                if im:
                    items.append(im.group(1).strip().strip("'\""))
                elif ln.strip() == "":
                    continue
                else:
                    break
            old = "、".join(items) or None
    if _same_person(old, plat_co) or (not old and not plat_co):
        return False, old, plat_co or None
    if plat_co:
        new_line = "co_receiver: %s" % plat_co
    else:
        new_line = "co_receiver: -"
    if m:
        # 替换整个 co_receiver 块：单行直接换该行；列表式连 `  - xxx` 续行一并替换。
        # 用「按整行重建」避免字节偏移算错吞掉换行（2026-12-15 实测修复）。
        lines = text.splitlines(keepends=True)
        # m.group(0) 是 co_receiver 单行内容（不含换行）；定位其所在行
        idx = None
        running = 0
        for i, ln in enumerate(lines):
            if running <= m.start() < running + len(ln):
                idx = i
                break
            running += len(ln)
        eol = lines[idx][len(lines[idx].rstrip("\r\n")):]
        out_lines = lines[:idx] + [new_line + eol]
        j = idx + 1
        while j < len(lines):
            if RE_FM_CO_ITEM.match(lines[j].rstrip("\r\n")):
                j += 1              # 吞掉列表式续行
            else:
                break
        out_lines += lines[j:]
        text = "".join(out_lines)
    else:
        # front matter 内无该字段：插到首个 `---` 结束符之前
        fm_end = re.search(r"^---\s*$", text[4:], re.M)
        if fm_end:
            pos = 4 + fm_end.start()
            text = text[:pos] + new_line + "\n" + text[pos:]
        else:
            return False, old, None
    path.write_text(text, encoding="utf-8")
    return True, old, plat_co or None


def main():
    ap = argparse.ArgumentParser(description="评审前四检+纪要一致性（内容漂移/时间/共同受理人/上线日期/纪要要素）")
    ap.add_argument("--md", required=True, help="本地 ba-to-dev 需求 MD 路径")
    ap.add_argument("--demandId", required=True, help="需求编号，如 R26xxxxxxx")
    ap.add_argument("--skip-diff", dest="skip_diff", action="store_true",
                    help="跳过检1 内容比对（省 1 次 query_requirement 请求）")
    ap.add_argument("--json", dest="as_json", action="store_true",
                    help="以 JSON 输出结果（供自动化消费）")
    ap.add_argument("--sync-co", metavar="VALUE", default=None,
                    help="落库后同步模式：把平台共同受理人（如 潘首道-020177）写回 front matter 并退出；"
                         "传 '-' 表示清空。默认不启用，保持四检只读语义")
    ap.add_argument("--wishdate", choices=("md", "platform"), default="md",
                    help="检4 口径偏好：md=按纪要预计上线日期（默认）/ platform=按平台 wishDate")
    mg = ap.add_mutually_exclusive_group()
    mg.add_argument("--minutes-only", dest="minutes_only", action="store_true",
                    help="强制按「仅新增会议纪要」场景：检4 冲突降级 ℹ️ 提示、不给 A/B 两案")
    mg.add_argument("--full-review", dest="minutes_only", action="store_false",
                    help="强制按「完成评审」场景：检4 冲突继续输出 A/B 两案并计入告警")
    ap.set_defaults(minutes_only=None)
    ap.add_argument("--sync-caliber", dest="sync_caliber", choices=("md", "platform"),
                    default=None,
                    help="落库后同步模式：把采用口径（plan_month + review_delivery_time）写回 "
                         "front matter 并退出，此后检4 转 acknowledged 不再告警")
    a = ap.parse_args()

    if a.sync_co is not None:
        val = "" if a.sync_co == "-" else a.sync_co
        changed, old, new = sync_co_receiver(a.md, val)
        print("共同受理人同步: %s（旧=%s / 新=%s）"
              % ("已写回" if changed else "无需改动", old or "（无）", new or "（无）"))
        sys.exit(0)
    if a.sync_caliber is not None:
        try:
            from review_caliber import resolve as _resolve, sync_front_matter
            text = Path(a.md).read_text(encoding="utf-8")
            wish = None
            try:
                url, headers = load_server()
                from parse_flow import _unwrap, extract_data
                resp = call_tool(url, headers, "query_requirement_flow",
                                 {"demandId": a.demandId})
                fd = extract_data(_unwrap(json.dumps(resp, ensure_ascii=False))) or {}
                demand = fd.get("demand") or {}
                wish = demand.get("wishDate") if isinstance(demand, dict) else None
            except Exception as e:
                print("  [提示] 未取到平台 wishDate（%s），仅按纪要口径留痕" % str(e)[:100])
            cal = _resolve(text, wish, pref=a.sync_caliber)
            chosen_month = cal.get("chosen_month") or cal["month"]
            changed, details = sync_front_matter(
                a.md, review_delivery_time=cal["chosen"], plan_month=chosen_month)
            print("口径同步(%s): %s → reviewDeliveryTime=%s / plan_month=%s"
                  % (a.sync_caliber, "已写回" if changed else "无需改动",
                     cal["chosen"], chosen_month))
            for k, v in details.items():
                print("  %-22s %s → %s" % (k, v["old"] or "（无）", v["new"]))
        except Exception as e:
            print("== ERROR: 口径同步失败 %s" % str(e)[:300], file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    try:
        res = run_checks(a.md, a.demandId, skip_diff=a.skip_diff, quiet=a.as_json,
                         wishdate_pref=a.wishdate, minutes_only=a.minutes_only)
    except Exception as e:
        print("== ERROR: %s" % str(e)[:500], file=sys.stderr)
        sys.exit(1)
    if a.as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0)


if __name__ == "__main__":
    main()
