#!/usr/bin/env python3
"""ba-to-dev 需求分析 MD 落盘前规范校验与自动修复脚本。

用法:
  python3 validate_ba_md.py <file.md> [--fix]
  python3 validate_ba_md.py <dir>   [--fix]   # 目录则递归校验全部 .md
  python3 validate_ba_md.py <file.md> --emit-hash   # 输出一、二章正文 sha256（供写入 front matter source_hash）

规则清单:
  R1 (P0) 文件名规范      : YYYYMMDD-R26xxxxxxxx-标题.md；需求号必须 R + 10 位，标题首字符允许中文/字母/【
  R1b(P0) 编号一致性       : 文件名中的需求号必须与 Front Matter 的 req_id 逐字一致（2026-11-19 新增；
                             历史缺口=文件名写 9 位、req_id 写 10 位互不报错，导致同号截断撞名、检索隐身）
  R2 (P0) Front Matter    : 必须含 req_id/submitter/ndw/created/updated/tags/domain/system/status 九项
  R3 (P0) 评审纪要 9 项    : 需求补充说明/改造范围/各系统改造功能/前端界面/接口交互/业务参数/灰度上线关注/联测涉及系统/业务关注点 逐项齐全；并校验第 2 项【改造范围】与第 8 项【联测涉及系统】绝对互斥（改造范围内系统不得在联测项重复出现，涉及改造必然联测）
  R4 (P0) 纪要末尾红线    : 严禁「涉及系统：」行；「预计上线日期」之后不得再输出其他内容行（附件清单/--- 分隔线/「评审决策日志（可选）」小节除外，附件清单标题支持纯文本或 **加粗**；评审决策日志豁免见 2026-10-12）
  R5 (P2) 分点缩进统一    : 9 项小节分点 (N) 统一 3 空格缩进；「各系统改造功能」的 ① 功能点统一 5 空格缩进（--fix 自动修复）
  R6 (P1) 表格前需空行    : 表格起始行（第一个以 | 开头的行）前一行须为空行或 --- 分隔线，否则 Obsidian/GFM 不识别为表格（2026-10-12 新增）
  R7 (P1) 系统名门禁      : 评审纪要【改造范围】+【各系统改造功能】出现的含「系统」中文名须能在 system_list.csv 第一列精确匹配；不在清单则告警（疑似非本组/厂商系统需核实责任方，见 P0#19）
  R8 (P1) file:// 链接存在: 文档内 file:// 本地链接逐一 test -f（自动解码 %20、剥离 :行号 伪影）；指向不存在的文件则告警死链
  R9 (P1) 双链文件存在    : [[文件名]] 双链先查文档所在目录、再回退全库（vault）索引，均找不到则告警悬空双链。
                            2026-12-03 扩面：原实现只校验「含 日期-R号」的需求双链，知识库双链（如
                            [[融资融券保证金可用余额与汇总合约口径规范]]）整类跳过、悬空无感知，现全部纳入。
  R12(P1) Markdown 链接   : `[文案](路径.md)` 形式链接（相对/绝对/含 %20）逐一校验目标存在性；
                            相对路径按文档所在目录解析，自动解码 %20、剥离 :行号 与 #锚点，跳过代码块内语法示例。
                            2026-12-03 新增：原门禁只查 file://(R8) 与 [[双链]](R9)，标准 Markdown 相对
                            链接是盲区——R2611230087 的 `../200_Knowledge/…`（少跳一级）死链因此在全绿下交付。
  R10(P0) 六段闭环交付    : 一需求背景/二需求内容/三技术实现/四需求矛盾审计/评审纪要/相关链接 六段必齐（2026-11-20 新增，
                            借鉴 universal-requirement-review「发送前强制检查」）；三技术实现需含（一）~（四）子小节；
                            标题下严禁「需求概要/元信息」引用块。缺任一即判定文档未达"可一次交付"冻结完整版。
  R11(P1) 原文指纹锚点    : front matter 可选 source_hash（一、二章正文 sha256，锚点①，2026-12-03 新增）。
                            无该字段=存量文档，静默跳过不阻断；有则校验 64 位 hex 格式并与当前一二章实际 hash 比对，
                            不符告警「原文被改写/--force 未真正覆盖」。用 --emit-hash 计算写入值。
                            防 R2609220085「本地二章被改写、--force 未真正覆盖」类错误。
  R13(P0) 评审纪要首行状态词: 首行禁含「待评审/待内部审核/评审日期以实际为准/待审核/以实际为准」等状态描述/占位词
                            （2026-12-14 新增，防 R2612110086「首句写成待评审（…）」类错误）。规范要求不分状态一律固定句式
                            「YYYY年MM月DD日经[受理人真名]与**[部门]**[提交人]和**技术研发部**…沟通评审通过」。
                            收窄口径：存量历史格式变体（经与/受理人加粗/部门名后空格/日期单位数/沟通评审无"通过"）不纳入、
                            全库零误伤，由 review_minutes_guide.md 硬约束①~⑦在生成时约束。--fix 不自动改写（真名需人工判定）。
  R14(P0) 集中营运另提需求  : 第2项改造范围不得列「集中营运系统」（第1项写明「一并承接」时豁免）。
                            created ≥ 2026-12-11 生效。
  R15(P0) 低延时禁括号域    : 评审纪要内「低延时交易系统(…域/虚拟)」一律报错（KGBP 括注合法）；
                            Front Matter system 带域 → P1。created ≥ 2026-11-23 生效。
  R16(P1) 「无」须留依据    : 第4/8项只写「无」未附依据 → 告警（应写「无；依据：…」）。created ≥ 2026-12-27 生效。
  R17(P1) 四向映射表        : 改造范围 ≥2 系统而无「改造点与溯源映射清单」→ 告警。created ≥ 2026-12-27 生效。
  R18(P1) 层级标签白名单  : tags 中「一级/二级」须取自 ba-knowledge-detail taxonomy.json；写了「🔖 沉淀候选」
                            必须带至少 1 个白名单标签。created ≥ 2026-12-27 生效。
  R19(P0) 评审纪要准确性  : 评审纪要面向业务/测试/开发三方，只写已拍板定论；禁含「【关联线索】」、关联需求号参照
                            建议、OpenViking/图谱/dbq/fwzl-mcp 等检索过程措辞与 🟢/🟡/🔴 证据状态标记。
                            created ≥ 2026-12-28 生效。线索一律放三/四章或「相关链接」。
  R20(P1) 评审纪要接口号  : 评审纪要禁写需求原文（一二章）未明确提及的具体接口/功能号（5~8 位独立数字），
                            避免技术实证号误入评审口径造成错误；原文明确提及的号码、以及文档内以
                            「用户明确指定/用户提示确认/用户口径」标注的号码豁免。
                            updated ≥ 2026-12-29 生效。
  R21(P1) 一二章裸标签    : 一二章原文中的 XML/HTML 标签行须用 ```xml 代码块包裹（原文字符零改动），
                            否则 Markdown 渲染器当作 HTML 块吞掉，留下大片空白。updated ≥ 2026-12-29 生效。
                            （R14~R21 按规则固化日期门控，存量文档不追溯，见 RULE_SINCE）

-- content-check 说明（2026-11-12 新增强化，防系统性幻觉）:
  * R7 依赖权威系统清单 /Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/system_list.csv（技能 P0#3 挂载，编码为 UTF-8）；
  * R7/R8/R9 为「内容级」辅助校验，弥补 validate 原只查格式不查真伪的认知盲区；均以 P1 提示而非 P0 阻断，避免非本组/厂商系统（合法）产生误导性失败。

--fix 行为（2026-10-08 修订）:
  * R4 违禁「涉及系统：」行 → 实际删除并写盘（修复成功不视为失败）；
  * R5 分点缩进 → 实际统一并写盘（修复成功不视为失败）；
  * 被 --fix 成功修复的项在输出中标记「→ 已修复（--fix）」，不计入失败。

退出码: 0 = 全部通过（含经 --fix 修复后无残留问题）; 1 = 存在未修复 FAIL; 2 = 参数/IO 错误
"""
import re
import sys
import os
import glob
import hashlib
import urllib.parse

