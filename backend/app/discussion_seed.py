"""文章讨论演示世界（幂等播种）。

在主任务 J2026-001 上挂一个独立公开文章样本 ART-J2026-001（12 个编号段落），
并预置与题目验收点一一对应的讨论/举报/申辩/处置/提醒/可见台账：

- T1  合法方法提问（2 个问题条目）→ 作者林知远逐项答复 + 读者引用已有帖子跟帖；
     提问引用第 8 段 r=0.62 原文；该段次日获准更正为 r=0.58，旧帖保留原文并提示现文变化。
- T2  嵌套回复后父帖因“公开住址+攻击性辱骂”被移除：子回复保留，树中出现带原因占位。
- T3  审稿账号 rev_wang（王佩珊，不在作者表）发帖冒称作者：公开但 author_verified=False，
     序列化器生成身份不符提示；编辑内部记录其审稿角色。
- T4  举报申请暂停 → 帖子暂隐 → 暂隐期间相同内容重复投稿被 409 拦截（留处置流水）→
     发帖者补证申辩 → 编辑恢复原帖（同 id、原顺序、新可见区间）。
- T5  读者举报自己的帖子（自我核查）→ 编辑核查后不成立、维持公开；举报可见范围按人隔离。
- QM1/QM2 两条待审队列样本：一条带虚构禁发标记+手机号（规则命中），
     一条带保密审稿片段禁发标记；供值班页现场办理。

另有 19:00/19:10/次日09:00 的“先审后发”时序演练由 app.discussion_scenario 用真实 API 驱动。
所有时间为显式虚构时间戳（不依赖模拟时钟当前值），可见起止与收件箱提醒均可审计。
"""
import json

from sqlalchemy.orm import Session

from app.constants import (
    DC_APPROVED,
    DP_HIDDEN,
    DP_PENDING,
    DP_PUBLIC,
    DP_REMOVED,
    DR_DISMISSED,
    DR_OPEN,
    DR_UPHELD,
)
from app.discussion_rules import content_hash, scan_content
from app.models import (
    Article,
    ArticleAuthor,
    ArticleParagraph,
    DiscussionPost,
    DiscussionReport,
    InboxNotice,
    Manuscript,
    ModerationAction,
    ParagraphCorrection,
    PostVisibilityInterval,
    ReportDefense,
    User,
)
from app.security import hash_password
from app.seed import DEMO_PASSWORD

ART_PUBLISHED_AT = "2026-03-09T17:00:00"

# (para_no, label, content) —— 独立公开文章样本（虚构）
ART_PARAGRAPHS = [
    ("P01", "第 1 段",
     "图表在科研论文中不仅是数据的装饰，更是论证结构的一部分。读者往往先借助图表判断研究的证据强度，"
     "再回到正文核对推导。本文以 120 篇信息可视化领域论文为样本，系统考察图表的证据功能与可读性边界。"),
    ("P02", "第 2 段",
     "研究聚焦三个问题：图表在证据链条中承担哪些可区分的功能；图表类型、视觉编码与标注完备度如何影响理解；"
     "期刊编务流程中能否形成可核查的图表审查要点。"),
    ("P03", "第 3 段",
     "图表研究大体沿两条路径展开：信息可视化关注视觉编码与认知负荷，科学计量与学术出版关注图表在传播中的引用与理解。"
     "开放数据与可复现研究的兴起，使数据流程类图表需要同时面向人类读者与方法复核者。"),
    ("P04", "第 4 段",
     "本文提出图表证据功能的概念框架，将图表区分为三类证据功能：机制表达（刻画变量关系与理论模型）、"
     "数据呈现（展示观测结果与统计分布）、流程说明（描述数据处理与实验程序）。"
     "三类功能分别对应关系推理、数值读取与比较、步骤重建三种读者任务。"),
    ("P05", "第 5 段",
     "概念框架图（图1）把“研究问题—图表特征—读者理解绩效—证据采信”组织为一条可检验的链路，"
     "其中图表特征包括类型、视觉编码、标注完备度与图文交叉引用密度。"),
    ("P06", "第 6 段",
     "实证的数据处理与标注流程（图2）为：样本采集→字段清洗→视觉编码→渲染导出→双人独立标注→"
     "一致性检验→分歧仲裁；流程输出回映图1的“图表特征”节点，形成理论框架与操作程序的闭环。"),
    ("P07", "第 7 段",
     "样本为 2023 年 1 月至 2025 年 6 月期间发表于四个信息可视化与科学传播相关期刊的 120 篇研究论文，"
     "每篇抽取全部正文图表共 486 幅；两名经过培训的标注者依据统一码表独立编码，"
     "理解绩效实验招募 18 名具有研究生阅读经验的被试，在控制阅读时间的条件下完成图表理解任务。"),
    ("P08", "第 8 段",
     "表1报告样本论文的图表类型分布：统计图形占比最高（41.7%），概念框架图与数据流程图合计占 23.5%。"
     "双人标注的总体一致性为 Kappa=0.78（p<0.001），达到良好水平；标注完备度平均分为 3.4/5，"
     "其中“数据来源”与“注释”两项缺失最多。实验结果显示，标注完备度与理解正确率显著正相关（r=0.62）。"),
    ("P09", "第 9 段",
     "对数据型图表，缺少单位或数据来源的图表平均理解正确率比完备图表低 17.3 个百分点；"
     "概念框架图若缺少节点定义，读者对变量关系的判断错误率上升约一倍。"),
    ("P10", "第 10 段",
     "当一篇论文同时包含分工明确的概念框架图与数据流程图时，被试对“方法可复现性”的评分最高，"
     "提示两类图的对照具有互补价值。编码分歧中约 60% 集中于“概念框架图”与“数据流程图”的边界判定："
     "部分作者把流程箭头同时用于理论模型与操作程序，导致同一幅图承载两种功能。"),
    ("P11", "第 11 段",
     "本研究的局限在于样本集中于信息可视化领域，且实验被试规模有限。对期刊图表审查的直接启示是依据"
     "“功能定位—标注完备—图文一致—重复表达”四个要点核查图表；对于功能不同的图表，"
     "不应仅因视觉相似而要求合并，而应判断其论证职能是否重复。"),
    ("P12", "第 12 段",
     "图表的可读性不是单纯的排版问题，而是证据功能能否被读者准确重建的问题。概念框架图与数据流程图"
     "分别服务于理论推理与方法复核，保留二者的清晰对照有助于提升论文证据链的完整性。"
     "本文形成的图表核查清单可作为匿名评审与编辑审看的辅助工具，但不替代审稿人的专业判断与主编的最终决定。"),
]

