#!/usr/bin/env bash
# 一键复跑本题的全部本地验证：后端 pytest + 黄金样例走查 + 讨论功能走查 + 前端类型检查/构建
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/backend/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="/opt/python-3.12/bin/python3"; fi
export PATH="/opt/node-22/bin:$PATH"

echo "== [1/4] 后端 pytest（24 个用例：并发席位/权限/撤稿/换人/安全隔离 + 讨论准入/可见性/举报申辩/更正） =="
cd "$ROOT/backend"
"$PY" -m pytest tests/ -q

echo
echo "== [2/4] 黄金样例端到端走查（73 项断言，逐日评审剧本） =="
"$PY" "$ROOT/scripts/walkthrough.py" | tail -6

echo
echo "== [3/4] 文章讨论与值班办理走查（黄金 73 + 讨论 60 = 133 项断言；含 19:00/19:10/次日09:00 时序与读者时间线脱敏） =="
"$PY" "$ROOT/scripts/discussion_walkthrough.py" | grep -E "讨论演示世界|讨论剧本完成|讨论走查总计|FAIL|AssertionError" | tail -8

echo
echo "== [4/4] 前端 TypeScript 严格检查 + 生产构建 =="
cd "$ROOT/frontend"
npm run build

echo
echo "VERIFY_ALL_OK: pytest / golden walkthrough / discussion walkthrough / frontend build 全部通过"