# 权威系统清单（技能 P0#3 挂载，2026-11-12 硬化绝对路径）：第一列=系统中文全称
SYSTEM_CSV = "/Volumes/Macintosh HD_Data/WorkBuddy/需求分析/rules-raw/system_list.csv"

REQ_KEYS = ["req_id", "submitter", "ndw", "created", "updated",
            "tags", "domain", "system", "status"]
REVIEW_ITEMS = ["需求补充说明", "改造范围", "各系统改造功能", "前端界面",
                "接口交互", "业务参数", "灰度上线关注", "联测涉及系统", "业务关注点"]
# 2026-11-19 收紧：需求号为 R + 10 位数字（如 R2606030038）。原 R\d{9,11} 会放行 9 位残缺号，
# 导致这类文档对 R\d{10} 检索永久不可见（库内曾累积 20 份，其中 2 对因截断撞成同号、实为 4 个不同需求）。
# 2026-11-19 放宽标题首字符：允许中文 / 英文字母（IPO、GRISK 等缩写标题）/ 全角左括号【，
# 原规则要求纯中文开头，把 6 份合规文档误判为不合规，门禁可信度因此受损。
FN_RE = re.compile(r"^\d{8}-R\d{10}-[\u4e00-\u9fffA-Za-z【].*\.md$")
REQ_ID_RE = re.compile(r"^R\d{10}$")
ITEM_RE = re.compile(r"^\s*(\d+)\.\s*\*\*(.+?)\*\*", re.M)
POINT_RE = re.compile(r"^(\s*)\((\d+)\)\s*(.*)$")
CIRCLE_RE = re.compile(r"^(\s*)([①②③④⑤⑥])\s*(.*)$")
TS_RE = re.compile(r"^预计上线日期：")
SEC_NO_RE = re.compile(r"^\s*\d+\.")
# R4 附件清单标题：支持「附件清单」「**附件清单**」两种写法（2026-10-08 放宽，避免加粗标题误报）
ATTACH_RE = re.compile(r"^(\*\*)?附件清单(\*\*)?$")
# R13 评审纪要首行状态描述词（2026-12-14 新增，防「待评审（…）」类错误）：
#   精准拦截「待评审/待内部审核/评审日期以实际为准/待审核/以实际为准」等描述性占位词。
#   收窄口径：存量历史格式变体（经与、受理人加粗、部门名后空格、日期单位数）不纳入门禁，
#   仅由 review_minutes_guide.md 硬约束①~⑦在生成时约束，避免全库 32 份误伤。
_REVIEW_STATUS_BAD_RE = re.compile(r"待评审|待内部审核|评审日期以实际为准|待审核|以实际为准")
# 被 --fix 成功修复的项的标记文案（main 统计时不计入失败）
FIXED_MARK = "→ 已修复（--fix）"


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# R11 原文指纹锚点（锚点①，2026-12-03）：对「一、需求背景 + 二、需求内容」两章正文做 sha256，
# 写入 front matter 的 source_hash。用途：证明一二章 100% 照搬平台原文、未被本地改写（P0#2）。
# 定位：从「一、需求背景」标题到「三、技术实现」标题之前的全部正文（含两章标题行）。
# 规范化：统一换行、剥行尾空白、去区间首尾空行——使 front matter 的 updated/status 等元数据变化
# 以及无意义空行调整不触发误报，只有一二章正文实质变化才改变指纹。
_CH1_RE = re.compile(r"^#{1,6}\s*(\*\*)?一、需求背景(\*\*)?\s*$", re.M)
_CH3_RE = re.compile(r"^#{1,6}\s*(\*\*)?三、技术实现(\*\*)?\s*$", re.M)


def source_chapters_fingerprint(text):
    """返回 (hash_hex, chapter_text)。定位不到一二章返回 (None, None)。"""
    m1 = _CH1_RE.search(text)
    m3 = _CH3_RE.search(text)
    if not m1 or not m3 or m3.start() <= m1.start():
        return None, None
    raw = text[m1.start():m3.start()]
    # 规范化：统一换行 → 剥行尾空白 → 去首尾空行
    lines = [ln.rstrip() for ln in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    norm = "\n".join(lines)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest(), norm


def parse_frontmatter(text):
    """返回 (keys, frontmatter结束索引); 无 front matter 返回 (None, 0)"""
    if not text.startswith("---"):
        return None, 0
    end = text.find("\n---", 3)
    if end == -1:
        return None, 0
    block = text[3:end]
    keys = set()
    for line in block.splitlines():
        m = re.match(r"^([A-Za-z_][\w]*)\s*:", line.strip())
        if m:
            keys.add(m.group(1))
    return keys, end + 4


def review_region_bounds(text):
    """返回 (start, end) —— 评审纪要章节内容区间 [start, end)，
    start 指向标题行后的首个字符，end 指向「相关链接」行首或文件尾。
    """
    m = re.search(r"^#{2,4}\s*(\*\*)?评审纪要(\*\*)?\s*$", text, re.M)
    if not m:
        return None
    start = text.find("\n", m.end()) + 1
    m2 = re.search(r"^(#{2,4}\s*)?(\*\*)?相关链接(\*\*)?\s*$", text[start:], re.M)
    end = start + m2.start() if m2 else len(text)
    return start, end


def _is_fixed(problem):
    """problem: (rule, level, desc) —— 判断该问题是否已被 --fix 修复"""
    return FIXED_MARK in problem[2]


def load_system_names():
    """读取权威系统清单第一列，返回 {系统中文全称} 集合（UTF-8 编码，第 1 行为表头跳过）。
    文件缺失/读失败时返回 None（主调对该文件类校验降级跳过，不阻塞 validate）。"""
    try:
        with open(SYSTEM_CSV, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return None
    names = set()
    for idx, line in enumerate(lines):
        if idx == 0:
            continue  # 表头
        first = line.split(",", 1)[0].strip()
        if first:
            names.add(first)
    return names if names else None


# 含「系统」二字的中文系统名，用于 R7 门禁（排除「系统」泛称、front matter 短码等噪声）
_SYS_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]{2,50}系统(?:[（(][^）)]+[）)])?")


