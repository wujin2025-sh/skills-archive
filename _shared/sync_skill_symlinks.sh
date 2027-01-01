#!/usr/bin/env bash
# 将 /Users/wujin/.workbuddy/skills 作为唯一权威技能目录，同步软链接到所有其他 Agent 技能目录并清理失效死软链
set -e

WB="/Users/wujin/.workbuddy/skills"
TARGETS=(
  "/Users/wujin/.claude/skills"
  "/Users/wujin/.codex/skills"
  "/Users/wujin/.cursor/skills"
)

for agent_dir in "${TARGETS[@]}"; do
  [ -d "$agent_dir" ] || continue
  removed=0
  added=0
  for p in "$agent_dir"/*; do
    if [ -L "$p" ] && [ ! -e "$p" ]; then
      rm -f "$p"
      removed=$((removed+1))
    fi
  done
  for s in "$WB"/*; do
    b=$(basename "$s")
    [ -d "$s" ] || continue
    case "$b" in _shared|common|.*) continue ;; esac
    if [ ! -e "$agent_dir/$b" ] && [ ! -L "$agent_dir/$b" ]; then
      ln -s "$s" "$agent_dir/$b"
      added=$((added+1))
    fi
  done
  echo "[sync] $agent_dir: removed=$removed broken symlinks, added=$added symlinks"
done
