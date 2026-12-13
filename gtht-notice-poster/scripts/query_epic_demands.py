#!/usr/bin/env python3
"""按史诗编号查询科技平台该史诗下的全部需求（只读，不修改任何平台数据）。

双路径取并集：
  1. 史诗管理 API listAllByExamples → 史诗内部 ID → demand-service/demandsub/list
     （覆盖当前用户可见的史诗，含不在交易结算大宽表内的需求）
  2. 大宽表 getSheetContent 快照扫描 epicCode / epicConcat
     （覆盖交易结算核心系统需求集合；部分历史史诗在史诗管理接口不可见）

用法：
  /Users/wujin/.workbuddy/binaries/python/envs/default/bin/python \\
    /Users/wujin/.workbuddy/skills/gtht-notice-poster/scripts/query_epic_demands.py \\
    PG202204-0243 [--fresh] [--json]

特性：
  - 编号容错：G202204-0243 → PG202204-0243；E 开头的史诗内部编号原样支持。
  - 登录态按 mtime 倒序逐个尝试（最新优先），避免旧 session 静默覆盖有效 token。
  - 统一缓存目录 ~/.cache/gtht/sheet_rows_cache.pkl，并兼容复用其他技能最新热缓存；
    在线刷新失败时自动降级复用旧缓存并在口径中标注。
  - 所有 HTTP 请求强制直连（trust_env=False），规避 macOS 系统代理对 fintech.gtht.com.cn 的 502。
"""

import argparse
import glob
import json
import os
import pickle
import re
import sys
import time

try:
    import requests
except ImportError:
    sys.exit("[ERROR] 缺少 requests，请使用内置 venv Python："
             "/Users/wujin/.workbuddy/binaries/python/envs/default/bin/python")

BASE = "https://fintech.gtht.com.cn"
EPIC_LIST_URL = (BASE + "/api/multi-project-collaboration-service/"
                 "kjptProjectCollaborationEpic/listAllByExamples")
DEMAND_LIST_URL = BASE + "/api/demand-service/demandsub/list"
SHEET_URL = (BASE + "/api/table-service/table/row/getSheetContent"
             "?sheetId=1597051509256884224")
DETAIL_URL = (BASE + "/kjpt/DemandManage/details?demandId={}"
              "&templateId=8888&flag=1")

SHARED_CACHE_DIR = os.path.expanduser("~/.cache/gtht")
CACHE_FILE = os.path.join(SHARED_CACHE_DIR, "sheet_rows_cache.pkl")
CACHE_SCAN_PATTERNS = [
    CACHE_FILE,
    os.path.expanduser("~/.workbuddy/skills/*/scripts/.sheet_rows_cache*.pkl"),
    os.path.expanduser("~/.workbuddy/skills/*/.sheet_rows_cache*.pkl"),
]
CACHE_TTL = 86400  # 24 小时；--fresh 强制在线刷新

SESSION_CANDIDATES = [
    os.path.expanduser("~/.workbuddy/skills/*/scripts/.fintech_session.json"),
    os.path.expanduser("~/.workbuddy/skills/*/.fintech_session.json"),
]


class AuthError(ValueError):
    """鉴权失败或登录态过期，触发切换下一个候选 session。"""


def normalize_epic(epic):
    """G202204-0243 → PG202204-0243；其余大写保留。"""
    epic = (epic or "").strip().upper()
    if epic.startswith("G20") and not epic.startswith("PG"):
        epic = "P" + epic
    return epic


def direct_session():
    s = requests.Session()
    s.trust_env = False
    return s