# ---- R9/R12 链接存在性公共工具（2026-12-03 新增）----
_FENCE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.S)
_INLINE_CODE_RE = re.compile(r"`[^`\n]{1,300}`")


def strip_code_fences(text):
    """剔除围栏代码块与行内代码：文档里常出现 `[示例](路径.md)` 之类的语法示例，
    这类内容在 Obsidian/GFM 中本就不渲染为链接，不应判定为真链接。"""
    return _INLINE_CODE_RE.sub("", _FENCE_RE.sub("", text))


_VAULT_CACHE = {}
_VAULT_SKIP = {".git", ".obsidian", ".trash", ".Codex", ".claudian", ".smart-env",
               "node_modules", "__pycache__"}


def vault_root(start_dir):
    """向上寻找 vault 根（含 .obsidian 或 999_Meta 的目录），最多上溯 8 级。"""
    d = os.path.abspath(start_dir)
    for _ in range(8):
        if os.path.isdir(os.path.join(d, ".obsidian")) or os.path.isdir(os.path.join(d, "999_Meta")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None


def vault_md_index(root):
    """构建（并缓存）vault 内 .md 的 relpath 集合与文件名主干集合，供双链全库解析。"""
    if root in _VAULT_CACHE:
        return _VAULT_CACHE[root]
    rels, stems = set(), set()
    for dp, dns, fns in os.walk(root):
        dns[:] = [x for x in dns if x not in _VAULT_SKIP]
        for f in fns:
            if f.endswith(".md"):
                rels.add(os.path.relpath(os.path.join(dp, f), root))
                stems.add(f[:-3])
    _VAULT_CACHE[root] = (rels, stems)
    return _VAULT_CACHE[root]


def resolve_wikilink(base_dir, target):
    """按 Obsidian 语义解析 [[双链]]：先查文档同级目录，再回退全库索引。
    支持 name / name.md / 子目录/name / 带别名 与 带 #标题 写法（调用前已剥离）。"""
    if target.endswith(".md"):
        target = target[:-3]
    # 1) 同级目录（含 name*.md 前缀匹配，兼容历史「前缀命名」习惯）
    if glob.glob(os.path.join(base_dir, target + "*.md")):
        return True
    root = vault_root(base_dir)
    if not root:
        return True  # 非 vault 环境，无法判定全库范围 → 不误报（宁漏不扰）
    rels, stems = vault_md_index(root)
    # 2) 全库：带路径的按后缀匹配，纯名字的按主干匹配
    if "/" in target:
        return any(r.endswith(target + ".md") for r in rels)
    return target in stems



def _extract_sys_tokens(text):
    """从评审纪要区域提取候选中文系统名 tokens（含「系统」且至少 2 个汉字前缀）。
    排除：评审纪要小节标题（REVIEW_ITEMS）、「无XXX」否定表达、泛称「系统」."""
    out = set()
    for m in _SYS_TOKEN_RE.finditer(text):
        tok = m.group(0).strip()
        if tok in ("系统",) or tok in REVIEW_ITEMS:
            continue
        if tok.startswith("无"):  # 如「无跨系统」「无涉及系统」
            continue
        if re.search(r"(?:各|全|所有|相关)系统$", tok):
            continue  # 泛称（各系统/为各系统/全系统/所有系统），非具体系统名
        if tok == "交易系统":
            continue  # 泛称「交易系统」（涵盖低延时/集中交易/异构柜台），非具体系统名
        out.add(tok)
    return out


def _sys_token_ok(tok, sys_names):
    """R7 候选 token 归一化判定（2026-12-15 新增）。

    修复两类误报：
    ① 尾部括注：`低延时交易系统（KGBP）` → 去括注后 `低延时交易系统`（KGBP 归属规则
       允许括注说明，见 SKILL P0#3「KGBP 归属规则」）；
    ② 前缀粘连：正则 `[\\u4e00-\\u9fff]{2,50}系统` 会把紧邻的中文连接词一并吞入
       （如「下发至低延时交易系统」「由集中清算系统」），此时以清单系统名结尾即视为命中。
    ③ 低延时交易系统统称豁免（清单含其域变体时）。
    """
    t = re.sub(r"[（(][^）)]*[）)]\s*$", "", tok).strip()
    cands = {t}
    for s in sys_names:
        if len(t) > len(s) and t.endswith(s):
            cands.add(s)  # 前缀粘连：取清单系统名作为后缀匹配
    if t.endswith("低延时交易系统"):
        cands.add("低延时交易系统")  # 统称不单独登记在清单（仅有域变体），单独收敛
    for c in cands:
        if c in sys_names:
            return True
        if c == "低延时交易系统" and any(
            s.startswith("低延时交易系统(") for s in sys_names
        ):
            return True
    return False


def _review_items(region):
    """解析评审纪要区间 → {序号: 小节正文}。"""
    pos = [(m.start(), m.end(), int(m.group(1))) for m in ITEM_RE.finditer(region)]
    out = {}
    for k, (_, e, num) in enumerate(pos):
        nxt = pos[k + 1][0] if k + 1 < len(pos) else len(region)
        body = region[e:nxt]
        ts = re.search(r"^\s*预计上线日期：", body, re.M)
        out.setdefault(num, body[:ts.start()] if ts else body)
    return out


# 规则生效日（= 用户固化/本规则上线日），仅约束 created ≥ 该日的文档
RULE_SINCE = {
    "R14": "2026-12-11",  # 集中营运系统默认另提需求（P0#3 / P0#19 例外二）
    "R15": "2026-11-23",  # 低延时交易系统禁带括号域（P0#3）
    "R16": "2026-12-27",  # 第 4/8 项写「无」须留依据（P0#21）
    "R17": "2026-12-27",  # 多系统需求须有四向映射表（P0#20 锚点⑤）
    "R18": "2026-12-27",  # 层级标签须取自 taxonomy.json 白名单（与 ba-knowledge-detail 共用）
    "R19": "2026-12-28",  # 评审纪要只写已拍板定论，禁含关联线索/检索过程/证据状态标记
    "R20": "2026-12-29",  # 评审纪要禁写一二章原文未明确提及的具体接口/功能号
    "R21": "2026-12-29",  # 一二章裸 XML/HTML 标签须包代码块，防渲染大片空白
    "R22": "2027-01-01",  # 2027起取消专项子目录，tags须带1个主一级/二级业务标签；正文涉史诗号须填epic
}
TAXONOMY_JSON = os.path.expanduser("~/.workbuddy/skills/ba-knowledge-detail/references/taxonomy.json")


def load_taxonomy_tags():
    """返回白名单 {一级/二级}；词表缺失/损坏返回 None（R18 降级跳过）。"""
    try:
        import json
        with open(TAXONOMY_JSON, encoding="utf-8") as f:
            tax = json.load(f).get("taxonomy") or {}
        return {f"{l1}/{l2}" for l1, l2s in tax.items() for l2 in l2s} or None
    except (OSError, ValueError):
        return None
_DOMAIN_RE = re.compile(r"低延时交易系统\s*[（(]\s*[^）)]*(?:域\d*|虚拟)\s*[）)]")  # 含「创新域2」「大集中-信创域2」
# R19 (P0) 评审纪要对业务/测试/开发三方，只保留已拍板定论；下列均属 BA 溯源/分析态内容
_REVIEW_CLUE_RE = re.compile(
    r"【关联线索】|关联线索|非平台登记|OpenViking|graph_fast|fwzl-mcp|dbq|[🟢🟡🔴]"
)
# R20 (P1) 具体接口/功能号（5~8 位独立数字）；一二章原文出现过的号码豁免
_REVIEW_IFACE_NO_RE = re.compile(r"(?<![\dA-Za-z])\d{5,8}(?![\dA-Za-z])")


def check_user_hardened_rules(text, bounds, fname=""):
    """R14~R21：把文字里「用户固化/用户强制」的高频纠错项变成机器门禁。"""
    probs = []
    if bounds is None:
        return probs
    # 生效日判定：front matter created 优先，缺失则取文件名 YYYYMMDD；两者皆无视为存量（跳过，R2 已会报缺 created）
    m_cr = re.search(r"^created:\s*['\"]?(\d{4}-\d{2}-\d{2})", text, re.M)
    m_up = re.search(r"^updated:\s*['\"]?(\d{4}-\d{2}-\d{2})", text, re.M)
    m_fn = re.match(r"^(\d{4})(\d{2})(\d{2})-", fname)
    created = m_cr.group(1) if m_cr else ("-".join(m_fn.groups()) if m_fn else "0000-00-00")
    updated = m_up.group(1) if m_up else created

    def on(rule, use_updated=False):
        # R19 按 max(created, updated) 门控：需求平台创建日可能早于规则固化日，但评审纪要为规则固化后新写/新改
        return (max(created, updated) if use_updated else created) >= RULE_SINCE[rule]

    region = text[bounds[0]:bounds[1]]
    items = _review_items(region)
    item1, item2 = items.get(1, ""), items.get(2, "")

    # R14 (P0) 集中营运系统不得列入第 2 项改造范围（用户明确要求一并承接时豁免）
    if on("R14") and "集中营运系统" in item2 and "一并承接" not in item1:
        probs.append(("R14", "P0",
                      "第2项【改造范围】列入了「集中营运系统」——涉及集中营运系统改造默认另提需求："
                      "第2项不列、第4项照录并注明「默认另提需求承接」、第8项详述配合、第1项一句话写明（P0#3）；"
                      "若用户明确要求本需求一并承接，请在第1项写明「一并承接」"))
    # 注：第4项提及集中营运菜单不等于改造（常见「沿用既有菜单」），语义判断交人工，不做机器告警（实测 2 例假阳性）

    # R15 (P0) 评审纪要内低延时交易系统禁带括号域（KGBP 括注合法；三章证据引用的接口平台原始系统名不在本规则范围）
    if on("R15"):
        for dm in sorted(set(_DOMAIN_RE.findall(region))):
            probs.append(("R15", "P0",
                          f"评审纪要出现带括号域写法「{dm}」——一律只写统称「低延时交易系统」，"
                          "域归属留给拆 Story 阶段（P0#3，2026-11-23 用户强制）"))
        m_sys = re.search(r"^system:\s*(.+)$", text, re.M)
        if m_sys and _DOMAIN_RE.search(m_sys.group(1)):
            probs.append(("R15", "P1",
                          f"Front Matter system 字段带括号域：{m_sys.group(1).strip()[:40]}（应写「低延时交易系统」）"))

    # R16 (P1) 第 4/8 项写「无」须留一句依据（如「无；依据：…」）
    if on("R16"):
        for num, label in ((4, "前端界面"), (8, "联测涉及系统")):
            body = items.get(num, "").strip().strip("：:").strip()
            if re.fullmatch(r"无[。.]?", body):
                probs.append(("R16", "P1",
                              f"第{num}项【{label}】只写了「无」未留判定依据——应写「无；依据：…」（P0#21，严禁用「无」掩盖未检索）"))

    # R17 (P1) 改造范围 ≥2 系统时须有「改造点与溯源映射清单」（四向映射，锚点⑤）
    if on("R17"):
        systems = [s for s in re.split(r"[,，、\s]+", item2.strip().strip("：:")) if s.endswith("系统")]
        if len(set(systems)) >= 2 and not re.search(r"改造点与溯源映射|四向映射", text):
            probs.append(("R17", "P1",
                          f"改造范围 {len(set(systems))} 个系统（中大型需求）但未见「改造点与溯源映射清单（四向映射）」——"
                          "须在三（三）逐条列「编号→溯源→伪代码→用例」（P0#20 锚点⑤）"))

    # R18 (P1) 层级标签白名单 + 沉淀候选必带标签（ba-knowledge-detail diff_scan 靠标签匹配需求文档）
    if on("R18"):
        wl = load_taxonomy_tags()
        m_tags = re.search(r"^tags:\s*\[(.*?)\]", text, re.M)
        tags = [t.strip().strip("'\"") for t in (m_tags.group(1).split(",") if m_tags else []) if t.strip()]
        if wl is not None:
            for t in tags:
                if "/" in t and t not in wl:
                    probs.append(("R18", "P1",
                                  f"层级标签「{t}」不在 taxonomy.json 26 条白名单内——须按 ba-knowledge-detail 词表取值"
                                  "（否则知识库增量扫描匹配不到本文档）"))
            if "🔖 沉淀候选" in text and not any(t in wl for t in tags):
                probs.append(("R18", "P1",
                              "已写「🔖 沉淀候选」但 tags 未带白名单「一级/二级」标签——钩子 B 要求同步打标，"
                              "否则 ba-knowledge-detail 无法把候选归到对应手册"))

    # R22 (P1) 2027起取消专项子目录：需求文档须带至少 1 个白名单「一级/二级」业务标签；正文含 PG 史诗号时 Front Matter 须填 epic
    if on("R22"):
        wl = load_taxonomy_tags()
        m_tags = re.search(r"^tags:\s*\[(.*?)\]", text, re.M)
        tags = [t.strip().strip("'\"") for t in (m_tags.group(1).split(",") if m_tags else []) if t.strip()]
        if wl is not None and not any(t in wl for t in tags):
            probs.append(("R22", "P1",
                          "tags 未包含 taxonomy.json 白名单「一级/二级」业务标签——2027 年起需求分析仅按季度归档，"
                          "须打 1 个主业务标签以支持跨季聚合与知识库映射"))
        fm_end = text.find("\n---", 3)
        fm_block = text[3:fm_end] if text.startswith("---") and fm_end != -1 else ""
        body_part = text[fm_end + 4:] if fm_end != -1 else text
        m_pg = re.search(r"\b(PG\d{6}-\d{3,4})\b", body_part)
        if m_pg and not re.search(r"^epic:\s*\S+", fm_block, re.M):
            probs.append(("R22", "P1",
                          f"正文提及史诗编号 {m_pg.group(1)} 但 Front Matter 缺少 epic 字段——"
                          f"建议补充 `epic: {m_pg.group(1)}` 以便按专项聚合"))

    # R19 (P0) 评审纪要禁含非定论线索/检索过程/证据状态标记（2026-12-28 用户强制，R2612250012）
    if on("R19", use_updated=True):
        hits = sorted(set(_REVIEW_CLUE_RE.findall(region)))
        if hits:
            probs.append(("R19", "P0",
                          f"评审纪要出现非定论/分析态内容 {hits}——评审纪要面向业务、测试、开发三方，"
                          "只写已拍板定论口径；关联线索、检索工具与证据状态一律移出评审纪要，"
                          "放三/四章或「相关链接」（2026-12-28 用户强制）"))

    # R20 (P1) 评审纪要禁写原文未明确提及的具体接口/功能号（2026-12-29 用户强制，R2612070136）
    if on("R20", use_updated=True):
        i1 = text.find("#### **一、需求背景**")
        i3 = text.find("#### **三、技术实现**")
        raw_ch12 = text[i1:i3] if (0 <= i1 < i3) else ""
        # 豁免集合：一二章原文明确提及 + 文档内「用户明确指定/用户口径/用户补充/用户提示确认」行里明确给出的接口号
        explicit_lines = " ".join(re.findall(r"用户(?:明确|提示)?(?:指定|确认|口径|补充)[^\n]*", text))
        allowed = set(_REVIEW_IFACE_NO_RE.findall(raw_ch12)) | set(_REVIEW_IFACE_NO_RE.findall(explicit_lines))
        bad = sorted(set(_REVIEW_IFACE_NO_RE.findall(region)) - allowed)
        if bad:
            probs.append(("R20", "P1",
                          f"评审纪要出现需求原文/用户均未明确指定的具体接口/功能号 {bad}——"
                          "除非一二章原文提到，或用户明确指定/提示确认了该接口（文档内以「用户明确指定/用户提示确认/用户口径」标注），"
                          "否则评审纪要一律用业务口径表述（试算/查询/通知等），"
                          "技术实现层的接口号只放三/四章（2026-12-29 用户强制；2026-12-30 补充用户提示确认豁免）"))

    # R21 (P1) 一二章裸 XML/HTML 标签须包代码块，否则渲染吞为空白（2026-12-29 用户强制，R2612280087）
    if on("R21", use_updated=True):
        _, ch12 = source_chapters_fingerprint(text)
        if ch12:
            in_fence = False
            bad = []
            for ln in ch12.splitlines():
                if ln.strip().startswith("```"):
                    in_fence = not in_fence
                    continue
                if not in_fence and re.match(r"^\s*<[A-Za-z][^>]*>", ln):
                    bad.append(ln.strip()[:40])
            if bad:
                probs.append(("R21", "P1",
                              f"一二章存在 {len(bad)} 行未包代码块的裸 XML/HTML 标签（如 {bad[0]}）——"
                              "Markdown 渲染器会将其当作 HTML 块吞掉、留下大片空白；"
                              "请用 ```xml 围栏包裹，原文字符保持不变并重算 source_hash"))
    return probs


def check_file(path, fix=False):
    name = os.path.basename(path)
    problems = []  # (rule, level, desc)
    text = load(path)

    # ---- R1 文件名 ----
    if not FN_RE.match(name):
        title = name.split("-", 2)[2] if name.count("-") >= 2 else ""
        if title.startswith("】"):
            problems.append(("R1", "P0",
                             f"文件名标题缺前半括号: {name}（标题以「】」开头，应为「【…】」）"))
        else:
            problems.append(("R1", "P0",
                             f"文件名不合规: {name}，应为 YYYYMMDD-R26xxxxxxxx-纯中文标题.md（需求号 = R + 10 位）"))

    # ---- R1b 文件名需求号 vs Front Matter req_id 一致性（P0，2026-11-19 新增）----
    # 历史缺口：文件名写 9 位、Front Matter 写 10 位，两处互相矛盾却无人报错，
    # 结果同一需求号被截断成同一文件名，两份不同需求的文档互相有覆盖风险。
    m_fm = re.search(r'^req_id:\s*"?([^"\n]+)"?\s*$', text, re.M)
    fm_req = m_fm.group(1).strip() if m_fm else None
    ids_fn = re.findall(r"R\d+", name)
    if fm_req and ids_fn:
        fn_id = max(ids_fn, key=len)  # 取最长，兼容文件名里夹带其他 R 号
        if not REQ_ID_RE.match(fm_req):
            problems.append(("R1b", "P0",
                             f"Front Matter req_id 格式非法: {fm_req}（应为 R + 10 位）"))
        elif fn_id != fm_req:
            problems.append(("R1b", "P0",
                             f"文件名需求号 {fn_id} 与 Front Matter req_id {fm_req} 不一致"))

    # ---- R2 Front Matter ----
    fm_keys, _ = parse_frontmatter(text)
    if fm_keys is None:
        problems.append(("R2", "P0", "缺少 YAML Front Matter"))
    else:
        missing = [k for k in REQ_KEYS if k not in fm_keys]
        if missing:
            problems.append(("R2", "P0", f"Front Matter 缺失属性: {', '.join(missing)}"))

    # ---- R3 评审纪要 9 项 ----
    bounds = review_region_bounds(text)
    if bounds is None:
        problems.append(("R3", "P0", "未找到「## 评审纪要」章节"))
    else:
        start, end = bounds
        region = text[start:end]
        found = [m.group(2) for m in ITEM_RE.finditer(region)]
        for item in REVIEW_ITEMS:
            if not any(f.startswith(item) for f in found):
                problems.append(("R3", "P0", f"评审纪要缺少小节: {item}"))
        # 互斥铁律 (P0, 2026-10-08): 第 8 项【联测涉及系统】与第 2 项【改造范围】绝对互斥
        # 解析两项内容区间，按「，、, 空格」拆分系统名后求交集，交集非空即报 P0
        item_pos = [(m.start(), m.end(), int(m.group(1)), m.group(2))
                    for m in ITEM_RE.finditer(region)]
        item_content = {}
        for k, (_, e, num, _title) in enumerate(item_pos):
            nxt = item_pos[k + 1][0] if k + 1 < len(item_pos) else len(region)
            item_content[num] = region[e:nxt]
        if 2 in item_content and 8 in item_content:
            def _sys_names(content, prefer_point_headers=False):
                names = set()
                if prefer_point_headers:
                    # 第 8 项采用 (N) 系统全称：详述格式时，仅提取分点标题里的系统名，
                    # 避免配合描述正文中提及主改造系统（如「接收集中清算系统下发」）引发误报。
                    pts = [POINT_RE.match(ln) for ln in content.splitlines()]
                    pts = [m for m in pts if m]
                    if pts:
                        for m in pts:
                            head = re.split(r"[：:]", m.group(3), maxsplit=1)[0].strip()
                            if head and head != "无":
                                names.add(head)
                        return names
                # 标题行残留「：」冒号需纳入分隔符，避免冒号被误识别为系统名（2026-10-08 假阳性修复）
                for tok in re.split(r"[,，、：:\s]+", content):
                    tok = tok.strip()
                    if tok and tok != "无":
                        names.add(tok)
                return names
            dup = sorted(_sys_names(item_content[2]) & _sys_names(item_content[8], prefer_point_headers=True))
            for sys_name in dup:
                problems.append(("R3", "P0",
                                 f"第8项【联测涉及系统】出现改造范围内系统「{sys_name}」，"
                                 f"与第2项【改造范围】绝对互斥（涉及改造必然联测，严禁重复突出）"))
        # 换行铁律: 小节标题冒号后内容必须换行书写
        for line in region.splitlines():
            m = re.match(r"^\s*(\d+\.\s*\*\*[^*]+\*\*)：\s*\S.*$", line)
            if m:
                problems.append(("R3", "P0",
                                 f"评审纪要小节标题与内容同行未换行: {m.group(1)}"))
                break

        # --- R13: 评审纪要首行固定句式（P0，2026-12-14 新增）---
        # 首行 = region 第一个非空行。精准拦截本次错误根因（R2612110086）：
        # 「待评审（需求处待内部审核，评审日期以实际为准）」这类状态描述/占位写法。
        # 收窄口径：只拦「含状态描述词」或「有日期开头但缺…沟通评审通过结尾」两类；
        # 存量历史变体（经与、受理人加粗、部门名后空格、日期单位数、空首行）一律放过，
        # 避免全库误伤——那些由 review_minutes_guide.md 硬约束①~⑦在生成时约束，不靠门禁回溯。
        first_line = next((l.strip() for l in region.splitlines() if l.strip()), "")
        if _REVIEW_STATUS_BAD_RE.search(first_line):
            problems.append(("R13", "P0",
                             f"评审纪要首行含状态描述/占位词（待评审/待内部审核/以实际为准等）→ 违规: {first_line[:60]}；"
                             "须改为固定句式「YYYY年MM月DD日经[受理人真名]与**[部门]**[提交人]和**技术研发部**[研发/×××]沟通评审通过」"
                             "（不分状态，受理人内联、部门加粗+真姓名、研发未定留×××）"))
        elif re.search(r"经\s*与", first_line):
            problems.append(("R13", "P1",
                             f"评审纪要首行出现「经与」缺受理人真名 → {first_line[:60]}；"
                             "应将受理人内联在「经」与「与」之间（如「经吴进与…」）"))

    # ---- R4 末尾红线 & R5 分点缩进（联动 --fix 写回，2026-10-08 重构）----
    if bounds is not None:
        start, end = bounds
        seg_lines = text[start:end].splitlines()
        new_lines = list(seg_lines)
        r4_changed = False
        r5_changed = False

        # --- R4a: 违禁「涉及系统：」行（--fix 时实际删除并写回）---
        for i, line in enumerate(seg_lines):
            if line.strip().startswith("涉及系统"):
                if fix:
                    new_lines[i] = ""
                    r4_changed = True
                    problems.append(("R4", "P0",
                                     f"评审纪要出现违禁行「{line.strip()}」→ 已删除 {FIXED_MARK}"))
                else:
                    problems.append(("R4", "P0",
                                     f"评审纪要出现违禁行「{line.strip()}」（严禁输出涉及系统行）"))

        # --- R4b: 预计上线日期行 + 之后内容红线 ---
        ts_idx = None
        for i, line in enumerate(seg_lines):
            if TS_RE.match(line.strip()):
                ts_idx = i
                break
        if ts_idx is None:
            problems.append(("R4", "P0", "评审纪要缺少「预计上线日期：YYYY年MM月上线」行"))
        else:
            # R4c 预计上线日期取值护栏（P1，2026-12-26 新增，防误用平台期望时间）：
            # 校验是否偏离 created + 2 个月超过 ±1 个月；仅给 P1 复核提示，不阻断已有业务确认日期。
            m_ts = re.search(r"预计上线日期：\s*(\d{4})年(\d{1,2})月", seg_lines[ts_idx])
            m_cr = re.search(r"^created:\s*(\d{4})-(\d{1,2})-\d{1,2}", text, re.M)
            if m_ts and m_cr:
                ts_ym = int(m_ts.group(1)) * 12 + int(m_ts.group(2))
                exp_ym = int(m_cr.group(1)) * 12 + int(m_cr.group(2)) + 2
                if abs(ts_ym - exp_ym) > 1:
                    ey, em = divmod(exp_ym - 1, 12)
                    problems.append(("R4", "P1",
                                     f"预计上线日期「{m_ts.group(1)}年{int(m_ts.group(2)):02d}月」偏离 created+2月"
                                     f"（{ey}年{em + 1:02d}月）超 1 个月，请确认是否有业务确认来源（严禁直接取平台期望时间）"))
            skip_attach = False
            extra = []
            for l in seg_lines[ts_idx + 1:]:
                s = l.strip()
                if not s or s.startswith("---"):
                    continue
                if ATTACH_RE.match(s):
                    skip_attach = True
                    continue
                if skip_attach:
                    continue
                # 豁免「评审决策日志（可选）」小节（2026-10-12 用户要求：决策日志在预计上线日期之后）
                # 2026-11-01 补：待确认事项（> - **待确认 N**）同为决策日志合法内容，一并豁免
                if s.startswith("##### **评审决策日志") or s.startswith("> - **决策") or s.startswith("> - **待确认"):
                    continue
                extra.append(s)
            for e in extra:
                problems.append(("R4", "P0",
                                 f"预计上线日期之后存在多余内容行: {e}（严禁输出涉及系统等行）"))

        # --- R5: 分点缩进（方案 B 四档：项 0 / (N) 3 / 第4·8项子行 4 / ① 5）---
        def _sec_range(sec_num, kw):
            a = b = None
            for idx, ln in enumerate(seg_lines):
                if re.match(rf"^\s*{sec_num}\.", ln) and kw in ln:
                    a = idx
                elif a is not None and SEC_NO_RE.match(ln):
                    b = idx
                    break
            if a is not None and b is None:
                b = len(seg_lines)
            return a, b

        seg3_a, seg3_b = _sec_range(3, "各系统改造功能")
        seg4_a, seg4_b = _sec_range(4, "前端界面")
        seg8_a, seg8_b = _sec_range(8, "联测涉及系统")
        sub4_ranges = [r for r in ((seg4_a, seg4_b), (seg8_a, seg8_b)) if r[0] is not None]

        in_point_block = False
        for i, line in enumerate(seg_lines):
            if SEC_NO_RE.match(line):
                in_point_block = False
                continue
            m = POINT_RE.match(line)
            if m:
                in_point_block = True
                if m.group(1).count(" ") != 3:
                    new_lines[i] = f"   ({m.group(2)}) {m.group(3)}"
                    r5_changed = True
                continue
            if seg3_a is not None and seg3_a < i < seg3_b:
                c = CIRCLE_RE.match(line)
                if c and c.group(1).count(" ") != 5:
                    new_lines[i] = f"     {c.group(2)} {c.group(3)}"
                    r5_changed = True
                continue
            # 第 4/8 项中紧跟 (N) 系统全称：之后的功能描述子行须为 4 空格（拦截 6/7/8 空格旧写法）
            if in_point_block and any(a < i < b for a, b in sub4_ranges):
                s = line.strip()
                if s and not s.startswith("预计上线日期") and not s.startswith("---"):
                    lead = len(line) - len(line.lstrip(" "))
                    if lead != 4:
                        new_lines[i] = f"    {s}"
                        r5_changed = True

        if r5_changed:
            if fix:
                problems.append(("R5", "P2",
                                 "分点缩进已自动统一（(N) 3 空格 / 第4·8项子行 4 空格 / ① 5 空格）" + FIXED_MARK))
            else:
                problems.append(("R5", "P2",
                                 "分点缩进不规范（(N) 应 3 空格、第4·8项子行应 4 空格、① 应 5 空格），可用 --fix 自动修复"))

        # --- 联动写回（R4 删行与 R5 缩进统一原子生效，2026-10-08 修复原只改内存不写盘 bug）---
        if fix and (r4_changed or r5_changed):
            # 2026-12-07 修复：splitlines() 丢掉区间末尾换行，导致 "---" 与后文标题黏连（如 "---#### **相关链接**"）
            region_text = text[start:end]
            joined = "\n".join(new_lines)
            tail_nl = region_text[len(region_text.rstrip("\n")):]
            if tail_nl and not joined.endswith("\n"):
                joined += tail_nl
            text2 = text[:start] + joined + text[end:]
            with open(path, "w", encoding="utf-8") as f:
                f.write(text2)

    # --- R6: 表格前需空行（Obsidian/GFM 渲染要求，2026-10-12）---
    # 表格起始行（第一个以 | 开头的行）的前一行须为空行或 --- 分隔线，否则 Obsidian 不识别为表格
    full_lines = text.splitlines()
    in_code = False
    prev = ""
    for line in full_lines:
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            prev = line
            continue
        if in_code:
            prev = line
            continue
        if not line.lstrip().startswith("|"):
            prev = line
            continue
        if prev.lstrip().startswith("|"):
            prev = line
            continue  # 非表格起始行（前一行也是表格行）
        if prev.strip() == "" or prev.strip() == "---":
            prev = line
            continue  # 前一行为空行或分隔线，OK
        problems.append(("R6", "P1",
                         f"表格前需空行（表格起始行前一行应为空行或 ---，当前为: {prev.strip()[:30]}）"))
        prev = line

    # ---- R7 系统名门禁（P1，2026-11-12 内容级校验，依赖 system_list.csv）----
    # 设计意图（P0#19）：仅校验「2. 改造范围」+「3. 各系统改造功能」两节出现的系统名；
    # 2026-11-26 收窄扫描区域——原实现扫「整个评审纪要」，会把「5. 接口交互」正常引用的系统名
    # （如「由低延时全局风控系统提供」「供集中清算系统取数」）误报为清单外，且与接口交互节
    # 「系统A与系统B」模板语法冲突。现仅截取【改造范围 → 前端界面】区间内的这两节文本校验。
    if bounds is not None and "评审纪要" in text:
        start, end = bounds
        region = text[start:end]
        # 截取第 2. 改造范围 到 4. 前端界面 之间（含改造范围与各系统改造功能两节）
        m_r = re.search(r"\n(\s*)2\.\s*\*\*改造范围", region)
        m_e = re.search(r"\n(\s*)4\.\s*\*\*前端界面", region)
        if m_r:
            seg_start = m_r.start()
            seg_end = m_e.start() if m_e else len(region)
            region = region[seg_start:seg_end]
        sys_names = load_system_names()
        if sys_names is not None:
            for tok in sorted(_extract_sys_tokens(region)):
                if tok not in sys_names:
                    # 低延时交易系统统称豁免 / 括注归一化 / 前缀粘连归一化
                    # （见 SKILL P0#3 补充说明与「KGBP 归属规则」）
                    if _sys_token_ok(tok, sys_names):
                        continue
                    problems.append(("R7", "P1",
                                     f"系统名「{tok}」不在 system_list.csv 清单中，"
                                     f"疑似非本组/厂商系统或全称不精确，需核实责任与域全称（P0#3/#19）"))

    # ---- R8 file:// 链接存在性（P1，2026-11-12 内容级校验）----
    for m in re.finditer(r"file://([^\s\)\]\|]+)", text):
        loc = urllib.parse.unquote(m.group(1))
        # 剥离末尾「:行号」伪影（保留可能的 : 路径段）
        loc2 = re.sub(r":\d+(\s|$)", "", loc)
        if not os.path.isfile(loc2):
            problems.append(("R8", "P1",
                             f"file:// 链接指向不存在文件: {m.group(1)}（死链，需核对绝对路径）"))

    # ---- R9 双链文件存在性（P1，2026-11-12 内容级校验；2026-12-03 扩面）----
    # 2026-12-03 修两处盲区：
    #  ① 原实现只扫「评审纪要」区间（bounds 止于「相关链接」标题），导致「相关链接」整节从不被扫描；
    #  ② 原实现只校验「含 日期-R号」的需求双链，知识库双链整类跳过。
    # 两者叠加后，R2611230087 相关链接里的 ../200_Knowledge 死链在门禁全绿下交付。现改为全文扫描。
    base = os.path.dirname(os.path.abspath(path))
    scan = strip_code_fences(text)   # 代码块/行内代码内的示例链接语法不算真链接
    for m in re.finditer(r"(?<!!)\[\[([^\]]+?)\]\]", scan):
        name = m.group(1).strip()
        if not name:
            continue
        # 跳过 ![[...]] 图片/附件嵌入
        # 2026-12-03 扩面：原实现只校验「含 日期-R号」的需求双链，把知识库双链（如
        # [[融资融券保证金可用余额与汇总合约口径规范]]）整类跳过 —— 这类链接悬空同样无感知。
        # 现按 Obsidian 语义解析：先查文档所在目录，再回退全库（vault）索引。
        target = name.split("|")[0].split("#")[0].strip()
        if not target:
            continue
        if re.search(r"\.(png|jpe?g|gif|svg|webp|pdf|xlsx?|docx?|pptx?|zip|txt|csv)$", target, re.I):
            continue  # 附件/图片双链不在本规则范围（R8/file 与 R12/md 各管一类）
        if resolve_wikilink(base, target):
            continue
        problems.append(("R9", "P1",
                         f"双链 [[{target}]] 在 {os.path.basename(base)}/ 及全库均找不到对应 .md 文件（悬空双链）"))

    # ---- R12 Markdown 链接存在性（P1，2026-12-03 新增）----
    # 历史缺口（2026-12-03 R2611230087 实际踩中）：原门禁只查 file://（R8）与 [[双链]]（R9），
    # 对 `[文案](相对/绝对路径.md)` 这类标准 Markdown 链接完全无校验，导致
    # `../200_Knowledge/xxx.md`（少跳一级）死链在门禁全绿的情况下交付出去。
    # 现统一校验：相对路径按文档所在目录解析、绝对路径直查、%20 自动解码、剥离 :行号 伪影。
    for m in re.finditer(r"(?<!!)\[([^\]\n]*)\]\(([^)\s]+)\)", scan):
        raw = m.group(2).strip()
        if raw.startswith("<") and raw.endswith(">"):
            raw = raw[1:-1]
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", raw):
            continue  # http/https/mailto 等外部协议，不校验
        if raw.startswith("#"):
            continue  # 纯锚点
        target = urllib.parse.unquote(raw)
        target = re.sub(r":\d+$", "", target)     # 剥离 :行号
        target = target.split("#")[0].strip()      # 剥离锚点
        if not target:
            continue
        full = target if os.path.isabs(target) else os.path.normpath(os.path.join(base, target))
        if not os.path.exists(full):
            hint = ""
            if not os.path.isabs(target) and target.startswith("../"):
                hint = "（相对路径层级疑似少跳一级，注意文档位于 100_Projects/需求分析/ 时引用库根需 ../../）"
            problems.append(("R12", "P1",
                             f"Markdown 链接指向不存在文件: {raw} → 解析为 {full}{hint}"))

    # ---- R14~R21 用户固化规则机器兜底（2026-12-27 新增，R19 2026-12-28，R20/R21 2026-12-29）----
    # 原则：每条规则按「用户固化日期」门控，仅约束 created ≥ 生效日的文档，存量不追溯
    # （对齐 AGENTS.md「只约束新增」与 R13 「避免全库误伤」口径）。无 created 视为新文档。
    problems.extend(check_user_hardened_rules(text, bounds, name))

    # ---- R10 六段闭环交付完整性（P0，2026-11-20 新增，借鉴 universal-requirement-review「发送前强制检查」）----
    # 校验文档是否达到"可一次交付"的六段完整闭环：一需求背景/二需求内容/三技术实现/四需求矛盾审计/
    # 评审纪要/相关链接。任一缺段即非冻结完整版，不得作为最终交付。
    R10_SECTIONS = [
        ("一、需求背景", r"^#{1,4}\s*(\*\*)?一、需求背景(\*\*)?\s*$"),
        ("二、需求内容", r"^#{1,4}\s*(\*\*)?二、需求内容(\*\*)?\s*$"),
        ("三、技术实现", r"^#{1,4}\s*(\*\*)?三、技术实现(\*\*)?\s*$"),
        ("四、需求矛盾", r"^#{1,4}\s*(\*\*)?四、.*(?:矛盾|审计|漏洞|风险)(\*\*)?\s*$"),
        ("评审纪要", r"^#{1,4}\s*(\*\*)?评审纪要(\*\*)?\s*$"),
        ("相关链接", r"^#{1,4}\s*(\*\*)?相关链接(\*\*)?\s*$"),
    ]
    for secname, ptn in R10_SECTIONS:
        if not re.search(ptn, text, re.M):
            # 「四章」允许名为 矛盾/审计/漏洞/风险 任一，已由正则宽匹配；缺失即报
            problems.append(("R10", "P0", f"交付完整性缺失章节: {secname}（六段闭环未齐，不得作为最终交付）"))
    # 三技术实现需含（四）伪代码 或（一）业务逻辑 等小节，避免空壳
    if re.search(r"^#{1,4}\s*(\*\*)?三、技术实现(\*\*)?\s*$", text, re.M):
        has_sub = re.search(r"^#{5,6}\s*[（(][一二三四五六][）)].*($|\n)", text, re.M)
        if not has_sub:
            problems.append(("R10", "P0", "交付完整性：三、技术实现 无（一）~（四）子小节（章节空洞）"))
    # 标题下严禁「需求概要/元信息」引用块（三道硬约束 2）
    # 定位正文标题 = 第一个以 # 开头的标题行（front matter 块之后的 `# 标题`，而非首行的 front matter `---`）
    title_line = ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# "):
            title_line = line
            break
    if title_line.startswith("# "):
        after_title = text[text.find(title_line) + len(title_line):]
        if re.search(r"^\s*>\s*\*\*需求(?:编号|来源)\*\*", after_title, re.M):
            problems.append(("R10", "P0", "标题下存在「需求概要/元信息」引用块（三道硬约束 2，应删除）"))

    # ---- R11 原文指纹锚点（P1，2026-12-03 新增，锚点①）----
    # source_hash 为选填：存量文档无该字段 → 静默跳过（不阻断，避免全库误报）；
    # 声明了则校验 64 位 hex 且与当前一二章正文实际 hash 比对，不一致=原文被改写/
    # --force 未真正覆盖（P0#2）。值用 --emit-hash 计算。--fix 不自动改写 source_hash，
    # 因其正确值须由平台原文决定，脚本无权用「本地当前内容」覆盖基线。
    m_sh = re.search(r"^source_hash:\s*\"?([^\"\n]+?)\"?\s*$", text, re.M)
    if m_sh:
        declared = m_sh.group(1).strip()
        actual_hash, _ = source_chapters_fingerprint(text)
        if not re.fullmatch(r"[0-9a-fA-F]{64}", declared):
            problems.append(("R11", "P1",
                             f"source_hash 格式非法: {declared[:24]}…（应为 64 位 sha256 hex，用 --emit-hash 生成）"))
        elif actual_hash is None:
            problems.append(("R11", "P1",
                             "已声明 source_hash 但未能定位「一、需求背景 / 三、技术实现」章节，无法校对指纹"))
        elif declared.lower() != actual_hash.lower():
            problems.append(("R11", "P1",
                             f"source_hash 与当前一、二章正文不符（声明 {declared[:12]}… / 实际 {actual_hash[:12]}…）"
                             "——原文可能被本地改写或 --force 未真正覆盖平台原文（P0#2），请核对；"
                             "确认无误后用 --emit-hash 重算写回"))
        # 一致 → 无声通过

    return problems


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    fix = "--fix" in sys.argv
    emit_hash = "--emit-hash" in sys.argv
    if len(args) < 1:
        print(__doc__)
        sys.exit(2)
    target = args[0]

    # --emit-hash：输出一、二章正文 sha256，供写入 front matter source_hash（锚点①）
    if emit_hash:
        if not os.path.isfile(target):
            print(f"[IO] 文件不存在: {target}")
            sys.exit(2)
        h, _ = source_chapters_fingerprint(load(target))
        if h is None:
            print("[R11] 未能定位「一、需求背景 / 三、技术实现」章节，无法计算指纹")
            sys.exit(2)
        print(h)
        sys.exit(0)
    files = []
    if os.path.isdir(target):
        for root, _, fs in os.walk(target):
            for f in fs:
                if f.endswith(".md"):
                    files.append(os.path.join(root, f))
    else:
        files = [target]

    all_pass = True
    for path in sorted(files):
        try:
            probs = check_file(path, fix=fix)
        except FileNotFoundError:
            print(f"[IO] 文件不存在: {path}")
            all_pass = False
            continue
        display = path if not os.path.isabs(path) else os.path.relpath(path, "/")
        if probs:
            # 统计失败：已修复项（--fix）不计为失败
            if any(not _is_fixed(p) for p in probs):
                all_pass = False
            print(f"== {display} ==")
            for rule, level, desc in probs:
                print(f"  [{rule} {level}] {desc}")
        else:
            print(f"== {display} == 全部通过 ✓")
        if len(files) == 1:
            txt = load(path)
            has_tax_tag = bool(re.search(r"tags:\s*\[[^\]]*\/[^\]]*\]", txt))
            has_candidate = "🔖 沉淀候选" in txt
            if not has_tax_tag and not has_candidate:
                print("  [WIKI INFO] 钩子 B 提示：未含 一级/二级 业务标签与「🔖 沉淀候选」；若本次产出跨需求通用规则，请在 tags 与四章前补充（单点事实可忽略）。")
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
