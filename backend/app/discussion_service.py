"""文章讨论与值班办理的业务规则（状态机、可见台账、提醒投递、查重、权限）。

路由层只做鉴权与参数编排；所有跨表不变量与可见性规则在此实现。
时间戳一律取可推进模拟时钟（种子剧本可用 at= 显式指定，保证 19:00/19:10/次日09:00 可复现）。
"""
from datetime import datetime

from sqlalchemy.orm import Session

from app import clock as clock_mod
from app.constants import (
    DC_APPROVED,
    DC_PENDING,
    DC_REJECTED,
    DP_HIDDEN,
    DP_PENDING,
    DP_PUBLIC,
    DP_REMOVED,
    DP_REJECTED,
    DR_DISMISSED,
    DR_OPEN,
    DR_UPHELD,
    NOTICE_KINDS,
    REPORT_CATEGORY_LABELS,
    ROLE_EDITOR,
)
from app.discussion_rules import content_hash, scan_content
from app.models import (
    Article,
    ArticleParagraph,
    DiscussionPost,
    DiscussionReport,
    InboxNotice,
    ModerationAction,
    ParagraphCorrection,
    PostVisibilityInterval,
    ReportDefense,
    User,
)
from app.schemas import CorrectionIn, DefenseIn, DiscussionPostIn, DiscussionReportIn, ResolveReportIn
from app.serializers import loads_json
from app.services import WorkflowError
from app.discussion_serializers import (
    correction_brief,
    editor_post_dict,
    notice_dict,
    report_editor_dict,
    action_dict,
)


# ---------------------------------------------------------------- 基础取数

def now_iso(db: Session) -> str:
    return clock_mod.to_iso(clock_mod.now(db))


def get_article_or_404(db: Session, article_id: int) -> Article:
    a = db.get(Article, article_id)
    if a is None:
        raise WorkflowError("公开文章样本不存在", status=404)
    return a


def get_post_or_404(db: Session, post_id: int) -> DiscussionPost:
    p = db.get(DiscussionPost, post_id)
    if p is None:
        raise WorkflowError("讨论帖不存在", status=404)
    return p


def get_report_or_404(db: Session, report_id: int) -> DiscussionReport:
    r = db.get(DiscussionReport, report_id)
    if r is None:
        raise WorkflowError("举报单不存在", status=404)
    return r


def get_correction_or_404(db: Session, cid: int) -> ParagraphCorrection:
    c = db.get(ParagraphCorrection, cid)
    if c is None:
        raise WorkflowError("更正申请不存在", status=404)
    return c


def editors(db: Session) -> list[User]:
    return db.query(User).filter(User.role == ROLE_EDITOR, User.is_active.is_(True)).all()


def is_article_author(db: Session, a: Article, user: User) -> bool:
    from app.discussion_serializers import author_user_ids
    return user.id in author_user_ids(db, a)


# ---------------------------------------------------------------- 提醒与处置流水

def notify(db: Session, user_id: int, kind: str, title: str, body: str = "",
           ref_type: str = "", ref_id: int | None = None, at: str | None = None,
           commit: bool = False) -> InboxNotice:
    n = InboxNotice(
        user_id=user_id, kind=kind, title=title, body=body,
        ref_type=ref_type, ref_id=ref_id, created_at=at or now_iso(db),
    )
    db.add(n)
    if commit:
        db.commit()
    return n


def notify_editors(db: Session, kind: str, title: str, body: str = "",
                   ref_type: str = "", ref_id: int | None = None, at: str | None = None):
    for ed in editors(db):
        notify(db, ed.id, kind, title, body, ref_type, ref_id, at=at)


def add_action(db: Session, *, article_id: int, action: str, actor: User | None = None,
               actor_name: str = "", reason: str = "", post_id: int | None = None,
               report_id: int | None = None, correction_id: int | None = None,
               detail: dict | None = None, at: str | None = None, commit: bool = False) -> ModerationAction:
    import json
    ev = ModerationAction(
        article_id=article_id, post_id=post_id, report_id=report_id, correction_id=correction_id,
        action=action, actor_id=actor.id if actor else None,
        actor_name=actor_name or (actor.display_name if actor else "系统"),
        reason=reason, detail_json=json.dumps(detail or {}, ensure_ascii=False),
        at=at or now_iso(db),
    )
    db.add(ev)
    if commit:
        db.commit()
    return ev


