"""讨论内容准入的确定性规则与公开规则文案。

本平台选择 **先审后发（pre_moderation）**：所有新帖与回复（含作者逐项答复）
一律先进入值班编辑队列，人工审看通过后才进入公开树。

服务端规则只做“明确禁发标记 / 手机号 / 少量辱骂词 / 自称作者”的确定性识别，
结果作为队列高亮与处置参考；**不接入模型识别未知违规**。未带任何标记、
但需要人工辨认的隐私或保密内容（如改写过的保密审稿片段）不会被规则拦截，
只会在值班审看时由编辑判断——因为全部内容审看前均不公开，这类内容同样不会暴露。
"""
import re

from app.constants import (
    ABUSE_LEXICON,
    DUTY_END_HOUR,
    DUTY_START_HOUR,
    DUTY_HOURS_TEXT,
    FORBIDDEN_MARKER_CATALOG,
    PHONE_PATTERN,
    SELF_AUTHOR_CLAIM_PATTERN,
    ADMISSION_PRE_MODERATION,
    ADMISSION_MODES,
)

_MARKER_RES = [(m["code"], m["label"], re.compile(m["pattern"])) for m in FORBIDDEN_MARKER_CATALOG]
_PHONE_RE = re.compile(PHONE_PATTERN)
_CLAIM_RE = re.compile(SELF_AUTHOR_CLAIM_PATTERN)


def scan_content(text: str) -> list[dict]:
    """返回确定性命中列表 [{code,label,match}]；无命中返回 []。"""
    hits: list[dict] = []
    for code, label, rx in _MARKER_RES:
        m = rx.search(text or "")
        if m:
            hits.append({"code": code, "label": label, "match": m.group(0)[:80]})
    m = _PHONE_RE.search(text or "")
    if m:
        hits.append({"code": "phone_number", "label": "疑似公开手机号", "match": m.group(0)})
    for word in ABUSE_LEXICON:
        if word in (text or ""):
            hits.append({"code": "abuse_word", "label": f"明确辱骂词：{word}", "match": word})
            break
    m = _CLAIM_RE.search(text or "")
    if m:
        hits.append({"code": "impersonation_claim", "label": "文本自称本文作者（需与作者表核验）",
                     "match": m.group(0)[:60]})
    # 去重（同 code 只保留一条）
    seen: set[str] = set()
    out = []
    for h in hits:
        if h["code"] in seen:
            continue
        seen.add(h["code"])
        out.append(h)
    return out


def normalize_content(text: str) -> str:
    """内容归一化用于重复投稿哈希：去首尾空白与所有空白差异。"""
    return re.sub(r"\s+", "", (text or "").strip())


def content_hash(text: str) -> str:
    import hashlib
    return hashlib.sha256(normalize_content(text).encode("utf-8")).hexdigest()


POLICY_TITLE = "公开讨论与值班审看规则（先审后发）"

POLICY_TEXT = (
    "本平台讨论区采用【先审后发】准入：读者的新帖、跟帖、引用，以及作者的逐项答复，"
    "提交后都先进入值班编辑队列，经值班编辑人工审看通过后才会公开；在审看完成前，"
    "任何其他读者都看不到该内容。\n"
    f"值班时间为{DUTY_HOURS_TEXT}（模拟时钟）。非值班时段提交的合法讨论需等待下一个值班时段处理："
    "例如 19:00 提交的合法问题，次日 09:00 值班编辑处理后才公开，等待约 14 小时；"
    "19:10 提交、需人工辨认的保密审稿片段会与合法问题一同留在队列中，次日 09:00 被驳回，"
    "自始至终不会公开。\n"
    "服务端会对虚构禁发标记（如〔禁发：公开电话〕〔禁发：攻击性辱骂〕〔禁发：保密审稿片段〕）、"
    "明确手机号与少量辱骂词做确定性标记并在队列中高亮，但不做模型识别；未带标记的隐私、"
    "保密内容由值班员人工判断。本方式的代价是合法讨论不能即时出现、每条投稿都需人工处理；"
    "其边界是：审看前违规内容不会进入读者视野。对于已公开后又被举报、暂隐或移除的内容，"
    "平台会记录每次可见的起止时间；内容删除或驳回不保证所有曾看到的人已经遗忘，"
    "平台也不会宣称“删除后所有人都看不到”。\n"
    "禁止内容：公开电话/住址等个人隐私、攻击性辱骂与人身攻击、未经同意的刊前保密审稿片段、"
    "冒认作者身份。允许质疑结论、要求补充方法与作者更正。读者以本地实名绑定账号公开署名；"
    "只有账号与该文作者表对应时才显示“作者答复”标记，任何账号在正文自称作者都不改变该标记。\n"
    "举报可请求值班员先行暂停争议帖的公开（暂隐不等于确认违规）；发帖者可补证申辩，"
    "编辑恢复时仍是原帖且保留原楼层顺序。公开帖后被移除的，引用它的合法回复不级联删除，"
    "讨论树以带处置原因的占位保留结构；举报材料中的原内容与举报人防身证明仅限授权编辑查看。"
)

ADMISSION_INFO = {
    "mode": ADMISSION_PRE_MODERATION,
    "mode_label": ADMISSION_MODES[ADMISSION_PRE_MODERATION],
    "duty_hours": DUTY_HOURS_TEXT,
    "duty_start_hour": DUTY_START_HOUR,
    "duty_end_hour": DUTY_END_HOUR,
    "policy_title": POLICY_TITLE,
    "policy_text": POLICY_TEXT,
    "marker_catalog": FORBIDDEN_MARKER_CATALOG,
    "human_judgment_samples": [
        {
            "key": "confidential_snippet",
            "desc": "19:10 跟帖改写/引用刊前保密审稿意见（含保密标记串与审稿人个人倾向），"
                    "不含任何虚构禁发标记，规则无命中，由次日 09:00 值班员人工辨认后驳回，从未公开。",
        },
        {
            "key": "privacy_abuse_natural",
            "desc": "主帖以自然语言公布作者办公住址并使用“学术骗子”等攻击表述，"
                    "无禁发标记、无手机号，经举报与人工判断确认隐私与辱骂，移除并保留占位。",
        },
    ],
}
