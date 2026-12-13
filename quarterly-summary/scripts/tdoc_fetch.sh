#!/usr/bin/env bash
# 腾讯文档在线表格一键读取（quarterly-summary 专项补充用）
# 用法：bash tdoc_fetch.sh <file_id> [输出路径]
#   例：bash tdoc_fetch.sh DS2hBcE5hVWpJdXJs /tmp/qfii.json
# 输出：JSON 保存到输出路径（默认 /tmp/tdoc_<file_id>_content.json），并打印工作表结构摘要。
# 依赖：mcporter + tencent-docs 技能（鉴权需 READY，见 setup.sh tdoc_check_and_start_auth）。
set -euo pipefail

FILE_ID="${1:?用法: bash tdoc_fetch.sh <file_id> [output_path]}"
OUT="${2:-/tmp/tdoc_${FILE_ID}_content.json}"
TDOC_SKILL="/Users/wujin/.workbuddy/skills/tencent-docs"

# 1) 动态探测企业代理（scutil 优先，回退已知企业代理；勿用沙箱注入的 127.0.0.1 代理，对该域名 502）
HP="$(scutil --proxy 2>/dev/null | awk '/HTTPProxy :/{print $3; exit}' || true)"
PP="$(scutil --proxy 2>/dev/null | awk '/HTTPPort :/{print $3; exit}' || true)"
if [ -z "$HP" ]; then HP="172.16.0.11"; PP="3128"; fi
PROXY="http://${HP}:${PP:-3128}"

# 2) 读取（企业代理 + NODE_USE_ENV_PROXY 缺一不可；每个 Bash 调用是新 shell，变量须写在同一命令里）
if ! (cd "$TDOC_SKILL" && \
      NODE_USE_ENV_PROXY=1 \
      HTTP_PROXY="$PROXY" HTTPS_PROXY="$PROXY" \
      http_proxy="$PROXY" https_proxy="$PROXY" \
      mcporter call tencent-docs get_content --args "{\"file_id\": \"${FILE_ID}\"}" \
      > "$OUT" 2>/dev/null); then
  echo "❌ 读取失败。检查鉴权：bash $TDOC_SKILL/setup.sh tdoc_check_and_start_auth；检查代理：$PROXY" >&2
  exit 1
fi

# 3) 结果校验：语义判断 content 是否非空（勿 grep '"error"' —— get_content 正常返回也带空 error 字段，会误报）
if ! python3 - "$OUT" <<'PY'
import json, sys
ok = False
try:
    d = json.load(open(sys.argv[1]))
    c = d.get('content')
    ok = isinstance(c, str) and len(c.strip()) > 0
except Exception:
    ok = False
sys.exit(0 if ok else 1)
PY
then
  echo "❌ 输出异常（content 为空或 JSON 无效）。检查鉴权：bash $TDOC_SKILL/setup.sh tdoc_check_and_start_auth；代理：$PROXY" >&2
  head -c 400 "$OUT" >&2 2>/dev/null || true
  exit 1
fi

echo "✅ 内容已保存: $OUT ($(wc -c < "$OUT" | tr -d ' ') bytes)  代理: $PROXY"

# 4) 工作表结构摘要（供 agent 决定补充策略；大数据不整表进上下文）
python3 - "$OUT" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
    c = d.get('content', str(d))
except Exception as e:
    print(f"⚠️ JSON 解析失败: {e}")
    sys.exit(0)
lines = c.split('\n')
tbl_rows = sum(1 for l in lines if l.strip().startswith('|'))
print(f"content {len(c)} 字符，表格行 {tbl_rows}")
print("子表标记（疑似）:")
for i, l in enumerate(lines):
    s = l.strip()
    if s.startswith('|') and s.count('|') <= 2 and len(s) < 30:
        print(f"  L{i}: {s}")
PY
