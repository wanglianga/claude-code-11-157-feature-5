"""讨论域 DTO 序列化与公开树装配。

可见性红线（在输出层强制，不靠前端隐藏）：
- 公开树只包含 status=public/removed 且整条祖先链均公开/占位的节点；
- removed 帖子只输出占位（处置原因），绝不输出原内容/作者；
- pending/hidden/rejected 帖子不进入他人公开树；
- 举报 evidence_text、举报人身份、帖子的审稿角色等只进编辑 DTO；
- 作者答复标记严格由 ArticleAuthor 表（+稿件通讯作者）计算，与正文自称无关。
"""
import json

from app.constants import (
    DC_STATUS_LABELS,
    DP_PUBLIC,
    DP_REMOVED,
    DP_STATUS_LABELS,
    DR_STATUS_LABELS,
    NOTICE_KINDS,
    REPORT_CATEGORY_LABELS,
)
from app.models import (
    Article,
    ArticleAuthor,
    ArticleParagraph,
    DiscussionPost,
    DiscussionReport,
    InboxNotice,
    ParagraphCorrection,
    ReportDefense,
    User,
)
from app.serializers import loads_json, user_public


def _flags(p: DiscussionPost) -> list[dict]:
    return loads_json(p.rule_flags_json, [])


def article_list_item(a: Article, post_count: int = 0) -> dict:
    return {
        "id": a.id,
        "manuscript_id": a.manuscript_id,
        "code": a.code,
        "title": a.title,
        "direction": a.direction,
        "summary": a.summary,
        "admission_mode": a.admission_mode,
        "published_at": a.published_at,
        "paragraph_count": len(a.paragraphs),
        "public_post_count": post_count,
    }


def correction_brief(c: ParagraphCorrection | None) -> dict | None:
    if c is None:
        return None
    return {
        "id": c.id,
        "paragraph_id": c.paragraph_id,
        "old_text": c.old_text,
        "proposed_text": c.proposed_text,
        "reason": c.reason,
        "status": c.status,
        "status_label": DC_STATUS_LABELS.get(c.status, c.status),
        "review_note": c.review_note,
        "created_at": c.created_at,
        "reviewed_at": c.reviewed_at,
    }


def paragraph_dict(p: ArticleParagraph, correction: ParagraphCorrection | None = None) -> dict:
    return {
        "id": p.id,
        "para_no": p.para_no,
        "label": p.label,
        "content": p.content,
        "sort_order": p.sort_order,
        "updated_at": p.updated_at,
        "correction": correction_brief(correction) if correction and correction.status == "approved" else None,
        "latest_correction": correction_brief(correction) if correction else None,
    }


def author_user_ids(db, a: Article) -> set[int]:
    ids = {row.user_id for row in db.query(ArticleAuthor).filter(ArticleAuthor.article_id == a.id).all()}
    from app.models import Manuscript
    m = db.get(Manuscript, a.manuscript_id)
    if m:
        ids.add(m.author_id)
    return ids


def article_detail(db, a: Article, user: User) -> dict:
    approved_by_para: dict[int, ParagraphCorrection] = {}
    latest_by_para: dict[int, ParagraphCorrection] = {}
    for c in db.query(ParagraphCorrection).filter(ParagraphCorrection.article_id == a.id).order_by(ParagraphCorrection.id).all():
        latest_by_para[c.paragraph_id] = c
        if c.status == "approved":
            approved_by_para[c.paragraph_id] = c
    my_author = user.id in author_user_ids(db, a)
    return {
        "id": a.id,
        "manuscript_id": a.manuscript_id,
        "code": a.code,
        "title": a.title,
        "direction": a.direction,
        "summary": a.summary,
        "admission_mode": a.admission_mode,
        "policy_version": a.policy_version,
        "published_at": a.published_at,
        "paragraphs": [
            paragraph_dict(p, approved_by_para.get(p.id) or latest_by_para.get(p.id))
            for p in a.paragraphs
        ],
        "authors": [
            {"user_id": x.user_id, "name": x.name_snapshot, "role_label": x.role_label,
             "is_corresponding": x.is_corresponding}
            for x in a.authors
        ],
        "my_user_id": user.id,
        "my_is_article_author": my_author,
    }


# ---------------------------------------------------------------- 引用解析

def _cite_paragraph_payload(db, p: DiscussionPost) -> dict | None:
    if not p.cite_paragraph_id:
        return None
    para = db.get(ArticleParagraph, p.cite_paragraph_id)
    if para is None:
        return None
    corr = db.query(ParagraphCorrection).filter(
        ParagraphCorrection.paragraph_id == para.id,
        ParagraphCorrection.status == "approved",
    ).order_by(ParagraphCorrection.id.desc()).first()
    notice = ""
    if corr:
        notice = (
            f"该段已于 {corr.reviewed_at or corr.created_at} 获准更正；"
            "本帖保留发言当时引用的原文，不按新结论改写。"
        )
    return {
        "paragraph_id": para.id,
        "para_no": para.para_no,
        "label": para.label,
        "cited_quote": p.cite_quote or para.content,
        "current_text": para.content,
        "correction": correction_brief(corr),
        "correction_notice": notice,
    }