# ---------------------------------------------------------------- 可见区间台账

def open_interval(db: Session, p: DiscussionPost, at: str, reason: str, actor_id: int | None = None):
    db.add(PostVisibilityInterval(
        post_id=p.id, state="public", visible_from=at, visible_to=None,
        open_reason=reason, close_reason="", actor_id=actor_id, created_at=at,
    ))


def close_open_intervals(db: Session, p: DiscussionPost, at: str, close_reason: str, actor_id: int | None = None):
    rows = db.query(PostVisibilityInterval).filter(
        PostVisibilityInterval.post_id == p.id,
        PostVisibilityInterval.visible_to.is_(None),
    ).all()
    for iv in rows:
        iv.visible_to = at
        iv.close_reason = close_reason
        if actor_id is not None:
            iv.actor_id = actor_id
    return len(rows)


# ---------------------------------------------------------------- 投稿（统一先审后发）

def _validate_citation(db: Session, a: Article, body: DiscussionPostIn) -> tuple[int | None, int | None, str]:
    para_id = body.cite_paragraph_id
    post_id = body.cite_post_id
    quote = body.cite_quote.strip()
    if para_id is not None:
        para = db.get(ArticleParagraph, para_id)
        if para is None or para.article_id != a.id:
            raise WorkflowError("引用的文章段落不存在", status=400)
        if not quote:
            quote = para.content
    if post_id is not None:
        cp = get_post_or_404(db, post_id)
        if cp.article_id != a.id:
            raise WorkflowError("引用的帖子不属于本文讨论区", status=400)
        if cp.status != DP_PUBLIC:
            raise WorkflowError("只能引用当前公开的帖子", status=400)
        if not quote:
            quote = cp.content[:200]
    return para_id, post_id, quote


def create_post(db: Session, a: Article, user: User, body: DiscussionPostIn, at: str | None = None) -> DiscussionPost:
    ts = at or now_iso(db)
    content = body.content.strip()
    if len(content) < 2:
        raise WorkflowError("讨论内容不能为空", status=422)

    parent: DiscussionPost | None = None
    root_id: int | None = None
    depth = 0
    if body.parent_id is not None:
        parent = get_post_or_404(db, body.parent_id)
        if parent.article_id != a.id:
            raise WorkflowError("回复的帖子不属于本文讨论区", status=400)
        # 先审后发下，待审主帖也可以接收跟帖（整串一同排队、逐条人工处理）；
        # 暂隐处置中的争议帖不接收新回复，已移除父帖的占位楼下仍可继续结构跟帖。
        if parent.status not in (DP_PENDING, DP_PUBLIC, DP_REMOVED):
            raise WorkflowError("该楼层当前不在可回复状态（暂隐处置中或已驳回），暂时不能回复", status=400)
        root_id = parent.root_id or parent.id
        depth = parent.depth + 1

    if body.question_items and body.parent_id is not None:
        raise WorkflowError("问题条目只能用于顶层主帖", status=400)

    answer_item_no = body.answer_item_no
    if answer_item_no is not None:
        if parent is None:
            raise WorkflowError("作者逐项答复必须挂在某个问题主帖下", status=400)
        root = db.get(DiscussionPost, root_id) if root_id else None
        items = loads_json(root.question_items_json if root else "[]", [])
        if not isinstance(items, list) or answer_item_no < 0 or answer_item_no >= len(items):
            raise WorkflowError("答复的问题条目序号不存在", status=400)

    para_id, cite_post_id, quote = _validate_citation(db, a, body)

    h = content_hash(content)
    dup = db.query(DiscussionPost).filter(
        DiscussionPost.article_id == a.id,
        DiscussionPost.author_user_id == user.id,
        DiscussionPost.content_hash == h,
        DiscussionPost.status.in_([DP_PENDING, DP_PUBLIC, DP_HIDDEN]),
    ).first()
    if dup is not None:
        raise WorkflowError(
            "检测到相同内容的投稿已存在（原帖 #%s，当前状态：%s）；暂隐处置期间请勿重复投稿，"
            "可在“举报与申辩”页补证申辩。" % (dup.id, {"pending": "待审", "public": "已公开", "hidden": "暂隐待判"}.get(dup.status, dup.status)),
            status=409,
            data={"code": "duplicate_post", "existing_post_id": dup.id, "existing_status": dup.status},
        )

    flags = scan_content(content)
    import json
    p = DiscussionPost(
        article_id=a.id, parent_id=body.parent_id, root_id=root_id if body.parent_id else None,
        depth=depth, author_user_id=user.id, author_name_snapshot=user.display_name,
        author_role_snapshot=user.role, content=content, content_hash=h,
        cite_paragraph_id=para_id, cite_post_id=cite_post_id, cite_quote=quote,
        question_items_json=json.dumps([x.strip() for x in body.question_items if x.strip()], ensure_ascii=False),
        answer_item_no=answer_item_no,
        status=DP_PENDING, rule_flags_json=json.dumps(flags, ensure_ascii=False),
        flagged=bool(flags), created_at=ts, updated_at=ts,
    )
    db.add(p)
    db.flush()
    if body.parent_id is None:
        p.root_id = p.id
    db.flush()

    add_action(db, article_id=a.id, action="submit", actor=user, post_id=p.id,
               reason="提交讨论（先审后发，进入值班队列）",
               detail={"flags": flags, "parent_id": body.parent_id}, at=ts)
    notify_editors(db, "post_queued", f"新讨论待审：{user.display_name} 的投稿 #{p.id}",
                   f"文章 {a.code} 收到新{('回复' if body.parent_id else '主帖')}，规则命中 {len(flags)} 项。",
                   ref_type="post", ref_id=p.id, at=ts)
    db.commit()
    return p


