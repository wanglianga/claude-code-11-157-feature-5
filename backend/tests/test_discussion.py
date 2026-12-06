"""文章讨论与编辑值班办理的规则测试（feature-5）。

夹具 client/T 已由 conftest 播种基础世界并在 TestClient 启动时幂等写入
讨论演示世界（ART-J2026-001 + T1–T5 预置场景）。
"""
import pytest

from tests.helpers import H, api


ART = 1


def tree_nodes(client, tok: str, article_id: int = ART) -> dict[int, dict]:
    data = api(client, "GET", f"/api/discussion/articles/{article_id}/tree", tok).json()
    out: dict[int, dict] = {}

    def walk(ns):
        for n in ns:
            out[n["id"]] = n
            walk(n.get("children", []))
    walk(data["roots"])
    return out


def post(client, tok: str, payload: dict, expect: int = 201):
    return api(client, "POST", f"/api/discussion/articles/{ART}/posts", tok, json=payload, expect=expect)


def test_reader_accounts_and_public_article_sample(client, T):
    for u in ("reader_su", "reader_lu", "reader_jiang", "reader_meng"):
        assert T[u]["user"]["role"] == "reader"
    arts = api(client, "GET", "/api/discussion/articles", T["reader_su"]["token"]).json()["articles"]
    art = next(a for a in arts if a["code"] == "ART-J2026-001")
    assert art["manuscript_id"] == 1 and art["paragraph_count"] == 12
    detail = api(client, "GET", f"/api/discussion/articles/{ART}", T["reader_su"]["token"]).json()
    assert [p["para_no"] for p in detail["paragraphs"]] == [f"P{i:02d}" for i in range(1, 13)]
    assert detail["admission_mode"] == "pre_moderation"
    meta = api(client, "GET", "/api/discussion/meta", T["reader_su"]["token"]).json()
    assert "先审后发" in meta["mode_label"] and meta["duty_hours"] == "每日 09:00–17:00"


def test_all_posts_require_review_and_markers_are_flagged(client, T):
    tok_su = T["reader_su"]["token"]
    r = post(client, tok_su, {"content": "我有一条方法问题想请教作者，关于样本量。"})
    p = r.json()["post"]
    assert p["status"] == "pending"
    assert p["rule_flags"] == []
    assert p["id"] not in tree_nodes(client, tok_su)

    # 明确禁发标记 + 手机号：服务端确定性命中，但仍进入同一先审队列
    r2 = post(client, T["reader_meng"]["token"],
              {"content": "联系我 13912345678，〔禁发：公开电话〕"})
    p2 = r2.json()["post"]
    codes = {f["code"] for f in p2["rule_flags"]}
    assert "marker_phone" in codes and "phone_number" in codes
    assert p2["status"] == "pending"

    # 编辑队列可见并通过第一条
    queue = api(client, "GET", "/api/discussion/editor/posts?status=pending",
                T["editor_chen"]["token"]).json()["posts"]
    assert any(x["id"] == p["id"] for x in queue)
    api(client, "POST", f"/api/discussion/editor/posts/{p['id']}/approve",
        T["editor_chen"]["token"], json={"note": "通过"})
    nodes = tree_nodes(client, tok_su)
    assert p["id"] in nodes and nodes[p["id"]]["status"] == "public"
    # 作者本人收到公开提醒
    inbox = api(client, "GET", "/api/discussion/inbox", tok_su).json()["notices"]
    assert any(n["kind"] == "post_approved" and n["ref_id"] == p["id"] for n in inbox)


