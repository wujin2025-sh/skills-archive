#!/usr/bin/env python3
"""ba-to-dev 回归测试（2026-12-27 新增）。

用途：validate_ba_md.py / fast_prefetch.py 每次改规则后跑一遍，防新规则误伤或旧规则失效。
运行：python3 ~/.workbuddy/skills/ba-to-dev/tests/run_tests.py   （exit 0 = 全部通过）

设计：
  * 只依赖标准库，不需要 pytest；
  * 基准样本 fixtures/*.md 为合成文档（非真实需求、无外链），必须「全部通过」；
  * 负例由基准样本在临时目录内做最小突变生成，断言「指定规则命中 / 未命中」；
  * 不读写 Obsidian vault，不联网。
"""
import datetime
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import validate_ba_md as V  # noqa: E402
import fast_prefetch as F  # noqa: E402

GOOD = HERE / "fixtures" / "20261227-R2612270001-测试需求校验规则.md"
BASE_TEXT = GOOD.read_text(encoding="utf-8")

RESULTS = []


def run(text, name=GOOD.name):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / name
        p.write_text(text, encoding="utf-8")
        return V.check_file(str(p))


def rules(probs, level=None):
    return {r for r, lv, _ in probs if level is None or lv == level}


def case(title, cond, detail=""):
    RESULTS.append((title, bool(cond), detail))


def mutate(old, new, text=BASE_TEXT):
    assert old in text, f"突变锚点不存在: {old!r}"
    return text.replace(old, new, 1)


# ---------------------------------------------------------------- validate 基准
p = run(BASE_TEXT)
case("基准样本全部通过", not p, p)

# R1b 文件名需求号 ↔ req_id
p = run(BASE_TEXT, "20261227-R2612270002-测试需求校验规则.md")
case("R1b 文件名与 req_id 不一致 → 命中", "R1b" in rules(p), p)

# R3 互斥
p = run(mutate("   无；依据：改造范围单一，无外围配合系统。", "   (1) 集中交易系统：\n    配合验证。"))
case("R3 第8项含改造范围内系统 → 命中互斥", any("互斥" in d for _, _, d in p), p)

# R10 缺章节
p = run(BASE_TEXT.split("#### **相关链接**")[0])
case("R10 缺「相关链接」→ 命中", "R10" in rules(p, "P0"), p)

# R13 首行状态词
p = run(mutate("2026年12月27日经吴进与", "待评审（以实际为准）2026年12月27日经吴进与"))
case("R13 首行含待评审 → 命中", "R13" in rules(p, "P0"), p)

# R14 集中营运系统
p = run(mutate("2. **改造范围**：\n   集中交易系统", "2. **改造范围**：\n   集中交易系统, 集中营运系统"))
case("R14 第2项列集中营运系统 → 命中", "R14" in rules(p, "P0"), p)
t = mutate("2. **改造范围**：\n   集中交易系统", "2. **改造范围**：\n   集中交易系统, 集中营运系统")
t = mutate("1. **需求补充说明**：\n   无", "1. **需求补充说明**：\n   用户明确要求本需求一并承接集中营运系统界面改造。", t)
p = run(t)
case("R14 第1项写明一并承接 → 豁免", "R14" not in rules(p), p)
t = mutate("2. **改造范围**：\n   集中交易系统", "2. **改造范围**：\n   集中交易系统, 集中营运系统")
t = t.replace("created: 2026-12-27", "created: 2026-11-01")
p = run(t)
case("R14 存量文档（created 早于生效日）→ 不追溯", "R14" not in rules(p), p)

# R15 括号域
for dom in ("低延时交易系统(两融创新域)", "低延时交易系统（大集中-信创域2）", "低延时交易系统(虚拟)"):
    p = run(mutate("     ① 新增某某校验。", f"     ① 新增某某校验，同步{dom}。"))
    case(f"R15 评审纪要出现「{dom}」→ 命中", "R15" in rules(p, "P0"), p)
p = run(mutate("     ① 新增某某校验。", "     ① 新增某某校验，同步低延时交易系统（KGBP）。"))
case("R15 KGBP 括注 → 合法", "R15" not in rules(p), p)
p = run(mutate("新增校验在委托入口生效。", "新增校验在委托入口生效，fwzl 返回所属系统为低延时交易系统(虚拟)。"))
case("R15 三章证据引用括号域 → 不在评审纪要范围", "R15" not in rules(p), p)

# R16 「无」须留依据
p = run(mutate("   无；依据：仅后台校验改造，无界面变化。", "   无"))
case("R16 第4项只写「无」→ 命中", "R16" in rules(p), p)
p = run(mutate("   无；依据：改造范围单一，无外围配合系统。", "   无。"))
case("R16 第8项只写「无。」→ 命中", "R16" in rules(p), p)

