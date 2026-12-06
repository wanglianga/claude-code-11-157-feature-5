"""讨论功能端到端回归：黄金评审剧本（到达已录用）→ 讨论剧本 128 项断言。

与 scripts/discussion_walkthrough.py 共用 app.discussion_scenario.run_discussion_flow，
确保“挂在主任务已接收稿件上的公开文章样本”在真实黄金流程之后依然完整成立。
"""
from app.discussion_scenario import run_discussion_flow
from app.scenario import run_golden_flow


def test_discussion_full_flow_after_golden_accepted(client):
    # 启动事件已幂等播种讨论演示世界；先跑黄金剧本把 J2026-001 带到 accepted
    f = run_golden_flow(client, log=lambda *_args, **_kw: None)
    assert f.author_detail()["status"] == "accepted"

    flow = run_discussion_flow(f, log=lambda *_args, **_kw: None)
    failed = [c for c in flow.checks if not c["ok"]]
    assert not failed, f"讨论剧本失败项：{[c['name'] for c in failed]}"
    # 黄金 73 + 讨论 55 左右
    assert len(flow.checks) >= 120