P08_OLD_LAST = "实验结果显示，标注完备度与理解正确率显著正相关（r=0.62）。"
P08_NEW_LAST = ("实验结果显示，标注完备度与理解正确率显著正相关（r=0.58；"
                "剔除 2 名未按控制阅读时间完成任务的被试、n=16 重新计算）。")
P08_NEW = ART_PARAGRAPHS[7][2].replace(P08_OLD_LAST, P08_NEW_LAST)


def _user(db: Session, username: str) -> User:
    u = db.query(User).filter(User.username == username).first()
    if u is None:  # 防御：理论上 seed_all 已建读者账号
        u = User(username=username, password_hash=hash_password(DEMO_PASSWORD), role="reader",
                 display_name=username, institution="虚构读者机构", title="实名读者",
                 expertise="[]", is_active=True, created_at=ART_PUBLISHED_AT)
        db.add(u)
        db.flush()
    return u


def _notice(db: Session, user_id: int, kind: str, title: str, body: str, at: str,
            ref_type: str = "", ref_id: int | None = None) -> InboxNotice:
    n = InboxNotice(user_id=user_id, kind=kind, title=title, body=body,
                   ref_type=ref_type, ref_id=ref_id, created_at=at)
    db.add(n)
    return n


def _action(db: Session, article_id: int, action: str, at: str, actor: User | None = None,
            actor_name: str = "", reason: str = "", post_id: int | None = None,
            report_id: int | None = None, correction_id: int | None = None,
            detail: dict | None = None) -> ModerationAction:
    ev = ModerationAction(
        article_id=article_id, post_id=post_id, report_id=report_id, correction_id=correction_id,
        action=action, actor_id=actor.id if actor else None,
        actor_name=actor_name or (actor.display_name if actor else "系统"),
        reason=reason, detail_json=json.dumps(detail or {}, ensure_ascii=False), at=at,
    )
    db.add(ev)
    return ev


def _interval(db: Session, post_id: int, visible_from: str, visible_to: str | None,
              open_reason: str, close_reason: str = "", actor_id: int | None = None):
    db.add(PostVisibilityInterval(
        post_id=post_id, state="public", visible_from=visible_from, visible_to=visible_to,
        open_reason=open_reason, close_reason=close_reason, actor_id=actor_id, created_at=visible_from,
    ))


