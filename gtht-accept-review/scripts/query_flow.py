#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
query_flow.py —— query_requirement_flow 一键极速查询（gtht-accept-review 专用）

背景：执行写操作前必须查 flow 真实状态（状态感知幂等闸门）。旧做法是每次手写临时脚本、
易走代理超时（60s 挂起）。本脚本复用 kjptai_prepare.py 的「内置禁代理 + 无状态直连
（服务端 JWE 鉴权无需 initialize 握手，2026-11-01 实测）+ SSE 解析」基础设施，
一条命令完成查询，秒级返回。

用法：
  python query_flow.py --demandId R26xxxxxxx
      # 打印原始 MCP 响应（JSON，供调试）；退出码 0=成功
  python query_flow.py --demandId R26xxxxxxx --parse
      # 直接打印精炼摘要（等价 原始响应 | parse_flow.py，省 1 次管道往返）
  python query_flow.py --demandId R26xxxxxxx --out <文件>
      # 同时把原始响应 JSON 持久化到文件（供 parse_flow.py 复用/留痕）

退出码：0=查询+解析成功；1=响应含 error / isError / 未提取到 flow 内容
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kjptai_prepare import (load_server, post, initialize_session,
                            _is_session_error, parse_sse)

TOOL = "query_requirement_flow"


def _call_flow(url, headers, demand_id):
    """无状态直连 tools/call（服务端 JWE 鉴权无需握手，2026-11-01 实测）；session 报错才 initialize 兜底"""
    call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": TOOL, "arguments": {"demandId": demand_id}}}
    sid2, raw2 = post(url, headers, call, None)
    resp = parse_sse(raw2)
    if _is_session_error(resp):  # 兜底：重新 initialize 后带 session 重试
        sid = initialize_session(url, headers)
        sid2, raw2 = post(url, headers, call, sid)
        resp = parse_sse(raw2)
    return resp


def _check_error(resp):
    """有 error / isError 时打印并返回 True"""
    if isinstance(resp, dict) and resp.get("error"):
        print("== ERROR:", json.dumps(resp["error"], ensure_ascii=False)[:2000], file=sys.stderr)
        return True
    result = resp.get("result") if isinstance(resp, dict) else None
    if isinstance(result, dict) and result.get("isError"):
        print("== TOOL ERROR:", json.dumps(result, ensure_ascii=False)[:2000], file=sys.stderr)
        return True
    return False


def main():
    ap = argparse.ArgumentParser(description="query_requirement_flow 一键极速查询（内置禁代理 + 共享会话缓存）")
    ap.add_argument("--demandId", required=True, help="需求编号，如 R26xxxxxxx")
    ap.add_argument("--parse", action="store_true", help="直接打印精炼摘要（等价 原始响应 | parse_flow.py）")
    ap.add_argument("--out", help="可选：保存原始响应 JSON 到文件")
    ap.add_argument("--check-md", dest="check_md", metavar="MD_PATH",
                    help="可选：评审前四检+纪要一致性（内容漂移/时间/共同受理人/上线日期/纪要要素），见 md_preflight.py")
    ap.add_argument("--skip-diff", dest="skip_diff", action="store_true",
                    help="配合 --check-md：跳过检1 内容比对（省 1 次 query_requirement 请求）")
    ap.add_argument("--wishdate", choices=("md", "platform"), default="md",
                    help="配合 --check-md：检4 口径偏好 md=按纪要（默认）/ platform=按平台 wishDate")
    mg = ap.add_mutually_exclusive_group()
    mg.add_argument("--minutes-only", dest="minutes_only", action="store_true",
                    help="配合 --check-md：强制按「仅新增会议纪要」场景（检4 降级 ℹ️ 提示）")
    mg.add_argument("--full-review", dest="minutes_only", action="store_false",
                    help="配合 --check-md：强制按「完成评审」场景（检4 输出 A/B 两案）")
    ap.set_defaults(minutes_only=None)
    a = ap.parse_args()

    url, headers = load_server()
    resp = _call_flow(url, headers, a.demandId)
    if _check_error(resp):
        sys.exit(1)

    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(resp, f, ensure_ascii=False, indent=2)
        print(f"== 原始响应已保存到 {a.out} ==", file=sys.stderr)

    if a.parse:
        from parse_flow import _unwrap, extract_data, summarize
        text = json.dumps(resp, ensure_ascii=False)
        inner = _unwrap(text)
        data = extract_data(inner)
        if data is None:
            print("== ERROR: 未提取到 flow 内容（解析失败）==", file=sys.stderr)
            print(text[:2000], file=sys.stderr)
            sys.exit(1)
        summarize(data)

    if a.check_md:
        _run_preflight(a.check_md, a.demandId, url, headers, resp, a.skip_diff, a.wishdate,
                       minutes_only=a.minutes_only)

    if not a.parse and not a.check_md:
        print(json.dumps(resp, ensure_ascii=False, indent=2)[:5000])
    sys.exit(0)


