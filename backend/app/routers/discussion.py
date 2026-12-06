"""文章讨论与编辑值班办理接口。

- /api/discussion/...        登录用户的公开讨论、投稿、举报、申辩、收件箱、作者更正申请
- /api/discussion/editor/...  责任编辑值班队列、举报判断、处置、更正办理、审计台账
所有输出 DTO 的可见性由 discussion_serializers / discussion_service 强制。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import current_user, require_roles
from app.discussion_rules import ADMISSION_INFO
from app.discussion_serializers import (
    article_detail,
    article_list_item,
    build_public_tree,
    correction_brief,
    editor_post_dict,
    my_post_dict,
    notice_dict,
    report_editor_dict,
    report_reporter_dict,
)
from app.models import Article, User
from app.schemas import (
    CorrectionIn,
    CorrectionReviewIn,
    DefenseIn,
    DiscussionPostIn,
    DiscussionReportIn,
    ModeratePostIn,
    NoticeReadIn,
    ResolveReportIn,
)
from app import discussion_service as svc

router = APIRouter(prefix="/api/discussion", tags=["discussion"])
editor_router = APIRouter(
    prefix="/api/discussion/editor", tags=["discussion-editor"],
    dependencies=[Depends(require_roles("editor"))],
)


# ============================================================ 公开元数据 / 文章

@router.get("/meta")
def meta(user: User = Depends(current_user)):
    return ADMISSION_INFO


@router.get("/articles")
def list_articles(db: Session = Depends(get_db), user: User = Depends(current_user)):
    arts = db.query(Article).order_by(Article.id).all()
    from app.models import DiscussionPost
    out = []
    for a in arts:
        count = db.query(DiscussionPost).filter(
            DiscussionPost.article_id == a.id,
            DiscussionPost.status.in_(["public", "removed"]),
        ).count()
        out.append(article_list_item(a, count))
    return {"articles": out, "admission": ADMISSION_INFO}


@router.get("/articles/{article_id}")
def get_article(article_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = svc.get_article_or_404(db, article_id)
    return article_detail(db, a, user)


@router.get("/articles/{article_id}/tree")
def get_tree(article_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = svc.get_article_or_404(db, article_id)
    return build_public_tree(db, a, user)


# ============================================================ 投稿（统一先审后发）

@router.post("/articles/{article_id}/posts", status_code=201)
def create_post(article_id: int, body: DiscussionPostIn,
                db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = svc.get_article_or_404(db, article_id)
    p = svc.create_post(db, a, user, body)
    return {"ok": True, "post": my_post_dict(db, p),
            "message": "已提交值班编辑审看（先审后发）；审看通过前不会公开。"}


@router.get("/my/posts")
def my_posts(article_id: int | None = None, db: Session = Depends(get_db),
             user: User = Depends(current_user)):
    posts = svc.list_my_posts(db, user, article_id)
    return {"posts": [my_post_dict(db, p) for p in posts]}


# ============================================================ 举报与申辩

@router.post("/posts/{post_id}/reports", status_code=201)
def create_report(post_id: int, body: DiscussionReportIn, db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    p = svc.get_post_or_404(db, post_id)
    a = db.get(Article, p.article_id)
    r = svc.create_report(db, a, p, user, body)
    return {"ok": True, "report": report_reporter_dict(db, r),
            "message": "举报已提交值班队列；若申请暂停，争议帖已先行暂隐，暂隐不等于违规结论。"}


@router.post("/reports/{report_id}/defense", status_code=201)
def add_defense(report_id: int, body: DefenseIn, db: Session = Depends(get_db),
                user: User = Depends(current_user)):
    r = svc.get_report_or_404(db, report_id)
    d = svc.add_defense(db, r, user, body)
    return {"ok": True, "defense": {
        "id": d.id, "report_id": d.report_id, "content": d.content,
        "evidence_text": d.evidence_text, "created_at": d.created_at,
    }, "message": "补证申辩已提交值班编辑，处置结果将投递到你的站内收件箱。"}


@router.get("/my/reports")
def my_reports(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rs = svc.list_my_reports(db, user)
    return {"reports": [report_reporter_dict(db, r) for r in rs]}


# ============================================================ 作者段落更正办理

@router.post("/articles/{article_id}/corrections", status_code=201)
def create_correction(article_id: int, body: CorrectionIn, db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    a = svc.get_article_or_404(db, article_id)
    c = svc.create_correction(db, a, user, body)
    return {"ok": True, "correction": correction_brief(c),
            "message": "更正文段申请已提交值班编辑核准；核准后现文更新，旧帖引用原文保留并提示变化。"}


@router.get("/my/corrections")
def my_corrections(db: Session = Depends(get_db), user: User = Depends(current_user)):
    from app.models import ParagraphCorrection
    cs = db.query(ParagraphCorrection).filter(ParagraphCorrection.proposed_by_id == user.id)\
        .order_by(ParagraphCorrection.id.desc()).all()
    return {"corrections": [correction_brief(c) for c in cs]}


# ============================================================ 站内收件箱

@router.get("/inbox")
def inbox(db: Session = Depends(get_db), user: User = Depends(current_user)):
    notes = svc.list_notices(db, user)
    return {"notices": [notice_dict(n) for n in notes], "unread": svc.unread_count(db, user)}


@router.get("/inbox/unread-count")
def inbox_unread(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"unread": svc.unread_count(db, user)}


@router.post("/inbox/{notice_id}/read")
def inbox_read(notice_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    svc.mark_notice_read(db, user, notice_id)
    return {"ok": True, "unread": svc.unread_count(db, user)}


@router.post("/inbox/read-all")
def inbox_read_all(body: NoticeReadIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    n = svc.mark_all_notices_read(db, user)
    return {"ok": True, "read": n, "unread": 0}


# ============================================================ 一键载入演示剧本数据（幂等）

@router.post("/bootstrap-demo")
def bootstrap_demo(db: Session = Depends(get_db), user: User = Depends(current_user)):
    from app.discussion_seed import seed_discussion_world
    info = seed_discussion_world(db)
    return {"ok": True, "seed": info, "message": "讨论演示数据已就绪（幂等）。"}


# ============================================================ 编辑值班队列

@editor_router.get("/overview")
def ed_overview(db: Session = Depends(get_db), user: User = Depends(require_roles("editor"))):
    return svc.editor_overview(db)


@editor_router.get("/posts")
def ed_posts(status: str | None = None, db: Session = Depends(get_db),
             user: User = Depends(require_roles("editor"))):
    posts = svc.editor_posts(db, status)
    return {"posts": [editor_post_dict(db, p) for p in posts]}


@editor_router.post("/posts/{post_id}/approve")
def ed_approve(post_id: int, body: ModeratePostIn, db: Session = Depends(get_db),
               user: User = Depends(require_roles("editor"))):
    p = svc.get_post_or_404(db, post_id)
    p = svc.approve_post(db, p, user, body.note or body.reason)
    return {"ok": True, "post": editor_post_dict(db, p)}


@editor_router.post("/posts/{post_id}/reject")
def ed_reject(post_id: int, body: ModeratePostIn, db: Session = Depends(get_db),
              user: User = Depends(require_roles("editor"))):
    p = svc.get_post_or_404(db, post_id)
    reason = body.reason or body.note
    p = svc.reject_post(db, p, user, reason)
    return {"ok": True, "post": editor_post_dict(db, p)}


@editor_router.post("/posts/{post_id}/hide")
def ed_hide(post_id: int, body: ModeratePostIn, db: Session = Depends(get_db),
            user: User = Depends(require_roles("editor"))):
    p = svc.get_post_or_404(db, post_id)
    p = svc.hide_post(db, p, user, body.reason or body.note)
    return {"ok": True, "post": editor_post_dict(db, p)}


@editor_router.post("/posts/{post_id}/restore")
def ed_restore(post_id: int, body: ModeratePostIn, db: Session = Depends(get_db),
               user: User = Depends(require_roles("editor"))):
    p = svc.get_post_or_404(db, post_id)
    p = svc.restore_post(db, p, user, body.note or body.reason)
    return {"ok": True, "post": editor_post_dict(db, p)}


@editor_router.post("/posts/{post_id}/remove")
def ed_remove(post_id: int, body: ModeratePostIn, db: Session = Depends(get_db),
              user: User = Depends(require_roles("editor"))):
    p = svc.get_post_or_404(db, post_id)
    p = svc.remove_post(db, p, user, body.reason or body.note)
    return {"ok": True, "post": editor_post_dict(db, p)}


@editor_router.get("/reports")
def ed_reports(status: str | None = None, db: Session = Depends(get_db),
               user: User = Depends(require_roles("editor"))):
    rs = svc.editor_reports(db, status)
    return {"reports": [report_editor_dict(db, r) for r in rs]}


@editor_router.post("/reports/{report_id}/resolve")
def ed_resolve_report(report_id: int, body: ResolveReportIn, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("editor"))):
    r = svc.get_report_or_404(db, report_id)
    r = svc.resolve_report(db, r, user, body)
    return {"ok": True, "report": report_editor_dict(db, r)}


@editor_router.get("/corrections")
def ed_corrections(db: Session = Depends(get_db), user: User = Depends(require_roles("editor"))):
    cs = svc.editor_corrections(db)
    proposers = {u.id: u.display_name for u in db.query(User).all()}
    return {"corrections": [
        {**correction_brief(c), "proposer_name": proposers.get(c.proposed_by_id, "")} for c in cs
    ]}


@editor_router.post("/corrections/{correction_id}/review")
def ed_review_correction(correction_id: int, body: CorrectionReviewIn,
                         db: Session = Depends(get_db), user: User = Depends(require_roles("editor"))):
    c = svc.get_correction_or_404(db, correction_id)
    c = svc.review_correction(db, c, user, body.decision, body.note)
    return {"ok": True, "correction": correction_brief(c)}


@editor_router.get("/audit/{article_id}")
def ed_audit(article_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("editor"))):
    return svc.audit_payload(db, article_id, user)