# ---------------------------------------------------------------- 值班审看（帖子状态流转）

def _transition(db: Session, p: DiscussionPost, editor: User | None, new_status: str,
               *, at: str, reason: str = "", note: str = "", actor_id: int | None = None,
               action: str = "", notify_author_kind: str = "", notify_title: str = "",
               notify_body: str = "") -> None:
    p.status = new_status
    p.moderator_id = editor.id if editor else actor_id
    p.moderated_at = at
    p.updated_at = at
    if note:
        p.moderation_note = note
    if new_status == DP_PUBLIC:
        if not p.visible_first_at:
            p.visible_first_at = at
        open_interval(db, p, at, reason or "值班编辑审看通过，公开", actor_id or (editor.id if editor else None))
    elif new_status == DP_HIDDEN:
        p.hidden_reason = reason or note
        close_open_intervals(db, p, at, reason or note or "举报/值班暂隐", editor.id if editor else actor_id)
    elif new_status == DP_REMOVED:
        p.removed_reason = reason or note
        close_open_intervals(db, p, at, reason or note or "确认违规移除", editor.id if editor else actor_id)
    if action:
        add_action(db, article_id=p.article_id, action=action, actor=editor,
                   actor_name=editor.display_name if editor else "", reason=reason or note,
                   post_id=p.id, at=at)
    if notify_author_kind:
        notify(db, p.author_user_id, notify_author_kind, notify_title, notify_body,
               ref_type="post", ref_id=p.id, at=at)


def approve_post(db: Session, p: DiscussionPost, editor: User, note: str = "") -> DiscussionPost:
    if p.status != DP_PENDING:
        raise WorkflowError(f"仅待审帖子可通过审看（当前 {p.status}）", status=400)
    ts = now_iso(db)
    _transition(db, p, editor, DP_PUBLIC, at=ts, reason="值班编辑审看通过", note=note,
                action="approve", notify_author_kind="post_approved",
                notify_title=f"你的讨论 #{p.id} 已通过审看并公开",
                notify_body=note or "值班编辑已审看，内容符合公开讨论规则。")
    db.commit()
    return p