def _cite_post_payload(db, p: DiscussionPost, by_id: dict[int, DiscussionPost]) -> dict | None:
    if not p.cite_post_id:
        return None
    cp = by_id.get(p.cite_post_id) or db.get(DiscussionPost, p.cite_post_id)
    if cp is None:
        return {"post_id": p.cite_post_id, "quote": p.cite_quote, "available": False, "notice": "被引用的帖子不存在。"}
    if cp.status == "removed":
        return {
            "post_id": cp.id,
            "quote": p.cite_quote or "",
            "available": False,
            "current_status": cp.status,
            "removed_reason": cp.removed_reason,
            "notice": f"被引用的楼层已被值班编辑移除（原因：{cp.removed_reason or '违反公开规则'}）；此处仅保留发言当时的引文快照。",
        }
    if cp.status != "public":
        return {
            "post_id": cp.id,
            "quote": p.cite_quote or "",
            "available": False,
            "current_status": cp.status,
            "notice": "被引用的帖子当前不在公开区。",
        }
    return {
        "post_id": cp.id,
        "quote": p.cite_quote or cp.content[:120],
        "available": True,
        "current_status": cp.status,
        "author_name": cp.author_name_snapshot,
    }


def _self_claim(p: DiscussionPost) -> bool:
    return any(f.get("code") == "impersonation_claim" for f in _flags(p))


def public_node(db, p: DiscussionPost, author_ids: set[int], by_id: dict[int, DiscussionPost]) -> dict:
    verified = p.author_user_id in author_ids
    base = {
        "id": p.id,
        "parent_id": p.parent_id,
        "root_id": p.root_id,
        "depth": p.depth,
        "kind": "tombstone" if p.status == "removed" else "post",
        "status": p.status,
        "status_label": DP_STATUS_LABELS.get(p.status, p.status),
        "created_at": p.created_at,
        "moderated_at": p.moderated_at,
        "child_count": 0,
    }
    if p.status == "removed":
        base.update({
            "content": None,
            "author_name": None,
            "author_verified": False,
            "removed_reason": p.removed_reason or "违反公开讨论规则，经值班编辑确认移除",
            "tombstone_text": "该楼层已被值班编辑移除",
            "cite_paragraph": None,
            "cite_post": None,
            "question_items": [],
            "answer_item_no": None,
            "children": [],
        })
        return base
    base.update({
        "content": p.content,
        "author_name": p.author_name_snapshot,
        "author_verified": verified,
        "author_badge": "作者答复" if verified else "",
        "identity_notice": (
            "该账号未在本文作者表中登记，其正文自称作者的说法不予采信，本帖按实名读者发言展示。"
            if (not verified and _self_claim(p)) else ""
        ),
        "question_items": loads_json(p.question_items_json, []),
        "answer_item_no": p.answer_item_no,
        "cite_paragraph": _cite_paragraph_payload(db, p),
        "cite_post": _cite_post_payload(db, p, by_id),
        "children": [],
    })
    return base


def build_public_tree(db, a: Article, viewer: User) -> dict:
    posts = db.query(DiscussionPost).filter(DiscussionPost.article_id == a.id).order_by(DiscussionPost.id).all()
    by_id = {p.id: p for p in posts}
    author_ids = author_user_ids(db, a)

    def visible(p: DiscussionPost) -> bool:
        return p.status in (DP_PUBLIC, DP_REMOVED)

    # 有效可见：自身公开/占位，且祖先链全部公开/占位（暂隐/待审父帖会连带隐藏子树）
    effective: dict[int, DiscussionPost] = {}
    for p in posts:
        if not visible(p):
            continue
        cur: DiscussionPost | None = p
        ok = True
        while cur is not None and cur.parent_id:
            par = by_id.get(cur.parent_id)
            if par is None or not visible(par):
                ok = False
                break
            cur = par
        if ok:
            effective[p.id] = p

    nodes = {pid: public_node(db, p, author_ids, by_id) for pid, p in effective.items()}
    roots: list[dict] = []
    for pid, node in nodes.items():
        p = effective[pid]
        if p.parent_id and p.parent_id in nodes:
            nodes[p.parent_id]["children"].append(node)
            nodes[p.parent_id]["child_count"] += 1
        else:
            roots.append(node)
    # 子节点按 id（=发言/提交顺序）排列，恢复后原顺序不变
    def sort_tree(nodes_list: list[dict]):
        nodes_list.sort(key=lambda n: n["id"])
        for n in nodes_list:
            sort_tree(n["children"])
    sort_tree(roots)
    return {
        "article_id": a.id,
        "viewer_id": viewer.id,
        "admission_mode": a.admission_mode,
        "roots": roots,
        "total_public_nodes": len(nodes),
    }


# ---------------------------------------------------------------- 本人 / 编辑视图

def interval_dict(iv) -> dict:
    return {
        "id": iv.id,
        "state": iv.state,
        "visible_from": iv.visible_from,
        "visible_to": iv.visible_to,
        "open_reason": iv.open_reason,
        "close_reason": iv.close_reason,
        "actor_id": iv.actor_id,
    }