def test_timing_scenario_records_exact_windows_and_reminders(client, T):
    """19:00 合法问题 / 19:10 保密跟帖 / 次日 09:00 处理：方案A 的精确时序。"""
    secret = "TEST_TIMING_SECRET_7F3A"
    api(client, "POST", "/api/demo/clock/advance", T["chief_zhou"]["token"],
        json={"to": "2026-03-10T19:00:00"})
    p08 = api(client, "GET", f"/api/discussion/articles/{ART}", T["reader_su"]["token"]).json()
    p08 = next(p for p in p08["paragraphs"] if p["para_no"] == "P08")

    q = post(client, T["reader_su"]["token"], {
        "content": "时序测试：r=0.62 相关能否支持因果解释？",
        "cite_paragraph_id": p08["id"], "cite_quote": "实验结果显示，标注完备度与理解正确率显著正相关（r=0.62）。",
    }).json()["post"]
    assert q["created_at"] == "2026-03-10T19:00:00" and q["status"] == "pending"

    api(client, "POST", "/api/demo/clock/advance", T["chief_zhou"]["token"],
        json={"to": "2026-03-10T19:10:00"})
    leak = post(client, T["reader_lu"]["token"], {
        "content": f"跟帖透露人工才能辨认的保密意见：【给编辑的保密意见 {secret}】审稿人个人倾向大修。",
        "parent_id": q["id"],
    }).json()["post"]
    assert leak["rule_flags"] == []  # 无虚构禁发标记，规则不识别 → 人工判断样本
    assert leak["status"] == "pending"

    # 公开树在处理前两者均不可见，且无保密串
    blob = str(api(client, "GET", f"/api/discussion/articles/{ART}/tree",
                   T["reader_su"]["token"]).json())
    assert secret not in blob and q["id"] not in tree_nodes(client, T["reader_su"]["token"])

    api(client, "POST", "/api/demo/clock/advance", T["chief_zhou"]["token"],
        json={"to": "2026-03-11T09:00:00"})
    api(client, "POST", f"/api/discussion/editor/posts/{q['id']}/approve",
        T["editor_chen"]["token"], json={"note": "合法问题"})
    api(client, "POST", f"/api/discussion/editor/posts/{leak['id']}/reject",
        T["editor_chen"]["token"], json={"reason": "披露未公开保密审稿片段，人工判定违规，从未公开"})

    audit = api(client, "GET", f"/api/discussion/editor/audit/{ART}",
                T["editor_chen"]["token"]).json()
    aq = next(p for p in audit["posts"] if p["id"] == q["id"])
    al = next(p for p in audit["posts"] if p["id"] == leak["id"])
    assert len(aq["intervals"]) == 1
    assert aq["intervals"][0]["visible_from"] == "2026-03-11T09:00:00"
    assert aq["intervals"][0]["visible_to"] is None
    from datetime import datetime
    waited = datetime.fromisoformat(aq["intervals"][0]["visible_from"]) - datetime.fromisoformat(q["created_at"])
    assert waited.total_seconds() == 14 * 3600
    assert al["intervals"] == []  # 违规不出现

    # 提醒投递台账：两名值班编辑收件箱都有排队提醒
    queued = [n for n in audit["notices"] if n["kind"] == "post_queued" and n["ref_id"] in (q["id"], leak["id"])]
    recipients = {n["recipient_name"] for n in queued}
    assert {"陈砚秋", "顾怀瑾"} <= recipients
    su_inbox = api(client, "GET", "/api/discussion/inbox", T["reader_su"]["token"]).json()["notices"]
    lu_inbox = api(client, "GET", "/api/discussion/inbox", T["reader_lu"]["token"]).json()["notices"]
    assert any(n["kind"] == "post_approved" and n["ref_id"] == q["id"] for n in su_inbox)
    assert any(n["kind"] == "post_rejected" and n["ref_id"] == leak["id"] and secret not in n["title"]
               for n in lu_inbox)

    # 处理后公开树有 q 无 leak，且全树无保密串
    nodes = tree_nodes(client, T["reader_su"]["token"])
    assert q["id"] in nodes and leak["id"] not in nodes
    assert secret not in str(api(client, "GET", f"/api/discussion/articles/{ART}/tree",
                                 T["reader_su"]["token"]).json())