def reject_post(db: Session, p: DiscussionPost, editor: User, reason: str) -> DiscussionPost:
    if p.status != DP_PENDING:
        raise WorkflowError(f"仅待审帖子可驳回（当前 {p.status}）", status=400)
    if not reason.strip():
        raise WorkflowError("驳回必须填写处置原因（将向投稿者展示）", status=422)
    ts = now_iso(db)
    _transition(db, p, editor, DP_REJECTED, at=ts, reason=reason, note=reason,
                action="reject", notify_author_kind="post_rejected",
                notify_title=f"你的讨论 #{p.id} 未通过审看",
                notify_body=f"处置原因：{reason}（该内容从未公开）。如认为处置有误，可通过站内提醒联系值班编辑说明。")
    db.commit()
    return p


def hide_post(db: Session, p: DiscussionPost, editor: User, reason: str) -> DiscussionPost:
    if p.status != DP_PUBLIC:
        raise WorkflowError(f"仅公开帖子可暂隐（当前 {p.status}）", status=400)
    if not reason.strip():
        raise WorkflowError("暂隐必须填写原因（暂隐不等于确认违规）", status=422)
    ts = now_iso(db)
    _transition(db, p, editor, DP_HIDDEN, at=ts, reason=reason,
                action="hide", notify_author_kind="post_hidden",
                notify_title=f"你的讨论 #{p.id} 已被值班暂隐",
                notify_body=f"暂隐原因：{reason}。暂隐是处置中的临时措施，不等于确认违规；你可在“举报与申辩”页补证申辩。")
    db.commit()
    return p


def restore_post(db: Session, p: DiscussionPost, editor: User, note: str = "") -> DiscussionPost:
    if p.status != DP_HIDDEN:
        raise WorkflowError(f"仅暂隐帖子可恢复（当前 {p.status}）", status=400)
    ts = now_iso(db)
    _transition(db, p, editor, DP_PUBLIC, at=ts, reason="补证申辩/复核后恢复原帖", note=note,
                action="restore", notify_author_kind="post_restored",
                notify_title=f"你的讨论 #{p.id} 已恢复公开",
                notify_body=note or "值班编辑复核（含申辩材料）后恢复原帖，原楼层与顺序保持不变。")
    # 关联的未决举报一并按“不成立”办结，并通知举报人
    for r in db.query(DiscussionReport).filter(DiscussionReport.post_id == p.id,
                                              DiscussionReport.status == DR_OPEN).all():
        r.status = DR_DISMISSED
        r.verdict = DR_DISMISSED
        r.resolution_note = note or "值班复核后恢复原帖，举报不成立"
        r.handler_id = editor.id
        r.handled_at = ts
        add_action(db, article_id=p.article_id, action="report_resolve", actor=editor,
                   reason=r.resolution_note, post_id=p.id, report_id=r.id, at=ts)
        notify(db, r.reporter_id, "report_resolved", f"举报 #{r.id} 处置结果：不成立",
               f"被举报帖子 #{p.id} 经复核/申辩后已恢复公开。说明：{r.resolution_note}",
               ref_type="report", ref_id=r.id, at=ts)
    db.commit()
    return p


def remove_post(db: Session, p: DiscussionPost, editor: User, reason: str) -> DiscussionPost:
    if p.status not in (DP_PUBLIC, DP_HIDDEN):
        raise WorkflowError(f"仅公开/暂隐帖子可移除（当前 {p.status}）", status=400)
    if not reason.strip():
        raise WorkflowError("移除必须填写违规处置原因（将以占位形式公开展示）", status=422)
    ts = now_iso(db)
    _transition(db, p, editor, DP_REMOVED, at=ts, reason=reason,
                action="remove", notify_author_kind="post_removed",
                notify_title=f"你的讨论 #{p.id} 因违规被移除",
                notify_body=f"处置原因：{reason}。讨论树将保留占位与引用结构；原内容仅授权编辑在处置记录中查看。")
    for r in db.query(DiscussionReport).filter(DiscussionReport.post_id == p.id,
                                              DiscussionReport.status == DR_OPEN).all():
        r.status = DR_UPHELD
        r.verdict = DR_UPHELD
        r.resolution_note = reason
        r.handler_id = editor.id
        r.handled_at = ts
        add_action(db, article_id=p.article_id, action="report_resolve", actor=editor,
                   reason=f"举报成立：{reason}", post_id=p.id, report_id=r.id, at=ts)
        notify(db, r.reporter_id, "report_resolved", f"举报 #{r.id} 处置结果：成立",
               f"被举报帖子 #{p.id} 已按违规移除并保留占位。处置说明：{reason}",
               ref_type="report", ref_id=r.id, at=ts)
    db.commit()
    return p


