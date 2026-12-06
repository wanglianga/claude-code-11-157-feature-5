#!/usr/bin/env python3
"""对正在运行的 uvicorn 服务（真实 HTTP）执行讨论功能剧本（app.discussion_scenario）。

用法：
  1) 启动服务（首次启动会自动播种基础样例 + 讨论演示世界）：
     cd backend && JOURNAL_DB_PATH=data/live_disc.db .venv/bin/python -m uvicorn app.main:app --port 8010
  2) python scripts/live_discussion_walkthrough.py http://127.0.0.1:8010

说明：与 scripts/discussion_walkthrough.py（ASGI TestClient，含黄金评审剧本）不同，
本脚本直接驱动已运行的服务；要求服务库已由启动事件播种讨论世界（默认启动即播种）。
"""
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.scenario import Flow  # noqa: E402
from app.discussion_scenario import run_discussion_flow  # noqa: E402


class LiveClient:
    """适配 scenario.Flow 使用的 TestClient 接口（request/post + Response）。"""

    def __init__(self, base_url: str):
        self._c = httpx.Client(base_url=base_url, timeout=60.0)

    def request(self, method: str, path: str, **kwargs):
        return self._c.request(method, path, **kwargs)

    def post(self, path: str, **kwargs):
        return self._c.post(path, **kwargs)


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010"
    client = LiveClient(base)
    f = Flow(client, log=print)
    for u in ["linzy", "editor_chen", "editor_gu", "chief_zhou", "rev_wang"]:
        f.login(u)
    run_discussion_flow(f, log=print)
    failed = [c for c in f.checks if not c["ok"]]
    print(f"\nLIVE HTTP 讨论走查：{len(f.checks)} 项检查，失败 {len(failed)} 项。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