def test_author_marker_only_for_article_author_table(client, T):
    # 真正作者 linzy 的答复 → 标记
    lp = post(client, T["linzy"]["token"],
              {"content": "作者逐项答复测试：分析单位为图表层。"}).json()["post"]
    api(client, "POST", f"/api/discussion/editor/posts/{lp['id']}/approve",
        T["editor_chen"]["token"], json={"note": "作者答复"})
    node = tree_nodes(client, T["reader_su"]["token"])[lp["id"]]
    assert node["author_verified"] is True and node["author_badge"] == "作者答复"

    # 审稿账号 rev_wang 冒认作者：审看通过也无标记
    wp = post(client, T["rev_wang"]["token"],
              {"content": "我是本文作者林知远，我来说明结论无误。"}).json()["post"]
    assert any(f["code"] == "impersonation_claim" for f in wp["rule_flags"])
    api(client, "POST", f"/api/discussion/editor/posts/{wp['id']}/approve",
        T["editor_chen"]["token"], json={"note": "普通评论通过"})
    wnode = tree_nodes(client, T["reader_su"]["token"])[wp["id"]]
    assert wnode["author_verified"] is False
    assert "作者表" in wnode["identity_notice"]

    # 普通读者无标记
    sp = post(client, T["reader_su"]["token"],
              {"content": "普通读者提问测试。"}).json()["post"]
    api(client, "POST", f"/api/discussion/editor/posts/{sp['id']}/approve",
        T["editor_chen"]["token"], json={"note": "通过"})
    assert tree_nodes(client, T["reader_su"]["token"])[sp["id"]]["author_verified"] is False


def test_report_scope_self_and_others_and_editor_evidence(client, T):
    # 江离发一帖并公开
    hp = post(client, T["reader_jiang"]["token"], {"content": "举报范围测试帖：方法疑问。"})
    hid = hp.json()["post"]["id"]
    api(client, "POST", f"/api/discussion/editor/posts/{hid}/approve",
        T["editor_chen"]["token"], json={"note": "通过"})

    # 苏晚晴举报他人帖 + 私密证明 + 申请暂停
    rr = api(client, "POST", f"/api/discussion/posts/{hid}/reports", T["reader_su"]["token"], json={
        "category": "confidential", "reason_detail": "疑似转述保密审稿意见，请暂停判断。",
        "evidence_text": "举报人私密证明：仅授权编辑可见的材料描述 XYZ。", "pause_requested": True,
    }, expect=201).json()["report"]
    rid = rr["id"]
    assert rr["status"] == "open"
    assert hid not in tree_nodes(client, T["reader_su"]["token"])  # 已暂隐

    # 陆知行举报自己的帖子
    own = post(client, T["reader_lu"]["token"], {"content": "自我举报测试帖。"})
    own_id = own.json()["post"]["id"]
    api(client, "POST", f"/api/discussion/editor/posts/{own_id}/approve",
        T["editor_chen"]["token"], json={"note": "通过"})
    self_r = api(client, "POST", f"/api/discussion/posts/{own_id}/reports",
                 T["reader_lu"]["token"], json={
                     "category": "other", "reason_detail": "我怀疑引用版本有误，自我核查。",
                 }, expect=201).json()["report"]
    assert self_r["self_reported"] is True

    # 可见范围隔离
    su_ids = {r["id"] for r in api(client, "GET", "/api/discussion/my/reports",
                                   T["reader_su"]["token"]).json()["reports"]}
    lu_ids = {r["id"] for r in api(client, "GET", "/api/discussion/my/reports",
                                   T["reader_lu"]["token"]).json()["reports"]}
    assert rid in su_ids and self_r["id"] not in su_ids
    assert self_r["id"] in lu_ids and rid not in lu_ids

    # 举报 DTO 不含他人私密证明给普通举报人：苏看自己的举报含自己 evidence；
    # 陆看不到苏的举报；编辑可见全部证据与举报人身份
    ed = api(client, "GET", "/api/discussion/editor/reports", T["editor_chen"]["token"]).json()["reports"]
    target = next(r for r in ed if r["id"] == rid)
    assert target["evidence_text"].startswith("举报人私密证明")
    assert target["reporter"]["username"] == "reader_su"

    # 权限：读者不能访问编辑队列/审计/处置
    api(client, "GET", "/api/discussion/editor/reports", T["reader_su"]["token"], expect=403)
    api(client, "GET", f"/api/discussion/editor/audit/{ART}", T["reader_su"]["token"], expect=403)
    api(client, "POST", f"/api/discussion/editor/posts/{hid}/restore", T["reader_su"]["token"],
        json={"note": "x"}, expect=403)
    # 未登录 401
    api(client, "GET", f"/api/discussion/articles/{ART}/tree", None, expect=401)


