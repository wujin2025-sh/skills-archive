# -*- coding: utf-8 -*-
"""个人驾驶舱「受理需求」取数：按季度 / 全年统计本人受理需求数与月份分布。

数据源：fintech.gtht.com.cn 个人驾驶舱 MyCockpit → tab=accepted
  - 总览卡：GET /api/boost-ai-service/myCockpit/overview?staffId=<id> → data.stats.accepted
  - 明细表：GET /api/boost-ai-service/myCockpit/accepted-demands?staffId=<id>&year=<y>[&quarter=<1-4>]
口径：本人受理（含共同受理）、不区分需求状态、按需求受理时间 receive_time 统计、仅当年数据。
      quarter 省略 / 0 = 全年；1~4 = 对应季度。返回 data.data 为需求明细数组，长度即受理数。

用法：
  python fetch_accepted_count.py --year 2026                 # Q1/Q2/Q3/Q4/全年 全量统计
  python fetch_accepted_count.py --year 2026 --quarter 4     # 只统计 Q4
  python fetch_accepted_count.py --year 2026 --quarter 0     # 全年（0 = 全年）
  python fetch_accepted_count.py --year 2026 --out docs/     # 写出 JSON

⚠️ 会话文件 .fintech_session.json 需含 fintech.gtht.com.cn 的 GTJA_TOKEN（localStorage）。
   会话过期时先用浏览器登录科技平台并重新导出 storage_state。
"""
import os
import re
import json
import argparse
import collections
import datetime

SESSION = "/Volumes/Macintosh HD_Data/WorkBuddy/需求管理/.fintech_session.json"
BASE = "https://fintech.gtht.com.cn/api/boost-ai-service/myCockpit"
REFERER = "https://fintech.gtht.com.cn/kjpt/boostAiManage/MyCockpit?tab=accepted"


def load_token_staff(session=SESSION):
    d = json.load(open(session, encoding="utf-8"))
    token = next((x["value"] for o in d.get("origins", [])
                  for x in o.get("localStorage", []) if x["name"] == "GTJA_TOKEN"), None)
    staff = None
    # 从 LoginLimis_CurrentUser / userInfo 里取 oaCode/userId
    for o in d.get("origins", []):
        for x in o.get("localStorage", []):
            if x["name"] in ("LoginLimis_CurrentUser", "userInfo"):
                try:
                    u = json.loads(x["value"])
                    staff = u.get("oaCode") or u.get("userId") or u.get("user_id")
                except Exception:
                    pass
    if not token:
        raise RuntimeError("会话缺少 GTJA_TOKEN（localStorage），请重新导出 storage_state")
    return token, staff


def fetch_rows(year, quarter, staff, token):
    import requests
    h = {"token": token, "User-Agent": "Mozilla/5.0",
         "Referer": REFERER, "accept": "application/json"}
    q = "?staffId=%s&year=%d" % (staff, year)
    if quarter not in (None, 0, "0", "", "全年"):
        q += "&quarter=%d" % int(quarter)
    r = requests.get(BASE + "/accepted-demands" + q, headers=h, timeout=60)
    j = r.json()
    if j.get("code") != 200:
        raise RuntimeError("接口返回 code=%s msg=%s" % (j.get("code"), j.get("msg")))
    return j["data"]["data"], j["data"].get("updated_at")


def stats(rows):
    by_month = collections.Counter(str(x.get("receive_time") or "")[:7] for x in rows)
    by_status = collections.Counter(str(x.get("status") or "(空)") for x in rows)
    return {
        "count": len(rows),
        "by_month": dict(sorted(by_month.items())),
        "by_status": dict(by_status.most_common()),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=datetime.date.today().year)
    ap.add_argument("--quarter", default=None, help="1-4，省略或 0 = 全年；all 则遍历 Q1-Q4+全年")
    ap.add_argument("--staff", default=None)
    ap.add_argument("--out", default=None, help="JSON 输出目录（可选）")
    args = ap.parse_args()

    token, staff = load_token_staff()
    staff = args.staff or staff
    if not staff:
        raise RuntimeError("未能从会话解析 staffId，请用 --staff 指定")

    result = {"year": args.year, "staff": staff,
              "generated_at": datetime.datetime.now().isoformat(timespec="seconds")}
    if args.quarter == "all":
        result["quarters"] = {}
        for q in (1, 2, 3, 4):
            rows, upd = fetch_rows(args.year, q, staff, token)
            result["quarters"]["Q%d" % q] = dict(stats(rows), updated_at=upd)
        rows, upd = fetch_rows(args.year, 0, staff, token)
        result["year_total"] = dict(stats(rows), updated_at=upd)
        s = sum(result["quarters"]["Q%d" % q]["count"] for q in (1, 2, 3, 4))
        result["check"] = "Q1+Q2+Q3+Q4=%d vs 全年=%d → %s" % (
            s, result["year_total"]["count"],
            "OK" if s == result["year_total"]["count"] else "不一致")
        for k in ("Q1", "Q2", "Q3", "Q4"):
            print("%s: %d 条 | %s" % (k, result["quarters"][k]["count"], result["quarters"][k]["by_month"]))
        yt = result["year_total"]
        print("全年: %d 条 | %s" % (yt["count"], yt["by_month"]))
        print("校验:", result["check"])
    else:
        rows, upd = fetch_rows(args.year, args.quarter, staff, token)
        label = "全年" if args.quarter in (None, 0, "0") else "Q%s" % args.quarter
        result.update({"label": label, "updated_at": upd, **stats(rows)})
        print("%s %s 受理需求: %d 条" % (args.year, label, result["count"]))
        print("月份分布:", result["by_month"])
        print("状态分布:", result["by_status"])

    if args.out:
        os.makedirs(args.out, exist_ok=True)
        p = os.path.join(args.out, "accepted_%d%s.json" % (
            args.year, "_all" if args.quarter == "all" else ("_Q%s" % args.quarter if args.quarter else "_year")))
        json.dump(result, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("已写出:", p)


if __name__ == "__main__":
    main()