# R17 四向映射表
t = mutate("2. **改造范围**：\n   集中交易系统", "2. **改造范围**：\n   集中交易系统, 集中清算系统")
t = mutate("     ① 新增某某校验。", "     ① 新增某某校验。\n   (2) 集中清算系统：\n     ① 新增某某清算处理。", t)
p = run(t)
case("R17 两系统无四向映射表 → 命中", "R17" in rules(p), p)
t2 = mutate("##### （一）核心业务逻辑", "**4. 改造点与溯源映射清单（四向映射，锚点⑤）**：\n\n##### （一）核心业务逻辑", t)
p = run(t2)
case("R17 含四向映射表 → 通过", "R17" not in rules(p), p)

# ---------------------------------------------------------------- fast_prefetch 信号提取
y = datetime.date.today().year
txt = (f"受理人 吴进-125360 李四-108812 功能号 121335 7300780 20000 日期 {y + 1}01 {y}12 "
       "文件 T13 L28 A37 Q49 C25 S24 P32 关联 R2612110086")
fc, fl, rr, _, _ = F.extract_signals(txt, "关于测试需求", "R2612270001")
case("信号：保留真实功能号与 5 位菜单码", {"121335", "7300780", "20000"} <= set(fc), fc)
case("信号：过滤工号与跨年日期片段", not ({"125360", "108812", f"{y + 1}01", f"{y}12"} & set(fc)), fc)
case("信号：文件编号含 T/L 前缀", {"T13", "L28", "A37", "Q49", "C25", "S24", "P32"} <= set(fl), fl)
case("信号：关联需求号", rr == ["R2612110086"], rr)

# ---------------------------------------------------------------- fast_prefetch 本地 L3 正主/引用方
tmp = Path(tempfile.mkdtemp())
orig_dir = F.DEMAND_DIR
try:
    F.DEMAND_DIR = tmp
    (tmp / "20261201-R2612010001-甲需求.md").write_text("---\nreq_id: R2612010001\n---\n关联需求 R2612019999\n", encoding="utf-8")
    (tmp / "20261202-无号隐身文档.md").write_text("# 隐身\n正文提到 R2612018888\n", encoding="utf-8")
    (tmp / "20261203-R2612010003-丙需求.md").write_text("# 丙\n也提到 R2612018888\n", encoding="utf-8")
    path, tier, _, refs = F.search_local_demand("R2612019999")
    case("L3 仅被他文引用 → 未命中 + 列引用方", path is None and tier.startswith("miss") and len(refs) == 1, (path, tier, refs))
    path, tier, _, refs = F.search_local_demand("R2612018888")
    case("L3 无号文档 → 疑似正主，他号文档记为引用方",
         path is not None and path.name.startswith("20261202") and tier.startswith("L3") and len(refs) == 1, (path, tier, refs))
    path, tier, _, _ = F.search_local_demand("R2612010001")
    case("L1 文件名命中", tier.startswith("L1"), tier)
finally:
    F.DEMAND_DIR = orig_dir
    shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- extract_demand 退出码与覆盖护栏（离线 --req）
import json as _json  # noqa: E402
import subprocess  # noqa: E402

EXTRACT = SCRIPTS / "extract_demand.py"