# ---------------------------------------------------------------- 举报与申辩

def create_report(db: Session, a: Article, p: DiscussionPost, reporter: User, body: DiscussionReportIn,
                  at: str | None = None) -> DiscussionReport:
    ts = at or now_iso(db)
    if p.article_id != a.id:
        raise WorkflowError("帖子不属于该文章讨论区", status=400)
    if p.status not in (DP_PUBLIC, DP_HIDDEN):
        raise WorkflowError("只能对当前公开或暂隐处置中的帖子发起举报", status=400)
    dup = db.query(DiscussionReport).filter(
        DiscussionReport.post_id == p.id,
        DiscussionReport.reporter_id == reporter.id,
        DiscussionReport.status == DR_OPEN,
    ).first()
    if dup is not None:
        raise WorkflowError(f"你已举报过帖子 #{p.id}（举报单 #{dup.id} 正在处理中），请勿重复举报", status=409,
                            data={"code": "report_exists", "existing_report_id": dup.id})
    r = DiscussionReport(
        article_id=a.id, post_id=p.id, reporter_id=reporter.id, category=body.category,
        reason_detail=body.reason_detail.strip(), evidence_text=body.evidence_text.strip(),
        pause_requested=bool(body.pause_requested), self_reported=(reporter.id == p.author_user_id),
        status=DR_OPEN, created_at=ts,
    )
    db.add(r)
    db.flush()
    add_action(db, article_id=a.id, action="report_submit", actor=reporter, post_id=p.id,
               report_id=r.id, reason=f"举报类别：{REPORT_CATEGORY_LABELS.get(body.category, body.category)}；"
                                      f"申请暂停={'是' if body.pause_requested else '否'}", at=ts)
    notify_editors(db, "report_new", f"新举报 #{r.id}：{REPORT_CATEGORY_LABELS.get(body.category, body.category)}（帖子 #{p.id}）",
                   f"举报人 {reporter.display_name}；{'举报人申请先行暂停。' if body.pause_requested else '请按举报与抽查安排判断。'}",
                   ref_type="report", ref_id=r.id, at=ts)

    if body.pause_requested and p.status == DP_PUBLIC:
        reason = f"举报暂停（{REPORT_CATEGORY_LABELS.get(body.category, body.category)}），待值班判断"
        p.status = DP_HIDDEN
        p.hidden_reason = reason
        p.moderated_at = ts
        p.updated_at = ts
        close_open_intervals(db, p, ts, reason, actor_id=reporter.id)
        add_action(db, article_id=a.id, action="report_pause", actor=reporter,
                   actor_name=reporter.display_name, reason=reason, post_id=p.id, report_id=r.id, at=ts)
        notify(db, p.author_user_id, "post_hidden", f"你的讨论 #{p.id} 因举报被暂时暂停公开",
               f"暂停原因：{reason}。暂隐不是违规结论；你可以提交补证申辩。",
               ref_type="post", ref_id=p.id, at=ts)
    db.commit()
    return r