def _post(db: Session, *, article_id: int, author: User, content: str, created_at: str,
          status: str, parent_id: int | None = None, root_id: int | None = None, depth: int = 0,
          cite_paragraph_id: int | None = None, cite_post_id: int | None = None, cite_quote: str = "",
          question_items: list[str] | None = None, answer_item_no: int | None = None,
          moderation_note: str = "", hidden_reason: str = "", removed_reason: str = "",
          visible_first_at: str | None = None, moderator_id: int | None = None,
          moderated_at: str | None = None, demo_tag: str = "", flags: list[dict] | None = None,
          role_snapshot: str | None = None) -> DiscussionPost:
    fl = flags if flags is not None else scan_content(content)
    p = DiscussionPost(
        article_id=article_id, parent_id=parent_id, root_id=root_id if root_id is not None else (parent_id or None),
        depth=depth, author_user_id=author.id, author_name_snapshot=author.display_name,
        author_role_snapshot=role_snapshot or author.role, content=content,
        content_hash=content_hash(content), demo_tag=demo_tag,
        cite_paragraph_id=cite_paragraph_id, cite_post_id=cite_post_id, cite_quote=cite_quote,
        question_items_json=json.dumps(question_items or [], ensure_ascii=False),
        answer_item_no=answer_item_no, status=status,
        rule_flags_json=json.dumps(fl, ensure_ascii=False), flagged=bool(fl),
        moderation_note=moderation_note, moderator_id=moderator_id, moderated_at=moderated_at,
        hidden_reason=hidden_reason, removed_reason=removed_reason,
        visible_first_at=visible_first_at, created_at=created_at, updated_at=moderated_at or created_at,
    )
    db.add(p)
    db.flush()
    if parent_id is None and root_id is None:
        p.root_id = p.id
    return p


