#!/usr/bin/env python3
"""极简 Skill 执行遥测与月度体检工具（零外部依赖）"""
import argparse
import datetime
import json
import os
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SKILLS_ROOT = os.path.dirname(BASE_DIR)
METRICS_FILE = os.path.join(BASE_DIR, "skill_metrics.jsonl")


def cmd_log(args):
    entry = {
        "ts": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "skill": args.skill.strip(),
        "sec": round(float(args.sec), 1),
        "ok": args.ok.lower() in ("1", "true", "yes", "y"),
        "retries": int(args.retries),
        "friction": (args.friction or "").strip(),
    }
    os.makedirs(BASE_DIR, exist_ok=True)
    with open(METRICS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"Logged metric: {entry}")


def list_active_skills():
    skills = []
    for d in sorted(os.listdir(SKILLS_ROOT)):
        p = os.path.join(SKILLS_ROOT, d)
        if os.path.isdir(p) and not d.startswith(".") and d not in ("_shared", "common"):
            if os.path.exists(os.path.join(p, "SKILL.md")):
                skills.append(d)
    return skills


def cmd_report(args):
    now = datetime.datetime.now()
    cutoff = now - datetime.timedelta(days=args.days)
    cutoff_60 = now - datetime.timedelta(days=60)

    records = []
    if os.path.exists(METRICS_FILE):
        with open(METRICS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    stats = defaultdict(lambda: {"count": 0, "total_sec": 0.0, "fails": 0, "retries": 0, "frictions": []})
    recent_60_used = set()

    for r in records:
        try:
            dt = datetime.datetime.strptime(r["ts"][:19], "%Y-%m-%dT%H:%M:%S")
        except Exception:
            continue
        sk = r.get("skill", "unknown")
        if dt >= cutoff_60:
            recent_60_used.add(sk)
        if dt >= cutoff:
            st = stats[sk]
            st["count"] += 1
            st["total_sec"] += float(r.get("sec", 0))
            if not r.get("ok", True):
                st["fails"] += 1
            st["retries"] += int(r.get("retries", 0))
            if r.get("friction"):
                st["frictions"].append(r["friction"])

    print(f"=== Skill 自我进化体检报告（近 {args.days} 天，共 {sum(v['count'] for v in stats.values())} 条记录） ===")
    if not stats:
        print("暂无遥测记录（可使用 `log_metric.py log --skill ... --sec ... --ok true` 开始积累）。")
    else:
        slowest = sorted(stats.items(), key=lambda kv: kv[1]["total_sec"] / max(kv[1]["count"], 1), reverse=True)[:5]
        print("\n[1] 平均耗时最慢 Top 5（优先脚本下沉/热缓存提速）:")
        for sk, st in slowest:
            avg = st["total_sec"] / st["count"]
            print(f"  - {sk}: avg={avg:.1f}s (runs={st['count']}, retries={st['retries']})")

        frictional = sorted(
            [(sk, st) for sk, st in stats.items() if st["fails"] > 0 or st["retries"] > 0 or st["frictions"]],
            key=lambda kv: (kv[1]["fails"] * 3 + len(kv[1]["frictions"]) * 2 + kv[1]["retries"]),
            reverse=True,
        )[:5]
        print("\n[2] 高摩擦/报错 Top 5（优先补门禁校验/修复降级）:")
        if not frictional:
            print("  - 无摩擦记录")
        for sk, st in frictional:
            sample = "; ".join(st["frictions"][-2:]) if st["frictions"] else "-"
            print(f"  - {sk}: fails={st['fails']}, retries={st['retries']}, friction_cnt={len(st['frictions'])} | 近期: {sample}")

    all_skills = list_active_skills()
    unused = [s for s in all_skills if s not in recent_60_used]
    print(f"\n[3] 活跃技能总数: {len(all_skills)} | 近 60 天未记录调用: {len(unused)} 个")
    if records and unused:
        print("  候选清单（可按需归档/合并）: " + ", ".join(unused[:15]) + (" ..." if len(unused) > 15 else ""))


def main():
    parser = argparse.ArgumentParser(description="Skill 遥测记录与进化体检")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_log = sub.add_parser("log", help="记录单次技能执行")
    p_log.add_argument("--skill", required=True)
    p_log.add_argument("--sec", type=float, default=0.0)
    p_log.add_argument("--ok", default="true")
    p_log.add_argument("--retries", type=int, default=0)
    p_log.add_argument("--friction", default="")
    p_log.set_defaults(func=cmd_log)

    p_rep = sub.add_parser("report", help="生成技能体检报告")
    p_rep.add_argument("--days", type=int, default=30)
    p_rep.set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