def post_intervals(db, post_id: int) -> list[dict]:
    from app.models import PostVisibilityInterval
    rows = db.query(PostVisibilityInterval).filter(
        PostVisibilityInterval.post_id == post_id).order_by(PostVisibilityInterval.id).all()
    return [interval_dict(x) for x in rows]


def my_post_dict(db, p: DiscussionPost) -> dict:
    open_report = db.query(DiscussionReport).filter(
        DiscussionReport.post_id == p.id, DiscussionReport.status == "open").first()
    article = db.get(Article, p.article_id)
    d = public_node(db, p, author_user_ids(db, article) if article else set(), {}) \
        if p.status in ("public", "removed") else None
    return {
        "id": p.id,
        "article_id": p.article_id,
        "parent_id": p.parent_id,
        "content": p.content,
        "status": p.status,
        "status_label": DP_STATUS_LABELS.get(p.status, p.status),
        "rule_flags": _flags(p),
        "moderation_note": p.moderation_note,
        "hidden_reason": p.hidden_reason,
        "removed_reason": p.removed_reason,
        "created_at": p.created_at,
        "moderated_at": p.moderated_at,
        "demo_tag": p.demo_tag,
        "question_items": loads_json(p.question_items_json, []),
        "answer_item_no": p.answer_item_no,
        "cite_paragraph_id": p.cite_paragraph_id,
        "cite_post_id": p.cite_post_id,
        "intervals": post_intervals(db, p.id),
        "open_report_id": open_report.id if open_report else None,
        "can_defend": p.status == "hidden" and open_report is not None,
        "public_view": d,
    }


def editor_post_dict(db, p: DiscussionPost) -> dict:
    author = db.get(User, p.author_user_id)
    a = db.get(Article, p.article_id)
    author_ids = author_user_ids(db, a) if a else set()
    d = my_post_dict(db, p)
    d["poster"] = user_public(author) if author else None
    d["poster_role_snapshot"] = p.author_role_snapshot
    d["author_verified"] = p.author_user_id in author_ids
    d["identity_mismatch"] = p.author_user_id not in author_ids and any(
        f.get("code") == "impersonation_claim" for f in _flags(p))
    return d


def defense_dict(d: ReportDefense, user: User | None = None) -> dict:
    return {
        "id": d.id,
        "report_id": d.report_id,
        "post_id": d.post_id,
        "content": d.content,
        "evidence_text": d.evidence_text,
        "created_at": d.created_at,
        "author_name": user.display_name if user else "",
        "author_id": d.author_user_id,
    }


def report_reporter_dict(db, r: DiscussionReport) -> dict:
    """举报人本人视角：只含自己提交的材料与处置结论，不含其他举报人/编辑内部信息。"""
    post = db.get(DiscussionPost, r.post_id)
    return {
        "id": r.id,
        "article_id": r.article_id,
        "post_id": r.post_id,
        "category": r.category,
        "category_label": REPORT_CATEGORY_LABELS.get(r.category, r.category),
        "reason_detail": r.reason_detail,
        "evidence_text": r.evidence_text,
        "pause_requested": r.pause_requested,
        "self_reported": r.self_reported,
        "status": r.status,
        "status_label": DR_STATUS_LABELS.get(r.status, r.status),
        "verdict": r.verdict,
        "resolution_note": r.resolution_note,
        "created_at": r.created_at,
        "handled_at": r.handled_at,
        "post_status": post.status if post else None,
        "post_status_label": DP_STATUS_LABELS.get(post.status, post.status) if post else "",
        "post_removed_reason": post.removed_reason if post and post.status == "removed" else "",
        "defenses": [defense_dict(d, db.get(User, d.author_user_id)) for d in r.defenses],
    }


def report_editor_dict(db, r: DiscussionReport) -> dict:
    reporter = db.get(User, r.reporter_id)
    post = db.get(DiscussionPost, r.post_id)
    d = report_reporter_dict(db, r)
    d["reporter"] = user_public(reporter) if reporter else None
    d["handler_id"] = r.handler_id
    d["post"] = editor_post_dict(db, post) if post else None
    return d


def notice_dict(n: InboxNotice) -> dict:
    return {
        "id": n.id,
        "user_id": n.user_id,
        "kind": n.kind,
        "kind_label": NOTICE_KINDS.get(n.kind, n.kind),
        "title": n.title,
        "body": n.body,
        "ref_type": n.ref_type,
        "ref_id": n.ref_id,
        "created_at": n.created_at,
        "read_at": n.read_at,
        "is_read": bool(n.read_at),
    }


def action_dict(a) -> dict:
    return {
        "id": a.id,
        "article_id": a.article_id,
        "post_id": a.post_id,
        "report_id": a.report_id,
        "correction_id": a.correction_id,
        "action": a.action,
        "actor_id": a.actor_id,
        "actor_name": a.actor_name,
        "reason": a.reason,
        "detail": loads_json(a.detail_json, {}),
        "at": a.at,
    }
