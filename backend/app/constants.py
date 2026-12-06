"""全局常量：角色、稿件/轮次/邀约/报告状态机。

本平台为本地虚构演示系统：所有时间均由“可推进模拟时钟”产生，
所有账号、机构、正文、图表均为虚构数据，不连接任何外部邮箱或论文数据库。
"""

ROLE_AUTHOR = "author"
ROLE_EDITOR = "editor"
ROLE_REVIEWER = "reviewer"
ROLE_CHIEF = "chief"
ROLE_READER = "reader"

ROLE_LABELS = {
    ROLE_AUTHOR: "通讯作者",
    ROLE_EDITOR: "责任编辑",
    ROLE_REVIEWER: "审稿人",
    ROLE_CHIEF: "主编",
    ROLE_READER: "实名读者",
}

# ---- 稿件状态 ----
MS_SUBMITTED = "submitted"              # 已投稿，等待责任编辑匿名检查
MS_ANONYMITY_FIX = "anonymity_fix"       # 匿名材料被退回，作者补正
MS_REVIEWING = "reviewing"               # 评审轮进行中（邀稿/审稿/齐备/已建议）
MS_REVISION = "revision_requested"      # 主编已作返修决定，作者处理正式返修
MS_ACCEPTED = "accepted"                 # 主编确认录用
MS_REJECTED = "rejected"                 # 主编确认拒稿
MS_WITHDRAWN = "withdrawn"               # 作者撤稿

MS_STATUS_LABELS = {
    MS_SUBMITTED: "待匿名检查",
    MS_ANONYMITY_FIX: "匿名补正中",
    MS_REVIEWING: "评审中",
    MS_REVISION: "返修中",
    MS_ACCEPTED: "已录用",
    MS_REJECTED: "已拒稿",
    MS_WITHDRAWN: "已撤稿",
}

# ---- 评审轮状态 ----
RND_ANON_CHECK = "anonymity_check"       # 新稿匿名检查（新一轮）
RND_RECRUITING = "recruiting"            # 候选核准 / 发邀请 / 补空席
RND_REVIEWING = "reviewing"              # 已有审稿人接受
RND_REPORTS_READY = "reports_ready"      # 两份有效报告齐备
RND_RECOMMENDED = "recommended"          # 责任编辑已提出建议
RND_DECIDED = "decided"                  # 主编已确认决定
RND_CLOSED_WITHDRAWN = "closed_withdrawn"

RND_STATUS_LABELS = {
    RND_ANON_CHECK: "匿名检查",
    RND_RECRUITING: "组轮邀稿",
    RND_REVIEWING: "审稿中",
    RND_REPORTS_READY: "报告齐备",
    RND_RECOMMENDED: "编辑已建议",
    RND_DECIDED: "决定已发",
    RND_CLOSED_WITHDRAWN: "撤稿关闭",
}

# ---- 邀约 / 评审任务状态 ----
ASG_PENDING = "pending"          # 待回复
ASG_ACCEPTED = "accepted"        # 已接受（正式席位任务，未交报告）
ASG_SUBMITTED = "submitted"      # 已接受且已提交正式报告
ASG_REJECTED = "rejected"        # 审稿人拒绝
ASG_TIMEOUT = "timed_out"        # 超时未回复
ASG_WITHDRAWN = "withdrawn"      # 撤回（编辑撤邀约 / 审稿人接受后退出 / 撤稿关闭 / 报告失效）
ASG_CLOSED_FULL = "closed_full"  # 争最后一席落败，席位已满自动关闭

ASG_STATUS_LABELS = {
    ASG_PENDING: "待回复",
    ASG_ACCEPTED: "已接受",
    ASG_SUBMITTED: "已提交报告",
    ASG_REJECTED: "已拒绝",
    ASG_TIMEOUT: "已超时",
    ASG_WITHDRAWN: "已撤回/退出",
    ASG_CLOSED_FULL: "席位已满关闭",
}

# 占据正式席位的状态（每轮至多 2 个）
FORMAL_ASG_STATUSES = (ASG_ACCEPTED, ASG_SUBMITTED)

# ---- 报告发放状态（本系统只采用“逐份审看后单独开放”一种协议）----
REL_UNRELEASED = "unreleased"   # 审稿人已交，责任编辑尚未审看开放
REL_RELEASED = "released"       # 经编辑审看，已单独开放给作者

# ---- 主编决定 ----
DEC_ACCEPT = "accept"
DEC_MINOR = "minor_revise"
DEC_MAJOR = "major_revise"
DEC_REJECT = "reject"

DECISION_LABELS = {
    DEC_ACCEPT: "接收",
    DEC_MINOR: "小修后接收",
    DEC_MAJOR: "大修后再审",
    DEC_REJECT: "拒稿",
}

# 回复逐条处理方式
RES_CHANGED = "changed"                # 已按意见修改（须填位置）
RES_NOT_ADOPTED = "not_adopted"       # 未采纳（须说明理由）
RES_DRAFT = "draft"                   # 草稿/未完成

# 模拟时钟起点：虚构故事第 1 日 09:00（2026-03-02 周一）
SIM_BASE_ISO = "2026-03-02T09:00:00"

# 邀请回复时限（模拟天）
INVITATION_DEADLINE_DAYS = 5

# ============================================================
# 文章公开讨论与编辑值班办理（feature-5）
# ============================================================