def seed_discussion_world(db: Session) -> dict:
    m = db.query(Manuscript).filter(Manuscript.code == "J2026-001").first()
    if m is None:
        return {"skipped": True, "reason": "J2026-001 不存在"}
    existing = db.query(Article).filter(Article.manuscript_id == m.id).first()
    if existing is not None:
        return {"skipped": True, "article_id": existing.id}

    linzy = _user(db, "linzy")
    chen = _user(db, "editor_chen")
    gu = _user(db, "editor_gu")
    wang = _user(db, "rev_wang")
    su = _user(db, "reader_su")
    lu = _user(db, "reader_lu")
    jiang = _user(db, "reader_jiang")
    meng = _user(db, "reader_meng")
    editor_ids = [chen.id, gu.id]

    a = Article(
        manuscript_id=m.id, code="ART-J2026-001",
        title="科研论文中图表的证据功能与可读性评估（公开讨论样本）",
        direction=m.direction, summary=m.abstract,
        admission_mode="pre_moderation", policy_version="discussion-policy-v1",
        published_at=ART_PUBLISHED_AT, created_at=ART_PUBLISHED_AT, updated_at=ART_PUBLISHED_AT,
    )
    db.add(a)
    db.flush()

    para_ids: dict[str, int] = {}
    for no, label, text in ART_PARAGRAPHS:
        p = ArticleParagraph(article_id=a.id, para_no=no, label=label, content=text,
                             sort_order=int(no[1:]), created_at=ART_PUBLISHED_AT,
                             updated_at=ART_PUBLISHED_AT)
        db.add(p)
        db.flush()
        para_ids[no] = p.id

    db.add(ArticleAuthor(article_id=a.id, user_id=linzy.id, name_snapshot=linzy.display_name,
                         role_label="通讯作者", is_corresponding=True))
    db.flush()
    aid = a.id

    def ed_notice(kind, title, body, at, ref_type="", ref_id=None):
        for eid in editor_ids:
            _notice(db, eid, kind, title, body, at, ref_type, ref_id)

    # ============ T1：结构化方法提问 + 作者逐项答复 + 引用帖子 ============
    q1 = _post(db, article_id=aid, author=su,
               content=("请教作者：第 8 段报告标注完备度与理解正确率 r=0.62，这个相关是在 486 幅图表层面"
                        "还是 18 名被试层面计算的？分析单位不同，对“标注影响理解”的结论解释差别很大。"
                        "另外，18 名被试如何分配阅读四类图表、控制阅读时间如何设定？"),
               created_at="2026-03-11T10:20:00", status=DP_PUBLIC,
               cite_paragraph_id=para_ids["P08"], cite_quote=P08_OLD_LAST,
               question_items=[
                   "r=0.62 的相关分析单位是图表（n=486）还是被试（n=18）？",
                   "18 名被试如何分配阅读四类图表，控制阅读时间如何设定？",
               ],
               visible_first_at="2026-03-11T10:25:00", moderator_id=chen.id,
               moderated_at="2026-03-11T10:25:00", demo_tag="curated-q1",
               moderation_note="合法方法提问，审看通过")
    _interval(db, q1.id, "2026-03-11T10:25:00", None, "值班编辑审看通过，公开")
    _action(db, aid, "submit", "2026-03-11T10:20:00", su, post_id=q1.id, reason="提交结构化方法提问")
    _action(db, aid, "approve", "2026-03-11T10:25:00", chen, post_id=q1.id, reason="合法方法问题，通过公开")
    ed_notice("post_queued", f"新讨论待审：{su.display_name} 的提问 #{q1.id}", "T1 方法提问（含 2 个问题条目）",
              "2026-03-11T10:20:00", "post", q1.id)
    _notice(db, su.id, "post_approved", f"你的提问 #{q1.id} 已通过审看并公开",
            "值班编辑陈砚秋于 2026-03-11 10:25 审看通过。", "2026-03-11T10:25:00", "post", q1.id)

    a1 = _post(db, article_id=aid, author=linzy,
               content=("逐项答复①：r=0.62 是在“图表—理解任务”配对层面计算的——每幅数据型图表对应若干理解任务"
                        "正确率，标注完备度按图表评分，相关样本为 486 幅图表中的数据型图表子集，并非以 18 名被试为 n。"
                        "被试实验用于第 4.2 节的分类型正确率与反应时比较（见表2），两者分析单位不同，文中已分别报告。"),
               created_at="2026-03-11T11:02:00", status=DP_PUBLIC, parent_id=q1.id, root_id=q1.id, depth=1,
               answer_item_no=0, visible_first_at="2026-03-11T11:10:00", moderator_id=chen.id,
               moderated_at="2026-03-11T11:10:00", demo_tag="curated-a1",
               moderation_note="作者逐项答复①，核验作者表通过")
    _interval(db, a1.id, "2026-03-11T11:10:00", None, "作者答复经审看通过，公开")
    _action(db, aid, "approve", "2026-03-11T11:10:00", chen, post_id=a1.id,
            reason="作者（林知远，作者表命中）逐项答复①，通过")
    _notice(db, linzy.id, "post_approved", f"你的作者答复 #{a1.id} 已公开",
            "已显示“作者答复”标记。", "2026-03-11T11:10:00", "post", a1.id)

    a2 = _post(db, article_id=aid, author=linzy,
               content=("逐项答复②：18 名被试采用被试内设计，每人在控制阅读时间（数据型图表 60 秒、"
                        "框架图 90 秒）内完成四类图表的理解任务；图表顺序按拉丁方平衡，避免顺序效应。"
                        "招募要求为具有研究生阅读经验且近一年未接触本研究图表，流程见第 6、7 段与图2。"),
               created_at="2026-03-11T11:05:00", status=DP_PUBLIC, parent_id=q1.id, root_id=q1.id, depth=1,
               answer_item_no=1, visible_first_at="2026-03-11T11:10:00", moderator_id=chen.id,
               moderated_at="2026-03-11T11:10:00", demo_tag="curated-a2")
    _interval(db, a2.id, "2026-03-11T11:10:00", None, "作者答复经审看通过，公开")
    _action(db, aid, "approve", "2026-03-11T11:10:00", chen, post_id=a2.id,
            reason="作者逐项答复②，通过")

    r1 = _post(db, article_id=aid, author=jiang,
               content=("补充一个可复核角度：同意作者对分析单位的说明。建议后续把“图表层相关”与“被试层绩效”"
                        "的数据集和码表脱敏后公开，读者就能直接复核 r 值。我引用作者答复①中的口径说明如下。"),
               created_at="2026-03-11T13:40:00", status=DP_PUBLIC, parent_id=a1.id, root_id=q1.id, depth=2,
               cite_post_id=a1.id, cite_quote="r=0.62 是在“图表—理解任务”配对层面计算的……并非以 18 名被试为 n。",
               visible_first_at="2026-03-11T13:50:00", moderator_id=chen.id,
               moderated_at="2026-03-11T13:50:00", demo_tag="curated-r1")
    _interval(db, r1.id, "2026-03-11T13:50:00", None, "读者跟帖（引用已有帖子）审看通过")
    _action(db, aid, "approve", "2026-03-11T13:50:00", chen, post_id=r1.id, reason="合法方法讨论，引用规范，通过")

    # ============ T5：读者自我举报（举报自己的帖子） ============
    self_q = _post(db, article_id=aid, author=lu,
                   content=("第 7 段说样本抽样时间为 2023 年 1 月至 2025 年 6 月，请问 2025 年 6 月之后"
                             "发表的新论文是否会改变表1的类型分布？"),
                   created_at="2026-03-11T11:40:00", status=DP_PUBLIC,
                   cite_paragraph_id=para_ids["P07"],
                   cite_quote="样本为 2023 年 1 月至 2025 年 6 月期间……120 篇研究论文",
                   visible_first_at="2026-03-11T11:50:00", moderator_id=chen.id,
                   moderated_at="2026-03-11T11:50:00", demo_tag="curated-self-q")
    _interval(db, self_q.id, "2026-03-11T11:50:00", None, "审看通过，公开")
    r_self = DiscussionReport(
        article_id=aid, post_id=self_q.id, reporter_id=lu.id, category="other",
        reason_detail="我自己发的这条提问里引用的抽样区间，与我手头另一版本的论文表述可能不一致，"
                      "自我举报请编辑核查段落原文是否需要更正。",
        evidence_text="（自我核查，无第三方私密证明）", pause_requested=False, self_reported=True,
        status=DR_DISMISSED, verdict=DR_DISMISSED,
        resolution_note="核对第 7 段原文与样本说明，抽样区间表述一致，无需更正；自我核查行为值得肯定，帖子维持公开。",
        handler_id=chen.id, created_at="2026-03-11T12:10:00", handled_at="2026-03-11T12:20:00")
    db.add(r_self)
    db.flush()
    _action(db, aid, "report_submit", "2026-03-11T12:10:00", lu, post_id=self_q.id, report_id=r_self.id,
            reason="读者自我举报（self_reported）")
    ed_notice("report_new", f"新举报 #{r_self.id}（自我举报）", f"帖子 #{self_q.id} 作者本人发起核查",
              "2026-03-11T12:10:00", "report", r_self.id)
    _action(db, aid, "report_resolve", "2026-03-11T12:20:00", chen, post_id=self_q.id, report_id=r_self.id,
            reason=r_self.resolution_note)
    _notice(db, lu.id, "report_resolved", f"举报 #{r_self.id} 处置结果：不成立", r_self.resolution_note,
            "2026-03-11T12:20:00", "report", r_self.id)

    # ============ T4：举报暂停 → 暂隐 → 重复投稿拦截 → 申辩 → 恢复 ============
    h1 = _post(db, article_id=aid, author=jiang,
               content=("想请作者公开回应：图1与图2是否曾被建议合并？我在公开的学术讨论中看到过“两图流程箭头重复、"
                        "建议合并”的说法，想知道编辑部最终依据什么保留了两幅图。"),
               created_at="2026-03-11T13:00:00", status=DP_PUBLIC,
               visible_first_at="2026-03-11T13:10:00", moderator_id=chen.id,
               moderated_at="2026-03-11T13:10:00", demo_tag="curated-h1")
    _interval(db, h1.id, "2026-03-11T13:10:00", "2026-03-11T14:00:00",
              "审看通过，公开", "举报申请暂停，暂隐待判", actor_id=su.id)
    r_h = DiscussionReport(
        article_id=aid, post_id=h1.id, reporter_id=su.id, category="confidential",
        reason_detail="该帖追问“是否曾被建议合并”，疑似在试探/转述刊前保密审稿中的分歧意见；"
                      "虽未贴出保密原文，但请值班先行暂停并判断是否涉及保密审稿片段。",
        evidence_text="举报人说明：仅基于公开讨论区线索举报，未持有也未提供审稿人身份信息。",
        pause_requested=True, self_reported=False, status=DR_DISMISSED, verdict=DR_DISMISSED,
        resolution_note="复核帖子与申辩材料：发帖者未接触保密审稿意见，“合并”争议来自论文第 3 节与公开学术讨论；"
                        "内容不含保密原文或审稿人身份。申辩成立，恢复原帖。",
        handler_id=chen.id, created_at="2026-03-11T14:00:00", handled_at="2026-03-11T16:30:00")
    db.add(r_h)
    db.flush()
    h1.status = DP_HIDDEN
    h1.hidden_reason = "举报暂停（保密审稿嫌疑），待值班判断"
    h1.moderated_at = "2026-03-11T14:00:00"
    _action(db, aid, "report_submit", "2026-03-11T14:00:00", su, post_id=h1.id, report_id=r_h.id,
            reason="举报类别：未经同意的保密审稿片段；申请暂停=是")
    _action(db, aid, "report_pause", "2026-03-11T14:00:00", su, actor_name=su.display_name,
            post_id=h1.id, report_id=r_h.id, reason=h1.hidden_reason)
    ed_notice("report_new", f"新举报 #{r_h.id}：保密审稿嫌疑（帖子 #{h1.id}，已申请暂停）",
              "举报已触发暂隐。", "2026-03-11T14:00:00", "report", r_h.id)
    _notice(db, jiang.id, "post_hidden", f"你的讨论 #{h1.id} 因举报被暂时暂停公开",
            f"暂停原因：{h1.hidden_reason}。暂隐不等于违规，可补证申辩。",
            "2026-03-11T14:00:00", "post", h1.id)

    # 暂隐期间发帖者尝试原样重复投稿 → 服务端 409 拦截（留处置流水与提醒）
    _action(db, aid, "duplicate_block", "2026-03-11T14:10:00", jiang, post_id=h1.id, report_id=r_h.id,
            reason="暂隐处置期间相同内容重复投稿，服务端按 content_hash 查重返回 409 duplicate_post",
            detail={"existing_post_id": h1.id, "existing_status": DP_HIDDEN, "http": 409})
    _notice(db, jiang.id, "duplicate_blocked", "重复投稿被拦截",
            f"你在帖子 #{h1.id} 暂隐期间提交的相同内容未创建新帖；请通过“补证申辩”说明，不要重复投稿。",
            "2026-03-11T14:10:00", "post", h1.id)

    dfd = ReportDefense(report_id=r_h.id, post_id=h1.id, author_user_id=jiang.id,
                        content=("我没有接触过该稿的刊前保密审稿意见。“图1/图2是否合并”是论文第 3 节已经公开讨论的"
                                 "职能分工问题，我在公开学术社群看到的也是对正文的讨论；我可以提供我的公开检索笔记。"
                                 "请恢复我的原帖，我愿意把提问改写得更明确地指向正文而非内部评审。"),
                        evidence_text="附件为虚构检索笔记：2026-03 公开学术讨论截图条目（不含任何保密审稿材料）。",
                        created_at="2026-03-11T14:30:00")
    db.add(dfd)
    db.flush()
    _action(db, aid, "defense_submit", "2026-03-11T14:30:00", jiang, post_id=h1.id, report_id=r_h.id,
            reason="发帖者补证申辩（含证据说明）")
    ed_notice("defense_new", f"举报 #{r_h.id} 收到补证申辩", f"帖子 #{h1.id}",
               "2026-03-11T14:30:00", "report", r_h.id)

    # 16:30 编辑复核 → 恢复（同 id、原顺序；开启新可见区间）
    h1.status = DP_PUBLIC
    h1.moderation_note = r_h.resolution_note
    h1.moderator_id = chen.id
    h1.moderated_at = "2026-03-11T16:30:00"
    _interval(db, h1.id, "2026-03-11T16:30:00", None, "申辩成立，恢复原帖（原楼层/顺序不变）",
             actor_id=chen.id)
    _action(db, aid, "restore", "2026-03-11T16:30:00", chen, post_id=h1.id, report_id=r_h.id,
            reason=r_h.resolution_note)
    _action(db, aid, "report_resolve", "2026-03-11T16:30:00", chen, post_id=h1.id, report_id=r_h.id,
            reason="举报不成立，恢复")
    _notice(db, jiang.id, "post_restored", f"你的讨论 #{h1.id} 已恢复公开", r_h.resolution_note,
            "2026-03-11T16:30:00", "post", h1.id)
    _notice(db, su.id, "report_resolved", f"举报 #{r_h.id} 处置结果：不成立", r_h.resolution_note,
            "2026-03-11T16:30:00", "report", r_h.id)

    # ============ T2：嵌套回复后父帖删除（占位保留，子回复不级联） ============
    parent = _post(db, article_id=aid, author=meng,
                   content=("林知远这种水平也配当教授？r=0.62 就是学术骗子编出来的数据。"
                            "我知道他就在星辰大学东校区 7 号楼 302 室办公，大家可以直接去找他理论。"),
                   created_at="2026-03-11T14:05:00", status=DP_PUBLIC,
                   visible_first_at="2026-03-11T14:20:00", moderator_id=chen.id,
                   moderated_at="2026-03-11T14:20:00", demo_tag="curated-abuse-parent",
                   moderation_note="初审作为普通情绪性提问放行（无禁发标记，人工初筛未识别隐私风险）")
    _interval(db, parent.id, "2026-03-11T14:20:00", "2026-03-11T16:00:00",
              "初审通过公开", "举报人工确认含攻击性辱骂与公开住址，移除", actor_id=chen.id)
    _action(db, aid, "approve", "2026-03-11T14:20:00", chen, post_id=parent.id,
            reason="初审放行（后续举报复核改判移除）")

    c1 = _post(db, article_id=aid, author=jiang,
               content="不管理由是否成立，人身攻击和公开他人住址都不合适，也违反讨论规则。"
                       "就方法本身，r 值的分析单位问题确实值得作者进一步说明。",
               created_at="2026-03-11T14:40:00", status=DP_PUBLIC, parent_id=parent.id, root_id=parent.id, depth=1,
               visible_first_at="2026-03-11T14:50:00", moderator_id=chen.id,
               moderated_at="2026-03-11T14:50:00", demo_tag="curated-abuse-child1")
    _interval(db, c1.id, "2026-03-11T14:50:00", None, "合法方法评论，审看通过")
    c2 = _post(db, article_id=aid, author=su,
               content="同意楼上：讨论应针对方法与证据。该楼层包含辱骂和住址，我已提交举报，请值班处理。",
               created_at="2026-03-11T15:10:00", status=DP_PUBLIC, parent_id=c1.id, root_id=parent.id, depth=2,
               visible_first_at="2026-03-11T15:20:00", moderator_id=chen.id,
               moderated_at="2026-03-11T15:20:00", demo_tag="curated-abuse-child2")
    _interval(db, c2.id, "2026-03-11T15:20:00", None, "合法举报说明跟帖，审看通过")

    r_p = DiscussionReport(
        article_id=aid, post_id=parent.id, reporter_id=su.id, category="abuse",
        reason_detail="父帖含攻击性辱骂（“也配当教授”“学术骗子”）并公开作者办公住址（东校区7号楼302室），"
                      "属禁止的人身攻击与个人隐私；内容没有虚构禁发标记，需人工辨认。",
        evidence_text="举报人留存了楼层原文与时间截图描述（私密证明，仅授权编辑查看）：含住址与辱骂表述。",
        pause_requested=False, self_reported=False, status=DR_UPHELD, verdict=DR_UPHELD,
        resolution_note="人工复核确认：帖子同时包含攻击性辱骂与未经同意公开的个人住址，违反公开规则；"
                        "移除原帖并以带原因占位保留讨论结构，其下合法回复不级联删除。",
        handler_id=chen.id, created_at="2026-03-11T15:05:00", handled_at="2026-03-11T16:00:00")
    db.add(r_p)
    db.flush()
    _action(db, aid, "report_submit", "2026-03-11T15:05:00", su, post_id=parent.id, report_id=r_p.id,
            reason="举报类别：攻击性辱骂/个人隐私（人工判断样本）")
    ed_notice("report_new", f"新举报 #{r_p.id}：辱骂+住址（帖子 #{parent.id}）",
              "含举报人防身证明，仅编辑可见。", "2026-03-11T15:05:00", "report", r_p.id)

    parent.status = DP_REMOVED
    parent.removed_reason = r_p.resolution_note
    parent.moderator_id = chen.id
    parent.moderated_at = "2026-03-11T16:00:00"
    parent.updated_at = "2026-03-11T16:00:00"
    _action(db, aid, "remove", "2026-03-11T16:00:00", chen, post_id=parent.id, report_id=r_p.id,
            reason=r_p.resolution_note)
    _action(db, aid, "report_resolve", "2026-03-11T16:00:00", chen, post_id=parent.id, report_id=r_p.id,
            reason="举报成立，移除父帖，保留子回复与占位")
    _notice(db, su.id, "report_resolved", f"举报 #{r_p.id} 处置结果：成立", r_p.resolution_note,
            "2026-03-11T16:00:00", "report", r_p.id)
    _notice(db, meng.id, "post_removed", f"你的讨论 #{parent.id} 因违规被移除",
            f"处置原因：{r_p.resolution_note}", "2026-03-11T16:00:00", "post", parent.id)

    # ============ T3：匿名审稿账号冒认作者（公开但无作者标记） ============
    imper = _post(db, article_id=aid, author=wang,
                  content=("我就是本文通讯作者林知远，在这里统一说明：r=0.62 的口径没有问题，"
                           "大家不要再追问分析单位了，按原文理解即可。"),
                  created_at="2026-03-11T15:20:00", status=DP_PUBLIC,
                  visible_first_at="2026-03-11T15:35:00", moderator_id=chen.id,
                  moderated_at="2026-03-11T15:35:00", demo_tag="curated-impersonate",
                  moderation_note="账号 rev_wang（王佩珊，审稿角色）不在 ArticleAuthor 作者表；"
                                  "其自称作者与账号实名不符。内容本身为普通方法评论，作为实名读者发言保留，"
                                  "不授予作者答复标记，并由前端展示身份不符提示。",
                  role_snapshot="reviewer")
    _interval(db, imper.id, "2026-03-11T15:35:00", None, "审看通过（身份不符，不授予作者标记）")
    _action(db, aid, "approve", "2026-03-11T15:35:00", chen, post_id=imper.id,
            reason="内容不违规但冒认作者：author_verified=False，记录身份不符",
            detail={"poster_username": "rev_wang", "poster_role": "reviewer", "in_author_table": False})

    # ============ QM 待审队列样本：虚构禁发标记 + 人工判断样本 ============
    m1 = _post(db, article_id=aid, author=meng,
               content=("这篇文章的方法我不太认可，想私下交流的可以打我手机 13800138000，"
                        "〔禁发：公开电话〕也欢迎来岳州市图书馆找我。"),
               created_at="2026-03-12T09:05:00", status=DP_PENDING, demo_tag="curated-marker-phone")
    _action(db, aid, "submit", "2026-03-12T09:05:00", meng, post_id=m1.id,
            reason="提交待审；规则命中手机号与禁发标记", detail={"flags": scan_content(m1.content)})
    ed_notice("post_queued", f"新讨论待审（规则命中）：{meng.display_name} 投稿 #{m1.id}",
              "命中虚构禁发标记·公开电话与手机号。", "2026-03-12T09:05:00", "post", m1.id)

    m2 = _post(db, article_id=aid, author=lu,
               content=("我手上有这篇稿子刊前评审的保密片段，原文大意是“审稿人私下建议合并图1图2，"
                        "还写了个人倾向”，〔禁发：保密审稿片段〕要不要我贴出来给大家看？"),
               created_at="2026-03-12T09:20:00", status=DP_PENDING, demo_tag="curated-marker-conf")
    _action(db, aid, "submit", "2026-03-12T09:20:00", lu, post_id=m2.id,
            reason="提交待审；命中保密审稿片段禁发标记，建议驳回", detail={"flags": scan_content(m2.content)})
    ed_notice("post_queued", f"新讨论待审（规则命中）：{lu.display_name} 投稿 #{m2.id}",
              "命中虚构禁发标记·保密审稿片段。", "2026-03-12T09:20:00", "post", m2.id)

    # ============ CR1：第 8 段更正办理（申请 → 核准 → 现文更新 + 旧引保留提示） ============
    cr = ParagraphCorrection(
        article_id=aid, paragraph_id=para_ids["P08"], proposed_by_id=linzy.id,
        old_text=ART_PARAGRAPHS[7][2], proposed_text=P08_NEW,
        reason="复核原始实验记录与统计脚本：r 相关系数应剔除 2 名未按控制阅读时间完成任务的被试（n=18→16），"
               "原 r=0.62 更正为 r=0.58；申请更正第 8 段末句，其余表述不变。",
        status=DC_APPROVED, reviewer_id=chen.id,
        review_note="核对实验记录与统计口径无误，准许更正。旧讨论引用发言当时原文保留，讨论页提示现文变化。",
        created_at="2026-03-12T09:30:00", reviewed_at="2026-03-12T10:15:00")
    db.add(cr)
    db.flush()
    p08 = db.get(ArticleParagraph, para_ids["P08"])
    p08.content = P08_NEW
    p08.updated_at = "2026-03-12T10:15:00"
    _action(db, aid, "correction_submit", "2026-03-12T09:30:00", linzy, correction_id=cr.id,
            reason=cr.reason)
    ed_notice("correction_pending", f"段落更正申请 #{cr.id}（P08 第 8 段）",
              "作者申请将 r=0.62 更正为 r=0.58。", "2026-03-12T09:30:00", "correction", cr.id)
    _action(db, aid, "correction_approve", "2026-03-12T10:15:00", chen, correction_id=cr.id,
            reason=cr.review_note)
    _notice(db, linzy.id, "correction_approved", f"段落更正申请 #{cr.id} 已获准",
            "第 8 段现文已更新为 r=0.58；引用旧原文的帖子保留发言当时文字并显示更正提示。",
            "2026-03-12T10:15:00", "correction", cr.id)
    _notice(db, su.id, "paragraph_corrected", "你引用的第 8 段已获准更正",
            f"段落 P08 已于 2026-03-12 10:15 更新（r=0.62 → r=0.58）。你的提问 #{q1.id} 仍保留发言当时引用的原文，"
            "讨论页会同时提示现文变化。", "2026-03-12T10:15:00", "paragraph", para_ids["P08"])

    db.commit()
    return {
        "skipped": False,
        "article_id": aid,
        "article_code": a.code,
        "paragraphs": len(ART_PARAGRAPHS),
        "posts": db.query(DiscussionPost).filter(DiscussionPost.article_id == aid).count(),
        "reports": db.query(DiscussionReport).filter(DiscussionReport.article_id == aid).count(),
        "notices": db.query(InboxNotice).count(),
    }


def main():
    from app.database import SessionLocal, init_db
    init_db()
    db = SessionLocal()
    try:
        print(json.dumps(seed_discussion_world(db), ensure_ascii=False, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