def add_defense(db: Session, r: DiscussionReport, user: User, body: DefenseIn,
                at: str | None = None) -> ReportDefense:
    ts = at or now_iso(db)
    p = get_post_or_404(db, r.post_id)
    if user.id != p.author_user_id:
        raise WorkflowError("只有被举报帖子的发帖者可以提交补证申辩", status=403)
    if r.status != DR_OPEN:
        raise WorkflowError("该举报已处置，申辩通道已关闭", status=400)
    d = ReportDefense(report_id=r.id, post_id=r.post_id, author_user_id=user.id,
                      content=body.content.strip(), evidence_text=body.evidence_text.strip(), created_at=ts)
    db.add(d)
    db.flush()
    add_action(db, article_id=r.article_id, action="defense_submit", actor=user,
               post_id=r.post_id, report_id=r.id, reason="发帖者提交补证申辩", at=ts)
    notify_editors(db, "defense_new", f"举报 #{r.id} 收到发帖者补证申辩",
                   f"帖子 #{r.post_id} 作者 {user.display_name} 提交了申辩材料，请值班复核。",
                   ref_type="report", ref_id=r.id, at=ts)
    db.commit()
    return d


def resolve_report(db: Session, r: DiscussionReport, editor: User, body: ResolveReportIn) -> DiscussionReport:
    if r.status != DR_OPEN:
        raise WorkflowError("该举报已处置", status=400)
    ts = now_iso(db)
    p = get_post_or_404(db, r.post_id)
    r.status = body.verdict
    r.verdict = body.verdict
    r.resolution_note = body.note.strip() or ("举报成立，按规则处置" if body.verdict == DR_UPHELD else "举报不成立，维持/恢复原帖")
    r.handler_id = editor.id
    r.handled_at = ts
    add_action(db, article_id=r.article_id, action="report_resolve", actor=editor,
               reason=f"判定：{'成立' if body.verdict == DR_UPHELD else '不成立'}；{r.resolution_note}",
               post_id=p.id, report_id=r.id, at=ts)
    notify(db, r.reporter_id, "report_resolved",
           f"举报 #{r.id} 处置结果：{'成立' if body.verdict == DR_UPHELD else '不成立'}",
           r.resolution_note, ref_type="report", ref_id=r.id, at=ts)

    action = body.post_action
    if action == "remove" and p.status in (DP_PUBLIC, DP_HIDDEN):
        reason = r.resolution_note or "举报成立：违反公开讨论规则"
        _transition(db, p, editor, DP_REMOVED, at=ts, reason=reason, action="remove",
                     notify_author_kind="post_removed",
                     notify_title=f"你的讨论 #{p.id} 因举报成立被移除",
                     notify_body=f"处置原因：{reason}")
        # 同帖其他未决举报一并成立
        for other in db.query(DiscussionReport).filter(
                DiscussionReport.post_id == p.id, DiscussionReport.status == DR_OPEN,
                DiscussionReport.id != r.id).all():
            other.status = DR_UPHELD; other.verdict = DR_UPHELD
            other.resolution_note = reason; other.handler_id = editor.id; other.handled_at = ts
            notify(db, other.reporter_id, "report_resolved", f"举报 #{other.id} 处置结果：成立",
                   reason, ref_type="report", ref_id=other.id, at=ts)
    elif action == "restore" and p.status == DP_HIDDEN:
        _transition(db, p, editor, DP_PUBLIC, at=ts, reason="举报复核/申辩后恢复原帖",
                     note=r.resolution_note, action="restore",
                     notify_author_kind="post_restored",
                     notify_title=f"你的讨论 #{p.id} 已恢复公开",
                     notify_body=r.resolution_note)
        for other in db.query(DiscussionReport).filter(
                DiscussionReport.post_id == p.id, DiscussionReport.status == DR_OPEN,
                DiscussionReport.id != r.id).all():
            other.status = DR_DISMISSED; other.verdict = DR_DISMISSED
            other.resolution_note = r.resolution_note; other.handler_id = editor.id; other.handled_at = ts
            notify(db, other.reporter_id, "report_resolved", f"举报 #{other.id} 处置结果：不成立",
                   r.resolution_note, ref_type="report", ref_id=other.id, at=ts)
    elif action == "hide" and p.status == DP_PUBLIC:
        _transition(db, p, editor, DP_HIDDEN, at=ts,
                     reason=r.resolution_note or "值班判断需进一步核查，先行暂隐", action="hide",
                     notify_author_kind="post_hidden",
                     notify_title=f"你的讨论 #{p.id} 被暂隐待判",
                     notify_body=r.resolution_note)
    db.commit()
    return r