def test_hide_duplicate_defense_restore_preserves_identity_and_order(client, T):
    hp = post(client, T["reader_jiang"]["token"], {"content": "暂隐闭环测试唯一内容 ALPHA-9182。"})
    hid = hp.json()["post"]["id"]
    api(client, "POST", f"/api/discussion/editor/posts/{hid}/approve",
        T["editor_chen"]["token"], json={"note": "通过"})

    rr = api(client, "POST", f"/api/discussion/posts/{hid}/reports", T["reader_su"]["token"], json={
        "category": "abuse", "reason_detail": "需要核查的争议内容。", "pause_requested": True,
    }, expect=201).json()["report"]
    rid = rr["id"]

    # 暂隐期间重复投稿 → 409 结构化错误
    dup = api(client, "POST", f"/api/discussion/articles/{ART}/posts", T["reader_jiang"]["token"],
              json={"content": "暂隐闭环测试唯一内容 ALPHA-9182。"}, expect=409)
    assert dup.json()["code"] == "duplicate_post"
    assert dup.json()["existing_post_id"] == hid

    # 非发帖者不能申辩
    api(client, "POST", f"/api/discussion/reports/{rid}/defense", T["reader_su"]["token"],
        json={"content": "我不是发帖者，试图申辩。"}, expect=403)
    # 发帖者补证申辩
    api(client, "POST", f"/api/discussion/reports/{rid}/defense", T["reader_jiang"]["token"], json={
        "content": "内容为正常方法讨论，附公开来源说明，申请恢复。", "evidence_text": "虚构笔记"}, expect=201)

    # 编辑判定不成立并恢复
    api(client, "POST", f"/api/discussion/editor/reports/{rid}/resolve", T["editor_chen"]["token"], json={
        "verdict": "dismissed", "post_action": "restore", "note": "申辩成立，恢复原帖"})

    mine = api(client, "GET", "/api/discussion/my/posts", T["reader_jiang"]["token"]).json()["posts"]
    hmine = next(p for p in mine if p["id"] == hid)
    assert hmine["status"] == "public"
    assert len(hmine["intervals"]) == 2  # 公开→闭合；再公开
    nodes = tree_nodes(client, T["reader_jiang"]["token"])
    assert hid in nodes and nodes[hid]["id"] == hid
    # 重复投稿没有产生新行
    assert sum(1 for p in mine if "ALPHA-9182" in p["content"]) == 1


def test_removed_parent_placeholder_keeps_legal_replies(client, T):
    nodes = tree_nodes(client, T["reader_su"]["token"])
    tomb = nodes[7]  # curated-abuse-parent
    assert tomb["kind"] == "tombstone" and tomb["content"] is None
    assert "住址" in tomb["removed_reason"]
    assert nodes[8]["parent_id"] == 7 and nodes[9]["parent_id"] == 8
    # 普通读者任何公开接口都拿不到原内容
    blob = str(api(client, "GET", f"/api/discussion/articles/{ART}/tree",
                   T["reader_su"]["token"]).json())
    assert "302 室" not in blob and "学术骗子" not in blob
    # 授权编辑的审计台账保留原内容与处置记录
    audit = api(client, "GET", f"/api/discussion/editor/audit/{ART}",
                T["editor_chen"]["token"]).json()
    p7 = next(p for p in audit["posts"] if p["id"] == 7)
    assert "302 室" in p7["content"] and p7["status"] == "removed"
    actions = [a for a in audit["actions"] if a["post_id"] == 7 and a["action"] == "remove"]
    assert actions and actions[0]["actor_name"] == "陈砚秋"