RE_FRONTMETA_UPDATED = re.compile(r"^updated:\s*(\d{4}-\d{2}-\d{2})", re.M)


def _run_preflight(md_path, demand_id, url, headers, flow_resp, skip_diff=False,
                   wishdate="md", minutes_only=None):
    """Step 3.5 评审前四检+纪要一致性（2026-12-08 起由 md_preflight.py 承接，替代原单点时间比对）。

    ①内容漂移（权威，逐行 diff 平台 description vs 本地一/二章）
    ②时间漂移（参考）③共同受理人一致性 ④上线日期口径（md|platform）
    ⑤纪要要素一致性（2026-12-25 P2，机制落地与改造范围系统块）
    已查过的 flow 响应直接传入，不再重复请求。md_preflight 不可用时回退旧时间比对。
    """
    try:
        from md_preflight import run_checks
        from parse_flow import _unwrap, extract_data
        data = extract_data(_unwrap(json.dumps(flow_resp, ensure_ascii=False)))
    except Exception as e:
        print("  [提示] md_preflight 不可用或 flow 解析失败（%s），回退仅时间比对" % str(e)[:120],
              file=sys.stderr)
        _check_md_sync(flow_resp, md_path)
        return
    try:
        run_checks(md_path, demand_id, url=url, headers=headers,
                   skip_diff=skip_diff, flow_data=data, wishdate_pref=wishdate,
                   minutes_only=minutes_only)
    except Exception as e:
        print("  [提示] 四检异常（%s），回退仅时间比对" % str(e)[:160], file=sys.stderr)
        _check_md_sync(flow_resp, md_path)


def _check_md_sync(resp, md_path):
    """Step 3.5a 同步检测的自动化落地：对比平台 updateTime 与本地 MD updated。

    平台 updateTime 从 flow 响应 requirement/demand.updateTime 提取；
    本地 updated 从 MD front matter 提取。若平台更新晚于本地（平台有 V.n 新版本、
    本地未刷新），提示用户先跑 /ba-to-dev --force 再评审；否则提示一致无需刷新。
    只输出提示，不阻塞（返回码不变）。
    """
    import re as _re
    def _walk(o):
        """递归找 requirement / demand 下的 updateTime（首选），否则任意 updateTime"""
        if isinstance(o, dict):
            for k in ("requirement", "demand"):
                if isinstance(o.get(k), dict) and o[k].get("updateTime"):
                    return o[k]["updateTime"]
            for k, v in o.items():
                if k == "updateTime" and isinstance(v, str) and v:
                    return v
                r = _walk(v)
                if r:
                    return r
        elif isinstance(o, list):
            for it in o:
                r = _walk(it)
                if r:
                    return r
        return None

    platform_ut = _walk(resp)
    local_upd = None
    try:
        txt = Path(md_path).read_text(encoding="utf-8")
        m = _re.search(RE_FRONTMETA_UPDATED, txt)
        if m:
            local_upd = m.group(1)
    except OSError:
        pass

    print("== Step 3.5a 平台↔本地 MD 同步检测 ==", file=sys.stderr)
    print(f"  平台 updateTime : {platform_ut or '（未提取到）'}", file=sys.stderr)
    print(f"  本地 MD updated : {local_upd or '（未读取到 front matter updated）'}  [{md_path}]", file=sys.stderr)

    if not platform_ut or not local_upd:
        print("  [提示] 无法完整比对，请人工核对后再评审", file=sys.stderr)
        return
    try:
        from datetime import datetime
        pt = datetime.fromisoformat(platform_ut)
        lt = datetime.fromisoformat(local_upd)
    except Exception:
        print("  [提示] 时间格式解析失败，请人工核对", file=sys.stderr)
        return
    if pt > lt:
        print("  ⚠️  平台有更新（晚于本地 MD updated），建议先运行 ", file=sys.stderr)
        print(f"     /ba-to-dev {md_path and '[需求号]'} --force 刷新后再评审，勿基于过期文档构造纪要", file=sys.stderr)
        return
    print("  ✅ 一致/本地更新，无漂移，可按当前 MD 评审", file=sys.stderr)


if __name__ == "__main__":
    main()