def extract(data, out, *extra):
    d = Path(tempfile.mkdtemp())
    req = d / "req.json"
    req.write_text(_json.dumps({"data": data}, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([sys.executable, str(EXTRACT), "R2612270001", "--req", str(req), "--out", str(out), *extra],
                       capture_output=True, text=True, timeout=30)
    shutil.rmtree(d, ignore_errors=True)
    return r.returncode, r.stdout + r.stderr


wd = Path(tempfile.mkdtemp())
try:
    detail = {"demandId": "R2612270001", "summary": "测试需求校验规则"}
    full = {"markdown": "### 描述\n<p>一、需求背景</p><p>背景正文。</p><p>二、需求内容</p><p>内容正文。</p>\n", "detail": detail}
    out = wd / "skel.md"
    rc, log = extract(full, out)
    case("extract：有正文 → rc 0 且写 source_hash", rc == 0 and out.is_file() and "source_hash:" in out.read_text(encoding="utf-8"), (rc, log))

    out2 = wd / "empty.md"
    rc, log = extract({"markdown": "", "detail": detail}, out2)
    case("extract：无描述正文 → rc 3 且不写文件", rc == 3 and not out2.exists(), (rc, log))
    rc, log = extract({"markdown": "", "detail": detail}, out2, "--allow-empty")
    case("extract：--allow-empty → rc 0 放行", rc == 0 and out2.is_file(), (rc, log))

    out3 = wd / "nodata.md"
    rc, log = extract({}, out3)
    case("extract：无任何需求数据 → rc 4 且不写文件", rc == 4 and not out3.exists(), (rc, log))

    ba_doc = wd / "ba.md"
    ba_doc.write_text(BASE_TEXT, encoding="utf-8")
    rc, log = extract(full, ba_doc)
    case("extract：--out 指向已有 BA 文档 → rc 5 且原文不动",
         rc == 5 and ba_doc.read_text(encoding="utf-8") == BASE_TEXT, (rc, log))
    rc, log = extract(full, ba_doc, "--overwrite")
    case("extract：--overwrite → 允许整篇覆盖", rc == 0 and "三、技术实现" not in ba_doc.read_text(encoding="utf-8"), (rc, log))
    rc, log = extract(full, out)
    case("extract：覆盖上一轮骨架（无三章）→ 允许", rc == 0, (rc, log))
finally:
    shutil.rmtree(wd, ignore_errors=True)

# ---------------------------------------------------------------- R18 层级标签白名单（与 ba-knowledge-detail 共用词表）
TAG_LINE = "tags: [需求, 信用两融]"
p = run(mutate(TAG_LINE, "tags: [需求, 信用两融, 融资融券/不存在的二级]"))
case("R18 非白名单层级标签 → 命中", "R18" in rules(p), p)
p = run(mutate(TAG_LINE, "tags: [需求, 信用两融, 融资融券/融资交易]"))
case("R18 白名单层级标签 → 通过", "R18" not in rules(p), p)
p = run(mutate("#### **四、需求矛盾与逻辑漏洞审计**", "> 🔖 沉淀候选：示例规则。\n\n#### **四、需求矛盾与逻辑漏洞审计**"))
case("R18 有沉淀候选无层级标签 → 命中", "R18" in rules(p), p)
t = mutate("#### **四、需求矛盾与逻辑漏洞审计**", "> 🔖 沉淀候选：示例规则。\n\n#### **四、需求矛盾与逻辑漏洞审计**")
p = run(mutate(TAG_LINE, "tags: [需求, 信用两融, 融资融券/融资交易]", t))
case("R18 沉淀候选 + 白名单标签 → 通过", "R18" not in rules(p), p)

# ---------------------------------------------------------------- extract_demand 标签初值推断（保守：判不准返回空）
import extract_demand as X  # noqa: E402
tax = X.load_taxonomy()
for title, want in (
    ("【低延时两融】本笔融资偿还数量精度对齐的需求", ["融资融券/融资偿还"]),
    ("行权融资盯市及违约处理优化的需求", ["股权激励/行权融资"]),
    ("融资融券交易所数据报送功能迁移至集中清算系统", []),   # 「融资融券交易所」不得拆出「融券交易」
    ("融资融券偿还规则多版本对比表", []),
    ("", []),
):
    got = X.infer_taxonomy_tags(title, tax)
    case(f"标签推断：{title or '(空标题)'} → {want or '不打'}", got == want, got)

# ---------------------------------------------------------------- diff_scan 递归 + 沉淀候选交接（临时 vault）
sys.path.insert(0, str(Path.home() / ".workbuddy/skills/ba-knowledge-detail/scripts"))
import diff_scan as DS  # noqa: E402
vt = Path(tempfile.mkdtemp())
try:
    (vt / "200_Knowledge/融资融券").mkdir(parents=True)
    man = vt / "200_Knowledge/融资融券/ba-融资融券-融资偿还.md"
    man.write_text("---\nverified: 2026-12-01\ntags: [融资融券/融资偿还]\n来源需求: [R2612010001]\n---\n# x\n", encoding="utf-8")
    sub = vt / "100_Projects/需求分析/2026Q4"
    sub.mkdir(parents=True)
    (sub / "20261220-R2612200001-子目录需求.md").write_text(
        "---\nreq_id: R2612200001\ncreated: 2026-12-20\ntags: [需求, 融资融券/融资偿还]\n---\n# 子目录需求\n> 🔖 沉淀候选：示例规则。\n",
        encoding="utf-8")
    (vt / "100_Projects/需求分析/png").mkdir()
    (vt / "100_Projects/需求分析/png/忽略.md").write_text("tags: [融资融券/融资偿还]", encoding="utf-8")
    res = DS.scan_manual(man, vt)
    case("diff_scan：递归发现子目录需求", [x["req"] for x in res["new_reqs"]] == ["R2612200001"], res["new_reqs"])
    case("diff_scan：收集归本册的沉淀候选", len(res["candidates"]) == 1, res["candidates"])
finally:
    shutil.rmtree(vt, ignore_errors=True)

# ---------------------------------------------------------------- 汇总
fails = [r for r in RESULTS if not r[1]]
for title, ok, detail in RESULTS:
    print(f"{'✅' if ok else '❌'} {title}" + ("" if ok else f"\n     ↳ {detail}"))
print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} 通过")
sys.exit(1 if fails else 0)