def test_correction_updates_current_text_but_keeps_old_quote(client, T):
    detail = api(client, "GET", f"/api/discussion/articles/{ART}", T["linzy"]["token"]).json()
    p11 = next(p for p in detail["paragraphs"] if p["para_no"] == "P11")
    old_quote = "不应仅因视觉相似而要求合并，而应判断其论证职能是否重复。"
    cp = post(client, T["reader_su"]["token"], {
        "content": "引用第11段：关于是否合并图表的判断标准，想请作者再展开。",
        "cite_paragraph_id": p11["id"], "cite_quote": old_quote,
    }).json()["post"]
    cpid = cp["id"]
    api(client, "POST", f"/api/discussion/editor/posts/{cpid}/approve",
        T["editor_chen"]["token"], json={"note": "通过"})

    new_text = p11["content"] + "（测试更正：补充“以论证职能是否重复为唯一合并判据”的表述。）"
    cr = api(client, "POST", f"/api/discussion/articles/{ART}/corrections", T["linzy"]["token"],
             json={"paragraph_id": p11["id"], "proposed_text": new_text, "reason": "测试更正"},
             expect=201).json()["correction"]
    assert cr["status"] == "pending"
    api(client, "POST", f"/api/discussion/editor/corrections/{cr['id']}/review",
        T["editor_chen"]["token"], json={"decision": "approved", "note": "核准"})

    art2 = api(client, "GET", f"/api/discussion/articles/{ART}", T["reader_su"]["token"]).json()
    p11_now = next(p for p in art2["paragraphs"] if p["para_no"] == "P11")
    assert "测试更正" in p11_now["content"]
    node = tree_nodes(client, T["reader_su"]["token"])[cpid]
    cite = node["cite_paragraph"]
    assert cite["cited_quote"] == old_quote
    assert "测试更正" not in cite["cited_quote"]
    assert cite["correction_notice"] and cite["correction"]["status"] == "approved"
    # 引用者收到提醒
    inbox = api(client, "GET", "/api/discussion/inbox", T["reader_su"]["token"]).json()["notices"]
    assert any(n["kind"] == "paragraph_corrected" and n["ref_id"] == p11["id"] for n in inbox)
    # 非作者申请更正 403
    api(client, "POST", f"/api/discussion/articles/{ART}/corrections", T["reader_su"]["token"],
        json={"paragraph_id": p11["id"], "proposed_text": "越权更正文本足够长。", "reason": "x"}, expect=403)


def test_inbox_unread_and_mark_read(client, T):
    data = api(client, "GET", "/api/discussion/inbox", T["editor_chen"]["token"]).json()
    assert data["unread"] >= 1
    nid = data["notices"][0]["id"]
    api(client, "POST", f"/api/discussion/inbox/{nid}/read", T["editor_chen"]["token"])
    unread = api(client, "GET", "/api/discussion/inbox/unread-count",
                 T["editor_chen"]["token"]).json()["unread"]
    assert unread == data["unread"] - 1
    api(client, "POST", "/api/discussion/inbox/read-all", T["editor_chen"]["token"], json={"all": True})
    assert api(client, "GET", "/api/discussion/inbox/unread-count",
               T["editor_chen"]["token"]).json()["unread"] == 0
    # 不能读别人的提醒
    other = api(client, "GET", "/api/discussion/inbox", T["editor_gu"]["token"]).json()["notices"][0]["id"]
    api(client, "POST", f"/api/discussion/inbox/{other}/read", T["reader_su"]["token"], expect=404)


def test_editor_queue_actions_require_editor_role(client, T):
    # reader 不能操作任何编辑端点
    pid = post(client, T["reader_su"]["token"], {"content": "权限测试帖 PERM-551。"}).json()["post"]["id"]
    api(client, "POST", f"/api/discussion/editor/posts/{pid}/approve",
        T["reader_su"]["token"], json={"note": "x"}, expect=403)
    api(client, "GET", "/api/discussion/editor/overview", T["reader_su"]["token"], expect=403)
    # 编辑驳回必须给原因
    api(client, "POST", f"/api/discussion/editor/posts/{pid}/reject",
        T["editor_chen"]["token"], json={"reason": ""}, expect=422)
    # 正常驳回
    r = api(client, "POST", f"/api/discussion/editor/posts/{pid}/reject",
            T["editor_chen"]["token"], json={"reason": "测试驳回原因"})
    assert r.json()["post"]["status"] == "rejected"
    assert pid not in tree_nodes(client, T["reader_su"]["token"])