# ---------------------------------------------------------------- 段落更正

def create_correction(db: Session, a: Article, user: User, body: CorrectionIn) -> ParagraphCorrection:
    if not is_article_author(db, a, user):
        raise WorkflowError("只有该文作者表中的作者可以申请段落更正", status=403)
    para = db.get(ArticleParagraph, body.paragraph_id)
    if para is None or para.article_id != a.id:
        raise WorkflowError("段落不存在", status=400)
    ts = now_iso(db)
    c = ParagraphCorrection(
        article_id=a.id, paragraph_id=para.id, proposed_by_id=user.id,
        old_text=para.content, proposed_text=body.proposed_text.strip(), reason=body.reason.strip(),
        status=DC_PENDING, created_at=ts,
    )
    db.add(c)
    db.flush()
    add_action(db, article_id=a.id, action="correction_submit", actor=user, correction_id=c.id,
               reason=f"申请更正段落 {para.para_no}：{body.reason[:120]}", at=ts)
    notify_editors(db, "correction_pending", f"段落更正申请 #{c.id}（{para.para_no}）",
                   f"作者 {user.display_name} 申请更正 {para.label}，请值班编辑办理。",
                   ref_type="correction", ref_id=c.id, at=ts)
    db.commit()
    return c


def review_correction(db: Session, c: ParagraphCorrection, editor: User, decision: str, note: str) -> ParagraphCorrection:
    if c.status != DC_PENDING:
        raise WorkflowError("该更正申请已办理", status=400)
    ts = now_iso(db)
    c.status = DC_APPROVED if decision == "approved" else DC_REJECTED
    c.reviewer_id = editor.id
    c.review_note = note.strip()
    c.reviewed_at = ts
    para = db.get(ArticleParagraph, c.paragraph_id)
    if decision == DC_APPROVED and para is not None:
        para.content = c.proposed_text
        para.updated_at = ts
    add_action(db, article_id=c.article_id,
               action="correction_approve" if decision == DC_APPROVED else "correction_reject",
               actor=editor, correction_id=c.id, reason=note or ("核准更正并更新段落" if decision == DC_APPROVED else "驳回更正申请"),
               at=ts)
    notify(db, c.proposed_by_id,
           "correction_approved" if decision == DC_APPROVED else "correction_rejected",
           f"段落更正申请 #{c.id}：{'已获准并更新现文' if decision == DC_APPROVED else '未获准'}",
           note or ("更正已生效；旧引用帖保留发言当时原文并提示现文变化。" if decision == DC_APPROVED else ""),
           ref_type="correction", ref_id=c.id, at=ts)
    if decision == DC_APPROVED and para is not None:
        # 提醒所有公开引用该段的发帖者：旧帖原文保留，现文已变
        cite_posts = db.query(DiscussionPost).filter(
            DiscussionPost.cite_paragraph_id == para.id,
            DiscussionPost.status == DP_PUBLIC,
        ).all()
        for cp in cite_posts:
            notify(db, cp.author_user_id, "paragraph_corrected",
                   f"你引用的 {para.label} 已获准更正",
                   f"段落 {para.para_no} 已于 {ts} 更新；你的帖子 #{cp.id} 仍保留发言当时引用的原文，"
                   "讨论页会同时提示现文变化，不会把旧引文重挂为对新结论的评价。",
                   ref_type="paragraph", ref_id=para.id, at=ts)
    db.commit()
    return c


# ---------------------------------------------------------------- 收件箱

def list_notices(db: Session, user: User, limit: int = 100) -> list[InboxNotice]:
    return db.query(InboxNotice).filter(InboxNotice.user_id == user.id)\
        .order_by(InboxNotice.id.desc()).limit(limit).all()


def unread_count(db: Session, user: User) -> int:
    return db.query(InboxNotice).filter(InboxNotice.user_id == user.id,
                                       InboxNotice.read_at.is_(None)).count()


