"""讨论功能端到端剧本（与 scripts/discussion_walkthrough.py、pytest 共用）。

前置：调用方已跑通 run_golden_flow（J2026-001 到达已录用）并播种
discussion_seed.seed_discussion_world（T1–T5 预置世界）。

本剧本用真实 HTTP 调用驱动并断言：
- 采用“先审后发”：19:00 合法问题与 19:10 人工才能辨认的保密跟帖都先进队列；
  次日 09:00 值班处理——合法问题等待 14 小时后公开（记录可见起点），
  保密跟帖被人工驳回、从未公开（无可见区间）；提醒投递到 editor_chen/editor_gu 收件箱。
- 举报暂停 → 暂隐 → 暂隐期间重复投稿 409 → 补证申辩 → 恢复原帖（同 id、原顺序、新区间）。
- 匿名审稿账号冒认作者：通过审看也不获得作者标记。
- 举报自己/他人的可见范围隔离、编辑专属证据与审计台账。
- 段落更正后旧引用保留发言当时原文并提示现文变化。
"""
from datetime import datetime

from app.scenario import SECRET_WANG


CANON_Q = (
    "（19时值班时序演练）第8段 r=0.62 与理解正确率的正相关能否解读为因果？"
    "图表层（n=486）与被试层（n=18）的数据如何对应？"
)
CANON_Q_ITEM = "r=0.62 的相关是相关关系还是可以支持因果解释？"
CANON_LEAK = (
    "（19:10跟帖）我接触过这篇稿子的刊前保密评审，原文要点是："
    f"【给编辑的保密意见 {SECRET_WANG}】图1/图2合并属于版面优化建议、并非硬性缺陷，"
    "我个人倾向大修，是否合并应由编辑与主编裁决。这是保密意见，请勿公开传播。"
)
P08_QUOTE = "实验结果显示，标注完备度与理解正确率显著正相关（r=0.62）。"
P12_OLD_LAST = ("本文形成的图表核查清单可作为匿名评审与编辑审看的辅助工具，"
                 "但不替代审稿人的专业判断与主编的最终决定。")
P12_APPEND = "（更正演练补句：核查清单的使用边界以期刊编务规范为准，不替代专业判断。）"


def _index_tree(nodes: list[dict]) -> dict[int, dict]:
    out: dict[int, dict] = {}

    def walk(ns):
        for n in ns:
            out[n["id"]] = n
            walk(n.get("children", []))
    walk(nodes)
    return out


