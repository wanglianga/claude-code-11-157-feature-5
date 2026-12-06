#!/usr/bin/env python3
"""讨论功能端到端走查：独立 SQLite + FastAPI TestClient。

顺序：播种基础世界 → 跑黄金评审剧本（J2026-001 到达已录用）→
播种讨论演示世界（T1–T5 预置场景）→ 跑讨论剧本（19:00 时序等全部断言）。

用法：
    cd /workspace/157-feature-5/backend && .venv/bin/python ../scripts/discussion_walkthrough.py
"""
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

DB_FILE = BACKEND / "data" / "discussion_walkthrough.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(DB_FILE) + suffix)
    if p.exists():
        p.unlink()

os.environ["JOURNAL_DB_PATH"] = str(DB_FILE)

from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal, configure_engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.scenario import run_golden_flow  # noqa: E402
from app.seed import seed_all  # noqa: E402
from app.discussion_seed import seed_discussion_world  # noqa: E402
from app.discussion_scenario import run_discussion_flow  # noqa: E402


def main() -> int:
    configure_engine(str(DB_FILE))
    init_db()
    db = SessionLocal()
    seed_all(db)
    db.close()

    with TestClient(app) as client:
        # 注意：TestClient 启动事件会幂等播种基础+讨论世界；这里先跑黄金剧本，
        # 再显式确保讨论世界已按“已录用稿件”上下文播种（幂等跳过或补齐）。
        f = run_golden_flow(client, log=print)
        db = SessionLocal()
        info = seed_discussion_world(db)
        db.close()
        print(f"\n讨论演示世界：{info}")
        run_discussion_flow(f, log=print)

    failed = [c for c in f.checks if not c["ok"]]
    print(f"\n讨论走查总计 {len(f.checks)} 项检查，失败 {len(failed)} 项。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
