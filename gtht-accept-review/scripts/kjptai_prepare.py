#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kjptai MCP 通用 prepare + 令牌提取工具（gtht-story-split / gtht-accept-review 共用）

背景：kjptai MCP 两段式确认中，confirmationToken 藏在 prepare 响应 structuredContent.data 里，
工具渲染层只显示 content[0].text 摘要，Agent 拿不到令牌。本脚本 HTTP 直连 kjptai MCP，
一步完成 prepare + 摘要提取 + 令牌提取 + requestId 生成，省掉「对话内 prepare → HTTP 重放」两遍调用。

用法：
  python kjptai_prepare.py --tool create_story --args '{"demandId":"R2608130111", ...}'
  python kjptai_prepare.py --tool start_technical_evaluation --args '{"demandId":"R2608130111","reloadEvaluateMessage":"0"}'
  python kjptai_prepare.py --tool add_requirement_review_minutes --args '{"demandId":"...", ...}'
  python kjptai_prepare.py --tool add_requirement_review_minutes --md <需求MD> --submit
      # 注意：本工具为「新增一条会议纪要」，不覆盖平台已有旧版纪要，需求状态不变
  python kjptai_prepare.py --tool review_requirement --args '{...}' --submit
      # --submit：prepare 成功后自动携带 confirmed=true 提交（--yes 语义，仅显式指定启用，默认仅 prepare）

  # 2026-12-28 P2 落地：补纪要 prepare / submit 输出「新增一条、非覆盖旧纪要」提示
  # 2026-12-15 优化：--md 一键组参（免写临时脚本、免手工拼 3KB HTML 与交付时间）
  python kjptai_prepare.py --tool review_requirement --md <需求MD> --submit
  python kjptai_prepare.py --tool review_requirement --md <需求MD> --wishdate platform --submit
  python kjptai_prepare.py --tool review_requirement --md <需求MD> --submit --sync-md
      # --md：从 ba-to-dev MD 自动组参（需求号/title/纪要 HTML/isService/评审交付时间）
      # --wishdate md|platform：检4 口径偏好（md=按纪要预计上线日期，默认）
      # --sync-md：落库成功后把 status/plan_month/review_delivery_time 写回 front matter
      # --args 可与 --md 并用，作为字段覆盖（如 {"subdivisionType":"缺陷"}）

输出：
  1. 打印确认摘要（content[0].text，供向用户展示并等待明确确认）
  2. 保存 /tmp/kjptai_confirm_params.json（当次）+ /tmp/kjptai_confirm_params.<tool>.json（按工具快照）：
     {"tool": ..., "confirmationToken": ..., "expectedUpdateTime": ..., "sessionId": ...,
      "requestId": <服务端 submitArguments.requestId，缺失回退新 UUID>, "localRequestId": <本地备用 UUID>,
      "serverSubmitArgs": <服务端 submitArguments 原文（values/requestId 权威值）>, "args": <prepare 原参数>}
     另追加一条审计记录到 /tmp/kjptai_confirm_history.jsonl（prepare/submit 各一条），
     连跑（受理+评审）时两条链路的 requestId/令牌不再互相覆盖。
  提交时在对话内用 MCP 工具携带 confirmed=true + 上述字段完成落库；或直接 --submit 一步完成（同一会话内自动提交）。