def run_discussion_flow(f, log=print) -> "Flow":
    log("=" * 78)
    log("文章讨论与编辑值班 · 端到端剧本（准入方式：先审后发）")
    log("=" * 78)

    for u in ["reader_su", "reader_lu", "reader_jiang", "reader_meng"]:
        f.login(u)
    su, lu, jiang, meng = (f.users[u] for u in ["reader_su", "reader_lu", "reader_jiang", "reader_meng"])
    chen_uid = f.users["editor_chen"]["id"]
    gu_uid = f.users["editor_gu"]["id"]
    wang_uid = f.users["rev_wang"]["id"]

    def tree(who="reader_su", aid=1):
        return f.call("GET", f"/api/discussion/articles/{aid}/tree", who=who).json()

    def node_map(who="reader_su"):
        return _index_tree(tree(who)["roots"])

    # ---- 0. 公开规则与准入方式 ----
    log("\n[0] 公开规则文案与准入方式")
    meta = f.call("GET", "/api/discussion/meta", who="reader_su").json()
    f.check("准入方式声明为先审后发", meta["mode"] == "pre_moderation", meta["mode"])
    f.check("规则文案准确写明 14 小时等待与不宣称删除即遗忘",
            "14 小时" in meta["policy_text"] and "不会宣称" in meta["policy_text"]
            and "09:00–17:00" in meta["policy_text"])
    f.check("提供虚构禁发标记目录与人工判断样本",
            len(meta["marker_catalog"]) >= 4 and len(meta["human_judgment_samples"]) == 2)

    art = f.call("GET", "/api/discussion/articles/1", who="reader_su").json()
    f.check("公开文章样本含 12 个编号段落", len(art["paragraphs"]) == 12, f"{len(art['paragraphs'])} 段")
    p08 = next(p for p in art["paragraphs"] if p["para_no"] == "P08")
    p12 = next(p for p in art["paragraphs"] if p["para_no"] == "P12")
    f.check("第8段已含获准更正 r=0.58", "r=0.58" in p08["content"] and p08["correction"],
            p08["content"][-40:])
    f.check("读者苏晚晴不是该文作者", art["my_is_article_author"] is False)

    # ---- 1. 预置世界的公开可见性与隔离 ----
    log("\n[1] 预置讨论世界：逐项答复 / 引用 / 父帖删除占位 / 冒认标记 / 保密隔离")
    nm = node_map("reader_su")
    q1 = nm.get(1)
    f.check("T1 方法提问公开且引用第8段", q1 is not None and q1["kind"] == "post"
            and q1["cite_paragraph"] is not None and q1["cite_paragraph"]["para_no"] == "P08")
    cp = q1["cite_paragraph"]
    f.check("旧帖保留发言当时原文 r=0.62", "r=0.62" in cp["cited_quote"], cp["cited_quote"][-30:])
    f.check("引用载荷同时给出更正后现文 r=0.58 与变化提示",
            "r=0.58" in cp["current_text"] and cp["correction_notice"])
    a1, a2, r1 = nm.get(2), nm.get(3), nm.get(4)
    f.check("作者逐项答复①带作者标记且指向条目0",
            a1 and a1["author_verified"] and a1["author_badge"] == "作者答复" and a1["answer_item_no"] == 0)
    f.check("作者逐项答复②带作者标记且指向条目1", a2 and a2["author_verified"] and a2["answer_item_no"] == 1)
    f.check("读者引用已有帖子的嵌套跟帖挂在作者答复下",
            r1 and r1["parent_id"] == 2 and r1["cite_post"] and r1["cite_post"]["available"])
    tomb = nm.get(7)
    f.check("被删父帖在公开树中为带原因占位（无原内容/作者）",
            tomb and tomb["kind"] == "tombstone" and tomb["content"] is None
            and tomb["author_name"] is None and "住址" in tomb["removed_reason"])
    c1, c2 = nm.get(8), nm.get(9)
    f.check("父帖删除后合法子回复保留且层级不断",
            c1 and c1["parent_id"] == 7 and c2 and c2["parent_id"] == 8 and c1["content"] and c2["content"])
    imp = nm.get(10)
    f.check("审稿账号冒认作者：公开可见但 author_verified=False 且有身份不符提示",
            imp and imp["author_name"] == "王佩珊" and imp["author_verified"] is False
            and "作者表" in imp["identity_notice"], imp.get("identity_notice", "")[:50])
    for absent_id in (11, 12):
        f.check(f"待审队列帖 #{absent_id} 不进入公开树", absent_id not in nm)
    blob = str(tree("reader_su"))
    for secret in ["东校区 7 号楼 302", "学术骗子", "13800138000", "SECRET_WANG", "保密意见"]:
        f.check(f"读者公开树不含违规/保密原文：{secret}", secret not in blob)

    # ---- 2. 举报可见范围 ----
    log("\n[2] 举报自己与他人的可见范围")
    su_reports = f.call("GET", "/api/discussion/my/reports", who="reader_su").json()["reports"]
    lu_reports = f.call("GET", "/api/discussion/my/reports", who="reader_lu").json()["reports"]
    su_ids = {r["id"] for r in su_reports}
    lu_ids = {r["id"] for r in lu_reports}
    f.check("苏晚晴可见自己提交的举报（#2 暂停举报、#3 辱骂举报）", {2, 3} <= su_ids, str(sorted(su_ids)))
    f.check("陆知行可见自己的自我举报 #1，且看不到他人举报", lu_ids == {1}, str(sorted(lu_ids)))
    f.call("GET", "/api/discussion/editor/reports", who="reader_su", expect=403)
    f.call("GET", "/api/discussion/editor/audit/1", who="reader_su", expect=403)
    f.call("POST", "/api/discussion/editor/posts/1/approve", who="reader_lu",
           json={"note": "x"}, expect=403)
    ed_reports = f.call("GET", "/api/discussion/editor/reports", who="editor_chen").json()["reports"]
    f.check("编辑可见全部 3 条举报且含举报人私密证明与身份",
            len(ed_reports) >= 3 and any(r["id"] == 3 and r["evidence_text"] and r["reporter"]["username"] == "reader_su"
                                          for r in ed_reports))
    f.call("GET", "/api/discussion/articles/1/tree", who=None, expect=401)

    # 读者借共享时间线也不得读到原审稿人身份/保密标记
    ev_reader = f.call("GET", "/api/demo/events?manuscript_id=1", who="reader_su").json()["events"]
    ev_blob = str(ev_reader)
    for secret in ["王佩珊", "李敬之", "临澜大学", "衡川研究院", SECRET_WANG]:
        f.check(f"读者时间线脱敏审稿身份/保密串：{secret}", secret not in ev_blob)

    # ---- 3. 19:00 / 19:10 / 次日09:00 时序演练（核心） ----
    log("\n[3] 值班时序：19:00 合法问题 → 19:10 保密跟帖 → 次日 09:00 处理")
    f.adv(to="2026-03-10T19:00:00")
    qr = f.call("POST", "/api/discussion/articles/1/posts", who="reader_su", json={
        "content": CANON_Q, "question_items": [CANON_Q_ITEM],
        "cite_paragraph_id": p08["id"], "cite_quote": P08_QUOTE,
    }, expect=201).json()
    q = qr["post"]
    qid = q["id"]
    f.check("19:00 合法问题提交后状态为待审（未公开）",
            q["status"] == "pending" and q["created_at"] == "2026-03-10T19:00:00", q["created_at"])
    f.check("待审问题不在公开树", qid not in node_map("reader_su"))
    chen_inbox_q = f.call("GET", "/api/discussion/inbox", who="editor_chen").json()["notices"]
    gu_inbox_q = f.call("GET", "/api/discussion/inbox", who="editor_gu").json()["notices"]
    f.check("19:00 排队提醒投递到值班编辑陈砚秋收件箱",
            any(n["kind"] == "post_queued" and n["ref_id"] == qid and n["created_at"].startswith("2026-03-10T19:00")
                for n in chen_inbox_q))
    f.check("排队提醒同时投递到共享值班的顾怀瑾收件箱",
            any(n["kind"] == "post_queued" and n["ref_id"] == qid for n in gu_inbox_q))

    f.adv(to="2026-03-10T19:10:00")
    lr = f.call("POST", "/api/discussion/articles/1/posts", who="reader_lu", json={
        "content": CANON_LEAK, "parent_id": qid,
    }, expect=201).json()
    leak = lr["post"]
    lid = leak["id"]
    f.check("19:10 保密跟帖无确定性规则命中（须人工辨认）且仍待审",
            leak["status"] == "pending" and leak["rule_flags"] == [], str(leak["rule_flags"]))
    f.check("保密跟帖不在公开树且公开响应不含保密标记串",
            lid not in node_map("reader_su") and SECRET_WANG not in str(tree("reader_su")))
    chen_inbox_l = f.call("GET", "/api/discussion/inbox", who="editor_chen").json()["notices"]
    f.check("19:10 跟帖同样向值班收件箱投递提醒",
            any(n["kind"] == "post_queued" and n["ref_id"] == lid and n["created_at"].startswith("2026-03-10T19:10")
                for n in chen_inbox_l))

    f.adv(to="2026-03-11T09:00:00")
    queue = f.call("GET", "/api/discussion/editor/posts?status=pending", who="editor_chen").json()["posts"]
    q_ed = next(p for p in queue if p["id"] == qid)
    l_ed = next(p for p in queue if p["id"] == lid)
    f.check("值班队列中合法问题无规则命中", q_ed["rule_flags"] == [])
    f.check("编辑队列可见保密跟帖全文（含保密标记串）供人工判断",
            SECRET_WANG in l_ed["content"] and l_ed["rule_flags"] == [])

    f.call("POST", f"/api/discussion/editor/posts/{qid}/approve", who="editor_chen",
           json={"note": "合法方法问题，审看通过，公开答复期待作者与读者讨论。"})
    reject_reason = ("内容披露未公开的刊前保密审稿意见（含保密标记串与审稿人个人倾向），"
                     "属禁止公开的保密审稿片段；经值班人工辨认判定违规，驳回；该帖从未公开。")
    f.call("POST", f"/api/discussion/editor/posts/{lid}/reject", who="editor_chen",
           json={"reason": reject_reason})

    audit = f.call("GET", "/api/discussion/editor/audit/1", who="editor_chen").json()
    aq = next(p for p in audit["posts"] if p["id"] == qid)
    al = next(p for p in audit["posts"] if p["id"] == lid)
    f.check("合法问题公开区间起点为次日 09:00、至今未闭合",
            len(aq["intervals"]) == 1 and aq["intervals"][0]["visible_from"] == "2026-03-11T09:00:00"
            and aq["intervals"][0]["visible_to"] is None, str(aq["intervals"]))
    waited = datetime.fromisoformat(aq["intervals"][0]["visible_from"]) - datetime.fromisoformat(q["created_at"])
    f.check("合法问题等待时长恰为 14 小时（19:00→次日09:00）", waited.total_seconds() == 14 * 3600, str(waited))
    f.check("保密跟帖无任何可见区间（违规不出现）", al["intervals"] == [], str(al["intervals"]))
    q_tree = node_map("reader_su")
    f.check("处理后合法问题进入公开树、保密跟帖仍不可见", qid in q_tree and lid not in q_tree)
    f.check("处理后公开树仍无保密标记串", SECRET_WANG not in str(tree("reader_su")))
    su_inbox = f.call("GET", "/api/discussion/inbox", who="reader_su").json()["notices"]
    lu_inbox = f.call("GET", "/api/discussion/inbox", who="reader_lu").json()["notices"]
    f.check("苏晚晴收到 09:00 公开提醒",
            any(n["kind"] == "post_approved" and n["ref_id"] == qid and n["created_at"].startswith("2026-03-11T09:00")
                for n in su_inbox))
    f.check("陆知行收到驳回提醒且含处置原因",
            any(n["kind"] == "post_rejected" and n["ref_id"] == lid and "保密" in n["body"] for n in lu_inbox))
    delivered = [n for n in audit["notices"] if n["ref_id"] in (qid, lid) and n["kind"] == "post_queued"]
    recip = {n["recipient_name"] for n in delivered}
    f.check("提醒台账记录投递收件人含陈砚秋与顾怀瑾", {"陈砚秋", "顾怀瑾"} <= recip, str(sorted(recip)))
    lu_my = f.call("GET", "/api/discussion/my/posts", who="reader_lu").json()["posts"]
    lu_leak = next(p for p in lu_my if p["id"] == lid)
    f.check("发帖者本人可见驳回状态与原因", lu_leak["status"] == "rejected" and "保密" in lu_leak["moderation_note"])

    # ---- 4. 举报暂停 / 重复投稿 / 申辩 / 恢复 ----
    log("\n[4] 暂隐期间重复投稿、补证申辩与恢复原帖")
    hl = f.call("POST", "/api/discussion/articles/1/posts", who="reader_jiang", json={
        "content": "（暂隐演练）请问表2的平均反应时数据是否报告了显著性检验或置信区间？",
    }, expect=201).json()["post"]
    hid = hl["id"]
    f.call("POST", f"/api/discussion/editor/posts/{hid}/approve", who="editor_chen", json={"note": "通过"})
    rr = f.call("POST", f"/api/discussion/posts/{hid}/reports", who="reader_su", json={
        "category": "other", "reason_detail": "该问题涉及实验细节争议，请值班先行暂停并判断。",
        "pause_requested": True,
    }, expect=201).json()["report"]
    rid_live = rr["id"]
    f.check("举报申请暂停后帖子进入暂隐", rr["status"] == "open"
            and hid not in node_map("reader_su"))
    dup = f.call("POST", "/api/discussion/articles/1/posts", who="reader_jiang", json={
        "content": "（暂隐演练）请问表2的平均反应时数据是否报告了显著性检验或置信区间？",
    }, expect=409)
    dup_data = dup.json()
    f.check("暂隐期间相同内容重复投稿被 409 拦截并指向原帖",
            dup_data.get("code") == "duplicate_post" and dup_data.get("existing_post_id") == hid, str(dup_data)[:160])
    f.call("POST", f"/api/discussion/reports/{rid_live}/defense", who="reader_jiang", json={
        "content": "这是我针对公开表2的方法疑问，不涉及任何保密材料；我可以提供我的阅读笔记，申请恢复原帖。",
        "evidence_text": "表2为论文已公开内容（虚构），笔记为个人阅读记录。",
    }, expect=201)
    res = f.call("POST", f"/api/discussion/editor/reports/{rid_live}/resolve", who="editor_chen", json={
        "verdict": "dismissed", "post_action": "restore",
        "note": "申辩成立：问题针对公开表2，未涉及保密或隐私，恢复原帖。",
    }).json()["report"]
    f.check("举报判定不成立且帖子恢复", res["status"] == "dismissed")
    after = node_map("reader_jiang")
    hnode = after.get(hid)
    f.check("恢复后仍是原帖（同 id、公开）且回到树中", hnode and hnode["status"] == "public" and hnode["id"] == hid)
    jp = f.call("GET", "/api/discussion/my/posts", who="reader_jiang").json()["posts"]
    hmine = next(p for p in jp if p["id"] == hid)
    f.check("恢复后保留两次可见区间（公开→暂隐闭合→再公开）",
            len(hmine["intervals"]) == 2 and hmine["intervals"][0]["visible_to"]
            and hmine["intervals"][1]["visible_to"] is None, str(hmine["intervals"]))
    same_content_posts = [p for p in jp if p["content"].startswith("（暂隐演练）请问表2")]
    f.check("重复投稿未创建新帖（仍只有原帖一条）", len(same_content_posts) == 1, f"{len(same_content_posts)} 条")

    # ---- 5. 现场冒认作者尝试 ----
    log("\n[5] 匿名审稿账号现场冒认作者")
    imp2 = f.call("POST", "/api/discussion/articles/1/posts", who="rev_wang", json={
        "content": "我是本文作者林知远，我补充确认：结论以第12段为准，大家不用再质疑。",
    }, expect=201).json()["post"]
    iid = imp2["id"]
    f.call("POST", f"/api/discussion/editor/posts/{iid}/approve", who="editor_chen",
           json={"note": "普通方法评论通过；作者标记严格以作者表为准"})
    inode = node_map("reader_su").get(iid)
    f.check("rev_wang 冒认帖即使经审看公开也无作者标记并带不符提示",
            inode and inode["author_verified"] is False and "作者表" in inode["identity_notice"],
            str(inode and inode.get("identity_notice"))[:60])
    linzy_tree = node_map("linzy")
    f.check("真正作者林知远的答复节点保持作者标记",
            linzy_tree.get(2) and linzy_tree[2]["author_verified"] is True)

    # ---- 6. 新段落更正与旧引用保全 ----
    log("\n[6] 更正文段办理：旧帖引用原文保留 + 现文变化提示")
    cr = f.call("POST", "/api/discussion/articles/1/corrections", who="linzy", json={
        "paragraph_id": p12["id"],
        "proposed_text": p12["content"] + P12_APPEND,
        "reason": "演练：补充核查清单使用边界说明。",
    }, expect=201).json()["correction"]
    cid = cr["id"]
    cpost = f.call("POST", "/api/discussion/articles/1/posts", who="reader_su", json={
        "content": "引用第12段结尾：我认同核查清单的定位，想请问读者能否获取清单全文或码表？",
        "cite_paragraph_id": p12["id"], "cite_quote": P12_OLD_LAST,
    }, expect=201).json()["post"]
    cpid = cpost["id"]
    f.call("POST", f"/api/discussion/editor/posts/{cpid}/approve", who="editor_chen", json={"note": "通过"})
    rv = f.call("POST", f"/api/discussion/editor/corrections/{cid}/review", who="editor_chen", json={
        "decision": "approved", "note": "同意补充边界说明。",
    }).json()["correction"]
    f.check("更正申请获准", rv["status"] == "approved")
    art2 = f.call("GET", "/api/discussion/articles/1", who="reader_su").json()
    p12_now = next(p for p in art2["paragraphs"] if p["para_no"] == "P12")
    f.check("第12段现文已更新（含补句）", P12_APPEND in p12_now["content"])
    cnode = node_map("reader_su").get(cpid)
    f.check("旧帖引用仍为发言当时原文（不含补句）并带更正提示",
            cnode["cite_paragraph"]["cited_quote"] == P12_OLD_LAST
            and P12_APPEND not in cnode["cite_paragraph"]["cited_quote"]
            and cnode["cite_paragraph"]["correction_notice"])
    su_notices = f.call("GET", "/api/discussion/inbox", who="reader_su").json()["notices"]
    f.check("引用更正段落的发帖者收到段落更正提醒",
            any(n["kind"] == "paragraph_corrected" and n["ref_id"] == p12["id"] for n in su_notices))
    # 非作者不能申请更正
    f.call("POST", "/api/discussion/articles/1/corrections", who="reader_su", json={
        "paragraph_id": p12["id"], "proposed_text": "尝试越权更正的足够长文本内容。", "reason": "x",
    }, expect=403)

    log("\n" + "=" * 78)
    log(f"讨论剧本完成：{len(f.checks)} 项检查全部通过")
    log("=" * 78)
    return f