def _parse_storage_state(path):
    """从单个 Playwright storage_state 中独立解析 cookies 与 GTJA_TOKEN。"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cookies = {}
    token = None
    for c in data.get("cookies", []):
        if c.get("domain") in ("fintech.gtht.com.cn", ".gtht.com.cn"):
            cookies[c["name"]] = c["value"]
    for origin in data.get("origins", []):
        if origin.get("origin") == BASE:
            for item in origin.get("localStorage", []):
                if item.get("name") == "GTJA_TOKEN" and item.get("value"):
                    token = item["value"]
                    break
    return cookies, token


def load_credential_candidates(explicit_session=None):
    """按 mtime 倒序返回所有可用登录态候选列表：[(cookies, token, path), ...]。"""
    if explicit_session:
        paths = [explicit_session] if os.path.exists(explicit_session) else []
    else:
        found = set()
        for pattern in SESSION_CANDIDATES:
            for p in glob.glob(pattern):
                if os.path.isfile(p):
                    found.add(p)
        paths = sorted(found, key=lambda p: os.path.getmtime(p), reverse=True)

    candidates = []
    seen_tokens = set()
    for path in paths:
        try:
            cookies, token = _parse_storage_state(path)
        except Exception:
            continue
        if not token and not cookies:
            continue
        sig = (token or "", tuple(sorted(cookies.items())))
        if sig in seen_tokens:
            continue
        seen_tokens.add(sig)
        candidates.append((cookies, token, path))
    # 优先使用含 GTJA_TOKEN 的登录态，同级别保持 mtime 倒序（最新优先）
    candidates.sort(key=lambda item: (1 if item[1] else 0), reverse=True)
    return candidates


def make_headers(token):
    headers = {"accept": "application/json", "content-type": "application/json"}
    if token:
        headers["token"] = token
    return headers


def _check_auth_response(r, label):
    if r.status_code in (401, 403):
        raise AuthError(f"{label} 鉴权失败 HTTP {r.status_code}")
    if r.status_code != 200:
        raise ValueError(f"{label} HTTP {r.status_code}")
    payload = r.json()
    code = payload.get("code")
    msg = str(payload.get("msg") or "")
    if code in (401, 403) or any(k in msg.lower() for k in ("token", "未登录", "登录失效", "unauthorized", "鉴权")):
        raise AuthError(f"{label} 登录态失效：{msg or code}")
    if code not in (200, 0, None):
        raise ValueError(f"{label} API 错误：{msg or code}")
    return payload


def find_epic_record(epic, session, cookies, headers):
    """精确匹配史诗 code；先按完整编号搜，再按前缀分页兜底。"""
    def search(keyword, size, current=1):
        r = session.post(EPIC_LIST_URL, cookies=cookies, headers=headers,
                         json={"current": current, "size": size,
                               "searchKeyWords": keyword}, timeout=60)
        payload = _check_auth_response(r, "史诗列表")
        return payload.get("data", {}).get("records", []) or []

    records = search(epic, 50)
    hit = next((r for r in records
                if str(r.get("code", "")).upper() == epic
                or str(r.get("id", "")) == epic), None)
    if hit:
        return hit
    prefix = epic.split("-")[0]
    for page in range(1, 6):
        records = search(prefix, 200, current=page)
        hit = next((r for r in records
                    if str(r.get("code", "")).upper() == epic
                    or str(r.get("id", "")) == epic), None)
        if hit or len(records) < 200:
            return hit
    return None


def api_demands(epic, session, cookies, headers):
    """路径 1：史诗管理 API → demandsub/list。"""
    record = find_epic_record(epic, session, cookies, headers)
    if not record:
        return None
    internal_id = record.get("id")
    demands, page = [], 1
    while True:
        r = session.post(DEMAND_LIST_URL, cookies=cookies, headers=headers,
                         json={"currentPage": page, "pageSize": 500,
                               "epicIds": internal_id, "companyId": "comp01"},
                         timeout=60)
        payload = _check_auth_response(r, "需求列表")
        data = payload.get("data", {}) or {}
        records = data.get("records", []) or []
        for rec in records:
            did = str(rec.get("demandId") or "").strip()
            if not did:
                continue
            demands.append({
                "id": did,
                "title": rec.get("summary") or "",
                "status": (rec.get("demandStatusName") or rec.get("statusName")
                           or rec.get("demandStatus") or ""),
                "priority": rec.get("priority") or "",
                "createTime": rec.get("createTime") or "",
                "dueDate": rec.get("esDuedate") or "",
                "systems": [],
                "link": DETAIL_URL.format(did),
                "sources": ["史诗接口"],
            })
        total = int(data.get("total") or len(records))
        if len(demands) >= total or not records:
            break
        page += 1
    return {
        "code": record.get("code") or epic,
        "name": record.get("name") or record.get("epicName") or "",
        "internalId": internal_id,
        "declaredCount": record.get("demandAllCount"),
        "demands": demands,
    }


def pick_cache():
    found = []
    for pattern in CACHE_SCAN_PATTERNS:
        for p in glob.glob(pattern):
            if os.path.isfile(p):
                found.append(p)
    if not found:
        return None
    return max(found, key=os.path.getmtime)


def _read_cache(cache_path):
    with open(cache_path, "rb") as f:
        return pickle.load(f)


def load_bigtable_rows(session, candidates, fresh=False):
    """路径 2：大宽表快照（24h TTL）；--fresh 在线拉取并落共享缓存；失败时降级复用旧缓存。"""
    cache = pick_cache()
    cache_age = (time.time() - os.path.getmtime(cache)) if cache else None
    if cache and not fresh and cache_age <= CACHE_TTL:
        rows = _read_cache(cache)
        print("[缓存] 复用大宽表快照 %d 行（%s，%d 秒前；--fresh 可刷新）"
              % (len(rows), cache, int(cache_age)),
              file=sys.stderr)
        return rows, "缓存"

    if cache and not fresh:
        print("[缓存] 快照已过期（%d 天前），尝试在线拉取..." % (int(cache_age) // 86400),
              file=sys.stderr)

    last_err = None
    for cookies, token, path in candidates:
        hdr = make_headers(token)
        hdr["User-Agent"] = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                             "AppleWebKit/537.36")
        hdr["Referer"] = BASE + "/kjpt/OnlineGrid?tableId=1597051499572236288"
        try:
            r = session.get(SHEET_URL, cookies=cookies, headers=hdr, timeout=180)
            payload = _check_auth_response(r, "大宽表")
            rows = payload.get("data", {}).get("data", []) or []
            try:
                os.makedirs(SHARED_CACHE_DIR, exist_ok=True)
                with open(CACHE_FILE, "wb") as f:
                    pickle.dump(rows, f)
                print("[缓存] 大宽表快照已落盘 %d 行 → %s" % (len(rows), CACHE_FILE),
                      file=sys.stderr)
            except Exception as exc:
                print("[WARN] 快照落盘失败（不影响查询）：%s" % exc, file=sys.stderr)
            return rows, "在线"
        except AuthError as exc:
            last_err = exc
            print("[WARN] 登录态 %s 鉴权失败，尝试下一候选：%s" % (os.path.basename(path), exc),
                  file=sys.stderr)
            continue
        except Exception as exc:
            last_err = exc
            break

    if cache:
        days = max(1, int(cache_age) // 86400) if cache_age else 0
        print("[WARN] 在线刷新失败（%s），已降级复用 %d 天前旧缓存：%s"
              % (last_err, days, cache), file=sys.stderr)
        return _read_cache(cache), f"旧缓存降级({days}天前)"

    raise ValueError(f"大宽表在线拉取失败且无本地缓存：{last_err}")


def bigtable_demands(epic, session, candidates, fresh=False):
    rows, cache_kind = load_bigtable_rows(session, candidates, fresh)
    epic_boundary_re = re.compile(r"(?<![A-Z0-9-])" + re.escape(epic) + r"(?![A-Z0-9-])")
    grouped, epic_names = {}, set()
    for row in rows:
        code = str(row.get("epicCode") or "").strip().upper()
        concat = str(row.get("epicConcat") or "").strip()
        if code != epic and not epic_boundary_re.search(concat.upper()):
            continue
        did = str(row.get("demandId") or "").strip()
        if not did:
            continue
        name = str(row.get("epicName") or "").strip()
        if name:
            epic_names.add(name)
        item = grouped.setdefault(did, {
            "id": did,
            "title": row.get("demandName") or concat.split("+", 1)[-1],
            "status": row.get("demandStatus") or "",
            "priority": row.get("demandPriority") or "",
            "createTime": row.get("demandCreateTime") or "",
            "dueDate": row.get("demandEsDuedate") or "",
            "systems": set(),
            "link": row.get("demandLink") or DETAIL_URL.format(did),
            "sources": ["大宽表"],
        })
        system = str(row.get("storySystemName") or "").strip()
        if system:
            item["systems"].add(system)
    for item in grouped.values():
        item["systems"] = sorted(item["systems"])
    return {
        "code": epic,
        "name": " / ".join(sorted(epic_names)),
        "internalId": None,
        "demands": list(grouped.values()),
        "cacheKind": cache_kind,
        "rowCount": len(rows),
    }


def merge(api_result, table_result, epic):
    demands, epic_name, notes = {}, "", []
    for result, label in ((api_result, "史诗接口"), (table_result, "大宽表")):
        if not result:
            continue
        epic_name = epic_name or result.get("name") or ""
        for item in result.get("demands", []):
            did = item["id"]
            if did in demands:
                cur = demands[did]
                for key in ("title", "status", "priority", "createTime", "dueDate"):
                    if not cur.get(key) and item.get(key):
                        cur[key] = item[key]
                cur["systems"] = sorted(set(cur.get("systems") or []) |
                                        set(item.get("systems") or []))
                cur["sources"].append(label)
            else:
                demands[did] = dict(item)
                demands[did]["sources"] = [label]
    if api_result and api_result.get("internalId"):
        notes.append("史诗内部 ID：%s" % api_result["internalId"])
    if table_result:
        notes.append("大宽表%s扫描 %d 行" % (table_result.get("cacheKind", ""),
                                        table_result.get("rowCount", 0)))
    if api_result and api_result.get("declaredCount"):
        notes.append("平台史诗登记需求数：%s" % api_result["declaredCount"])
    if api_result and table_result:
        api_ids = {d["id"] for d in api_result["demands"]}
        table_ids = {d["id"] for d in table_result["demands"]}
        if api_ids != table_ids:
            notes.append("两路径差异：仅史诗接口 %d 条、仅大宽表 %d 条"
                         "（后者多为终止/历史记录，状态列已标注）"
                         % (len(api_ids - table_ids), len(table_ids - api_ids)))
    ordered = sorted(demands.values(), key=lambda x: x["id"])
    return {
        "epic": epic,
        "epicName": epic_name,
        "total": len(ordered),
        "notes": notes,
        "demands": ordered,
    }


def render_markdown(result):
    lines = ["# 史诗 %s 下辖需求（%d 个）" % (result["epic"], result["total"]), ""]
    if result["epicName"]:
        lines += ["- **史诗名称**：%s" % result["epicName"]]
    if result["notes"]:
        lines += ["- **数据口径**：%s" % "；".join(result["notes"])]
    lines += ["", "| 需求编号 | 需求标题 | 状态 | 涉及系统 |",
              "| :--- | :--- | :--- | :--- |"]
    for d in result["demands"]:
        title = str(d.get("title") or "").replace("|", "\\|")
        systems = "、".join(d.get("systems") or []) or "—"
        status = d.get("status") or "—"
        lines.append("| [%s](%s) | %s | %s | %s |"
                     % (d["id"], d.get("link") or DETAIL_URL.format(d["id"]),
                        title, status, systems))
    if not result["demands"]:
        lines.append("| — | 未查询到关联需求 | — | — |")
    lines += ["", "> 如需按评审纪要做长图，请逐个需求号调用 "
              "`query_requirement(demandId=...)` 取 `reviewMinutes`。"]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="按史诗编号查询下辖需求（只读）")
    parser.add_argument("epic", help="史诗编号，如 PG202204-0243 / G202204-0243 / E2603040001")
    parser.add_argument("--fresh", action="store_true", help="强制在线刷新大宽表快照")
    parser.add_argument("--json", action="store_true", help="输出 JSON 而非 Markdown")
    parser.add_argument("--session", help="指定 Playwright storage_state 文件路径")
    args = parser.parse_args()

    epic = normalize_epic(args.epic)
    candidates = load_credential_candidates(args.session)
    if not candidates and not pick_cache():
        sys.exit("[ERROR] 未找到科技平台登录态且无本地大宽表缓存。请先运行任一需登录技能生成 "
                 ".fintech_session.json，或用 --session 指定 storage_state。")

    if candidates:
        c0, t0, p0 = candidates[0]
        print("[INFO] 发现 %d 份登录态，优先使用最新：%s（cookie %d 项，token %s）"
              % (len(candidates), p0, len(c0), "有" if t0 else "无"),
              file=sys.stderr)
    else:
        print("[WARN] 未找到登录态，将仅尝试复用本地大宽表缓存。", file=sys.stderr)

    session = direct_session()
    api_result = table_result = None

    for cookies, token, path in candidates:
        try:
            api_result = api_demands(epic, session, cookies, make_headers(token))
            if api_result:
                print("[API] 史诗接口命中：%s（%d 需求）"
                      % (api_result.get("name"), len(api_result["demands"])),
                      file=sys.stderr)
            break
        except AuthError as exc:
            print("[WARN] 史诗接口鉴权失败（%s），尝试下一登录态：%s"
                  % (os.path.basename(path), exc), file=sys.stderr)
            continue
        except Exception as exc:
            print("[WARN] 史诗接口路径失败：%s" % exc, file=sys.stderr)
            break

    try:
        table_result = bigtable_demands(epic, session, candidates, args.fresh)
        print("[API] 大宽表命中：%s（%d 需求）"
              % (table_result.get("name") or epic, len(table_result["demands"])),
              file=sys.stderr)
    except Exception as exc:
        print("[WARN] 大宽表路径失败：%s" % exc, file=sys.stderr)

    result = merge(api_result, table_result, epic)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(result))
    if not result["total"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