def mark_notice_read(db: Session, user: User, notice_id: int) -> None:
    n = db.get(InboxNotice, notice_id)
    if n is None or n.user_id != user.id:
        raise WorkflowError("提醒不存在", status=404)
    if not n.read_at:
        n.read_at = now_iso(db)
        db.commit()


def mark_all_notices_read(db: Session, user: User) -> int:
    rows = db.query(InboxNotice).filter(InboxNotice.user_id == user.id,
                                        InboxNotice.read_at.is_(None)).all()
    ts = now_iso(db)
    for n in rows:
        n.read_at = ts
    db.commit()
    return len(rows)


# ---------------------------------------------------------------- 查询 / 审计

def list_my_posts(db: Session, user: User, article_id: int | None = None) -> list[DiscussionPost]:
    q = db.query(DiscussionPost).filter(DiscussionPost.author_user_id == user.id)
    if article_id is not None:
        q = q.filter(DiscussionPost.article_id == article_id)
    return q.order_by(DiscussionPost.id.desc()).all()


def list_my_reports(db: Session, user: User) -> list[DiscussionReport]:
    return db.query(DiscussionReport).filter(DiscussionReport.reporter_id == user.id)\
        .order_by(DiscussionReport.id.desc()).all()


def editor_overview(db: Session) -> dict:
    return {
        "pending_posts": db.query(DiscussionPost).filter(DiscussionPost.status == DP_PENDING).count(),
        "hidden_posts": db.query(DiscussionPost).filter(DiscussionPost.status == DP_HIDDEN).count(),
        "open_reports": db.query(DiscussionReport).filter(DiscussionReport.status == DR_OPEN).count(),
        "pending_corrections": db.query(ParagraphCorrection).filter(ParagraphCorrection.status == DC_PENDING).count(),
        "flagged_pending_posts": db.query(DiscussionPost).filter(
            DiscussionPost.status == DP_PENDING, DiscussionPost.flagged.is_(True)).count(),
    }


def editor_posts(db: Session, status: str | None = None) -> list[DiscussionPost]:
    q = db.query(DiscussionPost)
    if status:
        q = q.filter(DiscussionPost.status == status)
    return q.order_by(DiscussionPost.id.asc()).all()


def editor_reports(db: Session, status: str | None = None) -> list[DiscussionReport]:
    q = db.query(DiscussionReport)
    if status:
        q = q.filter(DiscussionReport.status == status)
    return q.order_by(DiscussionReport.id.desc()).all()


def editor_corrections(db: Session) -> list[ParagraphCorrection]:
    return db.query(ParagraphCorrection).order_by(ParagraphCorrection.id.desc()).all()


def audit_payload(db: Session, article_id: int, viewer: User) -> dict:
    a = get_article_or_404(db, article_id)
    from app.discussion_serializers import article_detail
    posts = db.query(DiscussionPost).filter(DiscussionPost.article_id == article_id).order_by(DiscussionPost.id).all()
    reports = db.query(DiscussionReport).filter(DiscussionReport.article_id == article_id).order_by(DiscussionReport.id).all()
    corrections = db.query(ParagraphCorrection).filter(ParagraphCorrection.article_id == article_id).order_by(ParagraphCorrection.id).all()
    actions = db.query(ModerationAction).filter(ModerationAction.article_id == article_id).order_by(ModerationAction.id).all()
    notices = db.query(InboxNotice).order_by(InboxNotice.id.desc()).limit(400).all()
    users = {u.id: u for u in db.query(User).all()}
    return {
        "article": article_detail(db, a, viewer),
        "posts": [editor_post_dict(db, p) for p in posts],
        "reports": [report_editor_dict(db, r) for r in reports],
        "corrections": [
            {**correction_brief(c),
             "proposer_name": (db.get(User, c.proposed_by_id).display_name if db.get(User, c.proposed_by_id) else "")}
            for c in corrections
        ],
        "actions": [action_dict(x) for x in actions],
        "notices": [
            {**notice_dict(n), "recipient_name": users.get(n.user_id).display_name if users.get(n.user_id) else f"user#{n.user_id}"}
            for n in notices
        ],
        "overview": editor_overview(db),
    }