# 内容准入方式：本平台采用“先审后发”——所有新帖与回复（含作者答复）
# 先进入值班编辑队列，审看通过后才公开；违规内容不会在审看前暴露，
# 代价是合法讨论在非值班时段/排队期间需要等待，且每条都必须人工处理。
ADMISSION_PRE_MODERATION = "pre_moderation"
ADMISSION_MODES = {
    ADMISSION_PRE_MODERATION: "先审后发（值班编辑审看通过后公开）",
}

# 值班时间（每日 09:00–17:00，本地虚构模拟时钟）
DUTY_START_HOUR = 9
DUTY_END_HOUR = 17
DUTY_HOURS_TEXT = "每日 09:00–17:00"

# 讨论帖状态机
DP_PENDING = "pending"        # 已提交，待值班审看（从未公开）
DP_PUBLIC = "public"          # 审看通过，公开可读
DP_HIDDEN = "hidden"          # 举报/值班暂隐，处置中（≠确认违规）
DP_REJECTED = "rejected"      # 审看驳回（从未公开，仅本人与编辑可见处置说明）
DP_REMOVED = "removed"        # 曾公开、后确认违规移除（公开树保留占位）

DP_STATUS_LABELS = {
    DP_PENDING: "待值班审看",
    DP_PUBLIC: "已公开",
    DP_HIDDEN: "暂隐待判",
    DP_REJECTED: "已驳回（未公开）",
    DP_REMOVED: "已移除（占位保留）",
}

# 举报状态
DR_OPEN = "open"
DR_UPHELD = "upheld"          # 举报成立
DR_DISMISSED = "dismissed"    # 举报不成立

DR_STATUS_LABELS = {
    DR_OPEN: "待值班判断",
    DR_UPHELD: "举报成立",
    DR_DISMISSED: "举报不成立",
}

# 举报类别（人工判断样本 + 虚构禁发标记对应类别）
REPORT_CATEGORIES = [
    ("privacy", "公开电话/住址等个人隐私"),
    ("abuse", "攻击性辱骂/人身攻击"),
    ("confidential", "未经同意的保密审稿片段"),
    ("impersonation", "冒认作者/身份不符"),
    ("spam", "广告/重复投稿"),
    ("other", "其他违反公开讨论规则"),
]
REPORT_CATEGORY_LABELS = dict(REPORT_CATEGORIES)

# 段落更正文段办理状态
DC_PENDING = "pending"
DC_APPROVED = "approved"
DC_REJECTED = "rejected"
DC_STATUS_LABELS = {
    DC_PENDING: "更正申请待审",
    DC_APPROVED: "更正已获准",
    DC_REJECTED: "更正未获准",
}

# 站内提醒类型（InboxNotice.kind）
NOTICE_KINDS = {
    "post_queued": "新帖进入值班队列",
    "post_approved": "投稿已审看公开",
    "post_rejected": "投稿被驳回",
    "post_hidden": "帖子被暂隐",
    "post_restored": "帖子申辩后恢复",
    "post_removed": "帖子被移除",
    "report_new": "新举报待判断",
    "report_resolved": "举报处置结果",
    "defense_new": "发帖者提交补证申辩",
    "duplicate_blocked": "重复投稿被拦截",
    "correction_pending": "段落更正申请待审",
    "correction_approved": "段落更正已获准",
    "correction_rejected": "段落更正未获准",
    "paragraph_corrected": "引用段落已更正",
}

# 虚构禁发标记目录：服务端只做确定性标记/特征识别并在队列中高亮，
# 不接模型识别未知违规；未带标记的保密/隐私内容由值班员人工判断。
FORBIDDEN_MARKER_CATALOG = [
    {"code": "marker_phone", "label": "虚构禁发标记·公开电话",
     "pattern": r"[【〔\[{]\s*禁发[：:]\s*(?:公开)?(?:电话|手机号|联系方式)\s*[】〕\]\}]"},
    {"code": "marker_address", "label": "虚构禁发标记·住址",
     "pattern": r"[【〔\[{]\s*禁发[：:]\s*(?:家庭|单位)?(?:住址|地址|住所)\s*[】〕\]\}]"},
    {"code": "marker_abuse", "label": "虚构禁发标记·攻击性辱骂",
     "pattern": r"[【〔\[{]\s*禁发[：:]\s*(?:攻击性)?(?:辱骂|人身攻击|谩骂)\s*[】〕\]\}]"},
    {"code": "marker_confidential", "label": "虚构禁发标记·保密审稿片段",
     "pattern": r"[【〔\[{]\s*禁发[：:]\s*(?:保密)?(?:审稿|评审)?(?:意见|片段|内容)\s*[】〕\]\}]"},
]

# 确定性手机号特征（11 位大陆手机号，虚构演示数据同样命中）
PHONE_PATTERN = r"(?<!\d)1[3-9]\d{9}(?!\d)"

# 少量明确辱骂词（确定性词表；不追求识别变体，未知辱骂靠人工）
ABUSE_LEXICON = ["蠢货", "白痴", "傻逼", "草泥马", "滚蛋", "人渣"]

# 文本自称作者的确定性特征（用于冒认作者队列预警；最终标记以作者表为准）
SELF_AUTHOR_CLAIM_PATTERN = r"(?:我就是|我是|本人是|本人为)\s*(?:本文|这篇(?:论文|文章|稿子)?|该文)?\s*(?:通讯)?作者(?:林知远)?|我作为本文(?:通讯)?作者"