requestId 规则（2026-10-21 强化）：提交一律以**服务端 prepare 回显 mcpContinuation.submitArguments.requestId**
为准（脚本已自动提取并覆盖落盘 requestId 字段）；本地 UUID 仅服务端未回显时才回退使用。
"""
import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.request
import uuid
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review_caliber  # noqa: E402  （口径裁决 + front matter 回写共用实现）

MCP_JSON = os.path.expanduser("~/.workbuddy/mcp.json")
OUT = "/tmp/kjptai_confirm_params.json"
OUT_BY_TOOL = "/tmp/kjptai_confirm_params.%s.json"   # 按工具快照（连跑不互相覆盖）
HISTORY = "/tmp/kjptai_confirm_history.jsonl"        # 审计留痕（prepare/submit 各一条）
SESSION_CACHE = "/tmp/kjptai_mcp_session.json"
SESSION_TTL = 300  # 秒（5 分钟），期间复用 initialize 的 sessionId，省 2 次 HTTP 往返

# --md 模式支持的工具与落库后 front matter 状态映射
MD_TOOLS = ("accept_requirement", "review_requirement", "add_requirement_review_minutes")
MINUTES_TOOL = "add_requirement_review_minutes"


# 2026-12-28 P2（R2612240467 优化点落地）：补纪要 = 新增一条且保留旧版纪要
def print_minutes_append_notice(tool, args=None):
    """补纪要场景明确「新增一条、非覆盖」，避免用户误以为旧版纪要已被替换（2026-12-28 P2）。"""
    if tool != MINUTES_TOOL:
        return
    title = (args or {}).get("title") or "（默认会议主题）"
    print("== ⚠️ 补纪要语义提示（新增，非覆盖）==")
    print("  本操作为「新增一条会议纪要」，不会覆盖已存在的旧版纪要；")
    print("  若平台已存在旧纪要，新旧将并存，需求状态保持不变。")
    print("  本次会议主题：%s（可据此区分新旧纪要）" % title)


def _print_minutes_success_hint(args):
    """提交 SUCCESS 后重申新增语义，覆盖 --submit / --submit-cached 两条路径。"""
    print("  ℹ️ 已新增一条会议纪要（非覆盖旧纪要）：旧版纪要仍保留，需求状态不变。")
    print("     本次会议主题：%s（可据此区分新旧纪要）"
          % ((args or {}).get("title") or "（默认）"))
STATUS_AFTER = {"accept_requirement": "讨论中", "review_requirement": "待拆分"}
RE_FM_REQ_ID = re.compile(r"^req_id:\s*(R\d{6,})\s*$", re.M)
RE_H1 = re.compile(r"^#\s+(.+?)\s*$", re.M)
RE_FUNC_CODE = re.compile(r"功能号\s*[:：]?\s*[（(]?\s*(\d{5,6})")
# isService 判定关键词：交易/账户/资金/清算类业务 → 营运需求
SERVICE_HINTS = ("低延时", "集中交易", "集中清算", "清算", "资金", "账户", "负债",
                 "两融", "信用", "还款", "融资", "融券", "头寸", "对账")


def load_server():
    cfg = json.load(open(MCP_JSON, encoding="utf-8"))
    srv = cfg.get("mcpServers", {}).get("kjptai")
    if not srv:
        sys.exit("ERROR: mcp.json 中未找到 mcpServers.kjptai")
    return srv["url"], dict(srv.get("headers", {}))


def post(url, headers, body, session_id=None):
    h = dict(headers)
    if session_id:
        h["Mcp-Session-Id"] = session_id
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=h, method="POST")
    # 内置禁用代理：fintech.gtht.com.cn 走系统代理会挂起 60s 超时，直连秒级返回（2026-11-01）
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
    )
    resp = opener.open(req, timeout=60)
    sid = resp.headers.get("Mcp-Session-Id")
    raw = resp.read().decode("utf-8")
    return sid, raw


def load_session_cache():
    """读取缓存的 sessionId（5 分钟内有效），无/过期返回 None"""
    try:
        with open(SESSION_CACHE, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("session_id") and time.time() - data.get("ts", 0) < SESSION_TTL:
            return data["session_id"]
    except Exception:
        pass
    return None


def save_session_cache(sid):
    try:
        with open(SESSION_CACHE, "w", encoding="utf-8") as f:
            json.dump({"session_id": sid, "ts": time.time()}, f)
    except Exception:
        pass


def initialize_session(url, headers):
    """initialize + notifications/initialized，返回 sessionId 并写缓存（省重复握手）"""
    sid, _ = post(url, headers, {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                   "clientInfo": {"name": "kjptai-prepare", "version": "1.0"}}})
    post(url, headers, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    save_session_cache(sid)
    return sid


def _is_session_error(resp):
    """判断 tools/call 响应是否为 session 失效（需重新 initialize 重试）"""
    if not isinstance(resp, dict):
        return False
    err = resp.get("error")
    if err:
        msg = str(err).lower()
        if any(k in msg for k in ["session", "initialize", "not found", "invalid"]):
            return True
    result = resp.get("result")
    if isinstance(result, dict) and result.get("isError"):
        text = json.dumps(result, ensure_ascii=False).lower()
        if any(k in text for k in ["session", "initialize"]):
            return True
    return False


def parse_sse(raw):
    last = None
    for line in raw.split("\n"):
        line = line.strip()
        if line.startswith("data:"):
            try:
                last = json.loads(line[5:].strip())
            except Exception:
                pass
    if last is not None:
        return last
    try:
        return json.loads(raw)
    except Exception:
        return {"raw": raw}


def find_fields(obj, keys, path=""):
    """递归查找指定 key（不区分大小写包含匹配）的所有值"""
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if any(t in k.lower() for t in keys):
                hits.append((p, v))
            hits.extend(find_fields(v, keys, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits.extend(find_fields(v, keys, f"{path}[{i}]"))
    return hits


def extract_summary(resp):
    """取 content[0].text（markdown 摘要），无则取结构化内容 json"""
    try:
        for c in resp["result"]["content"]:
            if c.get("type") == "text" and c.get("text"):
                return c["text"]
        return json.dumps(resp["result"].get("structuredContent", {}), ensure_ascii=False)[:2000]
    except Exception:
        return json.dumps(resp, ensure_ascii=False)[:2000]


def _append_history(rec):
    """追加一条审计记录（jsonl，只追加不改写；prepare/submit 各一条）"""
    rec = dict(rec)
    rec.setdefault("ts", time.strftime("%Y-%m-%d %H:%M:%S"))
    try:
        with open(HISTORY, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def save_out(out, tool=None):
    """落盘：当次参数文件 + 按工具快照（连跑时受理/评审两条链路互不覆盖）"""
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    if tool:
        with open(OUT_BY_TOOL % tool, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        return OUT_BY_TOOL % tool
    return OUT


def _fetch_wish(demand_id, url=None, headers=None):
    """取平台 wishDate（2026-12-25 P2：默认 md 口径也拉取，用于同屏展示两口径差异）"""
    try:
        if url is None or headers is None:
            url, headers = load_server()
        call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "query_requirement_flow",
                           "arguments": {"demandId": demand_id}}}
        _sid, raw = post(url, headers, call, None)
        resp = parse_sse(raw)
        from parse_flow import _unwrap, extract_data
        data = extract_data(_unwrap(json.dumps(resp, ensure_ascii=False))) or {}
        demand = data.get("demand") or data.get("requirement") or {}
        if isinstance(demand, list) and demand:
            demand = demand[0] if isinstance(demand[0], dict) else {}
        return demand.get("wishDate") if isinstance(demand, dict) else None
    except Exception as e:
        print("  [提示] 未取到平台 wishDate（%s），口径回退按纪要" % str(e)[:120],
              file=sys.stderr)
        return None


def _guess_is_service(md_text):
    """营运需求判定：命中交易/账户/资金/清算类业务关键词 → "1"，否则 "0"（SKILL 规则 8）"""
    head = (md_text or "")[:2000]
    return "1" if any(k in head for k in SERVICE_HINTS) else "0"


def build_args_from_md(md_path, tool, demand_id=None, wishdate="md", extra=None):
    """从 ba-to-dev 需求 MD 自动组参（2026-12-15 P1，替代临时脚本 + 手工拼 HTML）。

    返回 (args, meta)；meta 含 md 路径、口径裁决结果（review_caliber.resolve 输出）。
    """
    text = Path(md_path).read_text(encoding="utf-8")
    m = RE_FM_REQ_ID.search(text)
    did = demand_id or (m.group(1) if m else None)
    if not did:
        sys.exit("ERROR: 无法从 MD 提取需求编号，请显式传 --demandId")

    # 2026-12-25 P2：始终拉平台 wishDate，让口径裁决与 prepare 摘要同屏呈现
    # 「纪要口径 / 平台口径 / 是否冲突」，避免用户先按默认 md 定案后才发现平台档期不同。
    wish = _fetch_wish(did)
    cal = review_caliber.resolve(text, wish, pref=wishdate)
    meta = {"md": str(md_path), "caliber": cal, "wishDate": wish}

    if tool == "accept_requirement":
        args = {"demandId": did}
    elif tool in ("review_requirement", "add_requirement_review_minutes"):
        from md_to_review_html import extract_review_lines, build_html
        lines = extract_review_lines(text)
        if lines is None:
            sys.exit("ERROR: MD 未找到「#### 评审纪要」小节，无法组纪要正文")
        func_codes = list(dict.fromkeys(RE_FUNC_CODE.findall(text)))
        html_out = build_html(lines, func_codes)
        if "预计上线日期" not in html_out:
            sys.exit("ERROR: 评审纪要小节缺「预计上线日期」行，禁止提交")
        h1 = RE_H1.search(text)
        name = re.sub(r"^\*+|\*+$", "", (h1.group(1).strip() if h1 else "需求评审"))
        args = {
            "demandId": did,
            "title": "%s_%s" % (name, date.today().strftime("%Y%m%d")),
            "reviewType": "评审通过",
            "summaryType": "2",
            "mettingSummary": html_out,
        }
        if tool == "review_requirement":
            if not cal["chosen"]:
                sys.exit("ERROR: 算不出 reviewDeliveryTime（纪要缺预计上线日期，"
                         "且未取到平台 wishDate）")
            args.update({
                "subdivisionType": "普通业务功能",
                "isService": _guess_is_service(text),
                "reviewDeliveryTime": cal["chosen"],
            })
    else:
        sys.exit("ERROR: --md 模式暂只支持 %s" % " / ".join(MD_TOOLS))

    if extra:
        args.update(extra)
    return args, meta


def print_caliber(meta, tool=None):
    """打印口径裁决（--md 组参时透明可见，避免默默采用某一口径）

    2026-12-31 P2：补纪要（tool=add_requirement_review_minutes）不写 reviewDeliveryTime，
    冲突时只打印 ℹ️ 提示，不提示「按 --wishdate 定案/切换」，避免无意义追问。
    2026-12-28 P2：受理 prepare（tool=accept_requirement）额外同屏输出
    「检4 A/B 两口径 + 一次确认连跑定案提示」，让用户在受理确认时即可一并
    裁决交付时间口径，无需回看上一轮 query_flow 输出。
    """
    cal = (meta or {}).get("caliber") or {}
    if not cal:
        return
    print("== 口径裁决（--md 组参）==")
    print("  纪要口径     :", cal.get("md") or "（无）")
    wish = meta.get("wishDate")
    print("  平台口径     :", cal.get("platform") or "（无%s）"
          % ("，平台 wishDate=%s" % wish if wish else "，平台 wishDate 未取到"))
    if wish and not cal.get("platform"):
        print("  平台 wishDate :", wish)
    print("  采用(--wishdate=%s): %s" % (cal.get("pref"), cal.get("chosen") or "（无）"))
    if cal.get("conflict"):
        if cal.get("acknowledged"):
            print("  ⚠️ 两口径不一致（平台 wishDate=%s → %s / 纪要 %s → %s）；"
                  "front matter 已留痕口径 %s，本次沿用不再追问"
                  % (wish or "（无）", cal.get("platform") or "（算不出）",
                     cal.get("month") or "（无）", cal.get("md") or "（算不出）",
                     cal.get("chosen") or "（无）"))
        elif tool == MINUTES_TOOL:
            print("  ℹ️ 两口径不一致（平台 wishDate=%s → %s / 纪要 %s → %s）；"
                  "本次仅新增会议纪要、不写 reviewDeliveryTime，仅提示不需定案"
                  % (wish or "（无）", cal.get("platform") or "（算不出）",
                     cal.get("month") or "（无）", cal.get("md") or "（算不出）"))
        else:
            print("  ⚠️ 两口径不一致（平台 wishDate=%s → %s / 纪要 %s → %s）；"
                  "本次按 --wishdate=%s 定案，切换请加 --wishdate platform|md"
                  % (wish or "（无）", cal.get("platform") or "（算不出）",
                     cal.get("month") or "（无）", cal.get("md") or "（算不出）",
                     cal.get("pref")))
    if cal.get("acknowledged"):
        print("  ℹ️ front matter 已有口径留痕（plan_month），本次沿用")

    if tool == "accept_requirement":
        pref = cal.get("pref") or "md"
        chosen = cal.get("chosen") or "（算不出）"
        print("== 检4 两口径 · 一次确认连跑定案（受理 → 评审）==")
        if cal.get("conflict"):
            print("  A 纪要口径 : 预计交付 %s（预计上线 %s）%s"
                  % (cal.get("md") or "（算不出）", cal.get("month") or "（无）",
                     "  ← 当前默认 --wishdate md" if pref == "md" else ""))
            print("  B 平台口径 : 预计交付 %s（平台 wishDate=%s）%s"
                  % (cal.get("platform") or "（算不出）", wish or "（无）",
                     "  ← 当前 --wishdate platform" if pref == "platform" else ""))
        else:
            print("  唯一口径   : %s（--wishdate=%s）" % (chosen, pref))
        if cal.get("acknowledged"):
            decision = "沿用 front matter 已留痕口径"
        else:
            decision = "按 --wishdate=%s 定案" % pref
        print("  确认含义   : 受理步仅 待受理→讨论中，不写 reviewDeliveryTime；"
              "确认后自动评审将%s并落库 %s" % (decision, chosen))
        print("  切换口径   : 评审步命令改加 --wishdate platform|md（A=md / B=platform）")


def _sync_md_after_submit(md_path, tool, out):
    """落库成功后回写 MD front matter（status / review_delivery_time / plan_month）"""
    try:
        cal = (out.get("caliber") or {})
        changed, details = review_caliber.sync_front_matter(
            md_path,
            status=STATUS_AFTER.get(tool),
            review_delivery_time=cal.get("chosen"),
            plan_month=cal.get("chosen_month") or cal.get("month"))
        print("\n== 本地 MD 同步（--sync-md）==")
        if not changed:
            print("  无需改动（front matter 已是目标值）")
        else:
            for k, v in details.items():
                print("  %-22s %s → %s"
                      % (k, v.get("old") or "（无）", v.get("new")))
        out["mdSync"] = details
        save_out(out, tool)
    except Exception as e:
        print("  [警告] 本地 MD 同步失败：%s" % str(e)[:200], file=sys.stderr)


def _do_submit(url, headers, tool, args, token, update, sid, request_id, submit_args, out, label,
               md_path=None, sync_md=False):
    """携带 prepared 令牌提交并写回 /tmp 结果。

    2026-12-15 优化 P2：抽出为独立函数，供 `--submit`（prepare+submit 一步）与
    `--submit-cached`（复用首轮令牌，跳过重复 prepare）共用，保证两条路径提交参数完全一致。
    """
    # 提交参数必须以服务端 prepare 回显的规范化 values 为准（枚举中文值已被改写为 UUID 码，
    # 直接回传原值会报 "Confirmed values changed"）；prepare 原 args 未含在 values 的字段兜底保留。
    base_args = dict(args)
    if submit_args and isinstance(submit_args.get("values"), dict):
        base_args = {**base_args, **submit_args["values"]}
        if submit_args.get("demandId"):
            base_args["demandId"] = submit_args["demandId"]
    submit_call = {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                   "params": {"name": tool, "arguments": {
                       **base_args, "confirmed": True, "confirmationToken": token,
                       "expectedUpdateTime": update, "requestId": request_id,
                       "_meta": {"sessionId": sid}}}}
    sid3, raw3 = post(url, headers, submit_call, sid)
    sresp = parse_sse(raw3)
    msg = extract_summary(sresp)
    err = ""
    if isinstance(sresp, dict) and sresp.get("error"):
        err = json.dumps(sresp["error"], ensure_ascii=False)[:2000]
    ok = not err
    print("\n== 提交结果（%s）==" % label)
    if ok:
        print("  SUCCESS：")
        print(msg[:1500])
        if tool == MINUTES_TOOL:
            _print_minutes_success_hint(out.get("args"))
    else:
        print("  ERROR:", err)
        print("  摘要:", msg[:1500])
    out["submitResult"] = "SUCCESS" if ok else "FAILED"
    out["submitSummary"] = msg[:1500]
    save_out(out, tool)
    _append_history({"phase": "submit", "tool": tool, "requestId": request_id,
                     "demandId": (out.get("args") or {}).get("demandId"),
                     "result": out["submitResult"], "label": label,
                     "md": md_path or out.get("md")})
    if ok and sync_md and (md_path or out.get("md")):
        _sync_md_after_submit(md_path or out.get("md"), tool, out)
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tool", help="MCP 工具名，如 create_story（--submit-cached 时可省略，从缓存读取）")
    ap.add_argument("--args", help="prepare 参数 JSON 字符串（不带 confirmed；--submit-cached 时可省略）")
    ap.add_argument("--submit", action="store_true",
                    help="prepare 成功后自动携带 confirmed=true 提交（--yes 语义，默认仅 prepare）")
    ap.add_argument("--submit-cached", dest="submit_cached", action="store_true",
                    help="复用首轮 prepare 落盘的令牌/requestId 直接提交，跳过重复 prepare（两段式确认后用，省 1 次往返）")
    ap.add_argument("--md", metavar="MD_PATH", default=None,
                    help="从 ba-to-dev 需求 MD 自动组参（需求号/title/纪要 HTML/isService/交付时间），"
                         "免写临时脚本；与 --args 并用时 --args 作为字段覆盖")
    ap.add_argument("--demandId", dest="demand_id", default=None,
                    help="配合 --md：显式指定需求编号（缺省从 MD front matter req_id 提取）")
    ap.add_argument("--wishdate", choices=("md", "platform"), default="md",
                    help="配合 --md：检4 口径偏好 md=按纪要预计上线日期（默认）/ platform=按平台 wishDate")
    ap.add_argument("--sync-md", dest="sync_md", action="store_true",
                    help="配合 --md：落库成功后把 status/plan_month/review_delivery_time 写回 front matter")
    a = ap.parse_args()

    url, headers = load_server()

    # --submit-cached：两段式确认后，直接复用 prepare 阶段落盘的全套参数提交，不再 prepare
    # （2026-12-15 优化 P2：原流程确认后再跑 --submit 会重新 prepare，多 1 次 HTTP 往返且
    #   requestId 变化；令牌/values/sessionId 在首轮已完整落盘，可直接复用）
    # 2026-12-15 P2 追加：带 --tool 时读按工具快照（受理+评审连跑时，两段令牌互不覆盖）
    if a.submit_cached:
        cache_path = (OUT_BY_TOOL % a.tool) if a.tool else OUT
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                cached = json.load(f)
            tool = cached["tool"]
            token = cached["confirmationToken"]
            update = cached.get("expectedUpdateTime")
            sid = cached.get("sessionId")
            request_id = cached["requestId"]
            submit_args = cached.get("serverSubmitArgs")
            cached_args = cached.get("args") or {}
            if not token or not request_id:
                raise ValueError("缓存缺 confirmationToken/requestId")
        except Exception as e:
            print("== --submit-cached 失败：无法复用缓存（%s: %s）=="
                  % (cache_path, str(e)[:200]), file=sys.stderr)
            print("   请回退 prepare-only → 用户确认 → --submit 流程（重新 prepare 一次）",
                  file=sys.stderr)
            sys.exit(2)
        print("== 复用首轮 prepare 令牌直接提交（跳过重复 prepare）==")
        print("  缓存文件   =", cache_path)
        print("  tool       =", tool)
        print("  requestId  =", request_id, "（复用首轮，服务端确认令牌未刷新）")
        print("  sessionId  =", sid)
        print_minutes_append_notice(tool, cached_args)
        _do_submit(url, headers, tool, cached_args, token, update, sid,
                   request_id, submit_args, cached, "--submit-cached",
                   md_path=cached.get("md"), sync_md=a.sync_md)
        return

    if not a.tool:
        ap.error("--tool 为必填（除非使用 --submit-cached）")
    tool = a.tool
    meta = {}
    if a.md:
        extra = json.loads(a.args) if a.args else None
        args, meta = build_args_from_md(a.md, tool, a.demand_id, a.wishdate, extra)
        print("== --md 自动组参（%s）==" % a.md)
        print("  demandId           =", args.get("demandId"))
        if "title" in args:
            print("  title              =", args.get("title"))
        if "isService" in args:
            print("  subdivisionType    =", args.get("subdivisionType"))
            print("  isService          =", args.get("isService"))
            print("  reviewDeliveryTime =", args.get("reviewDeliveryTime"))
        if "mettingSummary" in args:
            print("  mettingSummary     = %d 字符（含预计上线日期行）"
                  % len(args["mettingSummary"]))
        print_caliber(meta, tool=tool)
    elif not a.args:
        ap.error("--tool 需配合 --args 或 --md（除非使用 --submit-cached）")
    else:
        args = json.loads(a.args)

    # tools/call prepare（不带 confirmed）
    call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": a.tool, "arguments": args}}

    # 主路径：无状态 JWE 直连（2026-11-01 实测：initialize 响应无 Mcp-Session-Id、无 sessionId 字段，
    # 服务端无需握手，直接 tools/call 一次成功，省 2 次 HTTP 往返）；session 报错才 initialize 兜底
    sid2, raw2 = post(url, headers, call, None)
    resp = parse_sse(raw2)
    if _is_session_error(resp):
        sid = initialize_session(url, headers)
        sid2, raw2 = post(url, headers, call, sid)
        resp = parse_sse(raw2)
    if sid2:
        sid = sid2

    # 提取令牌字段
    token = update = None
    for p, v in find_fields(resp, ["confirmationtoken"]):
        token = v
        break
    for p, v in find_fields(resp, ["updatetime", "expectedupdatetime"]):
        update = v
        break
    if not token:
        print("== ERROR: 未提取到 confirmationToken ==", file=sys.stderr)
        print(json.dumps(resp, ensure_ascii=False, indent=2)[:3000], file=sys.stderr)
        sys.exit(1)

    # sessionId：优先 structuredContent（提交需 _meta.sessionId），fallback HTTP header 的 Mcp-Session-Id
    for p, v in find_fields(resp, ["sessionid"]):
        if v:
            sid = v
            break

    summary = extract_summary(resp)

    # requestId：优先取服务端 prepare 回显 mcpContinuation.submitArguments.requestId
    # （2026-10-21 实测：以服务端回显值提交一次成功；本地 UUID 仅服务端未回显时回退）
    submit_args = None
    for p, v in find_fields(resp, ["submitarguments"]):
        if isinstance(v, dict) and v.get("requestId"):
            submit_args = v
            break
    local_request_id = str(uuid.uuid4())
    server_request_id = (submit_args or {}).get("requestId")
    request_id = server_request_id or local_request_id

    out = {"tool": a.tool, "confirmationToken": token, "expectedUpdateTime": update,
           "sessionId": sid, "requestId": request_id, "localRequestId": local_request_id,
           "serverSubmitArgs": submit_args, "args": args}
    if meta:
        out["md"] = meta.get("md")
        out["caliber"] = meta.get("caliber")
    saved_path = save_out(out, a.tool)
    _append_history({"phase": "prepare", "tool": a.tool, "requestId": request_id,
                     "expectedUpdateTime": update,
                     "demandId": args.get("demandId"), "title": args.get("title"),
                     "md": out.get("md"),
                     "reviewDeliveryTime": args.get("reviewDeliveryTime")})

    print_minutes_append_notice(tool, args)
    print("== 确认摘要 ==")
    print(summary)
    print("\n== 提交参数（已保存到 %s）==" % saved_path)
    print("  按工具快照           =", OUT_BY_TOOL % a.tool)
    print("  confirmationToken    =", token)
    print("  expectedUpdateTime   =", update)
    print("  sessionId            =", sid)
    if server_request_id:
        print("  requestId (服务端)   =", server_request_id, "（提交以此为准）")
    else:
        print("  requestId (本地生成) =", local_request_id, "（服务端未回显 submitArguments，回退本地）")

    # --submit：prepare 后自动携带 confirmed=true 提交（--yes 语义，仅显式指定启用，默认仅 prepare）
    if a.submit:
        _do_submit(url, headers, tool, args, token, update, sid,
                   request_id, submit_args, out, "--submit",
                   md_path=out.get("md"), sync_md=a.sync_md)


if __name__ == "__main__":
    main()
