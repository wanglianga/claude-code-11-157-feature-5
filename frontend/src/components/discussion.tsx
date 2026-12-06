import { useState } from 'react'
import { Button, Badge, Modal, Field, Banner } from './ui'
import { errText } from '../api'
import {
  createPost,
  createReport,
  CATEGORY_OPTIONS,
  fmtTime,
  type DNode,
} from '../discussion'

// ---------------------------------------------------------------- 准入说明

export function AdmissionBanner({ meta }: { meta: any }) {
  if (!meta) return null
  return (
    <div className="adm-banner">
      <div className="adm-head">
        <Badge color="blue">{meta.mode_label || '先审后发'}</Badge>
        <b>全部新帖与作者回复先经值班编辑审看再公开</b>
        <span className="muted small">值班 {meta.duty_hours}</span>
      </div>
      <p className="adm-text">{meta.policy_text}</p>
    </div>
  )
}

// ---------------------------------------------------------------- 引用展示

export function ParagraphCite({ cite }: { cite: NonNullable<DNode['cite_paragraph']> }) {
  return (
    <div className="cite cite-paragraph">
      <div className="cite-tag">引用段落 · {cite.para_no}（{cite.label}）</div>
      <div className="cite-quote">“{cite.cited_quote}”</div>
      {cite.correction_notice && (
        <div className="cite-correction">
          <Badge color="orange">段落已更正</Badge>
          <span>{cite.correction_notice}</span>
          {cite.correction && (
            <details className="correction-diff">
              <summary>查看更正前后</summary>
              <div className="diff-old">原文：{cite.correction.old_text}</div>
              <div className="diff-new">现文：{cite.correction.proposed_text}</div>
            </details>
          )}
        </div>
      )}
    </div>
  )
}

export function PostCite({ cite }: { cite: NonNullable<DNode['cite_post']> }) {
  return (
    <div className={`cite cite-post ${cite.available ? '' : 'cite-dead'}`}>
      <div className="cite-tag">引用已有帖子 #{cite.post_id}</div>
      <div className="cite-quote">“{cite.quote}”</div>
      {cite.notice && <div className="cite-correction"><Badge color="gray">引用说明</Badge><span>{cite.notice}</span></div>}
    </div>
  )
}

// ---------------------------------------------------------------- 举报弹窗

export function ReportModal({ node, open, onClose, onDone }: {
  node: DNode | null
  open: boolean
  onClose: () => void
  onDone: () => void
}) {
  const [category, setCategory] = useState('other')
  const [detail, setDetail] = useState('')
  const [evidence, setEvidence] = useState('')
  const [pause, setPause] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  if (!node) return null

  const submit = async () => {
    setBusy(true); setError('')
    try {
      await createReport(node.id, {
        category,
        reason_detail: detail || `举报帖子 #${node.id}（类别：${CATEGORY_OPTIONS.find((c) => c.value === category)?.label}）`,
        evidence_text: evidence,
        pause_requested: pause,
      })
      onDone()
      onClose()
      setDetail(''); setEvidence(''); setPause(false); setCategory('other')
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open={open} title={`举报帖子 #${node.id}`} onClose={onClose} wide>
      <div className="report-target">
        <div className="small muted">被举报内容（发言人为 {node.author_name}）：</div>
        <div className="report-target-text">{node.content}</div>
      </div>
      {error && <Banner kind="error">{error}</Banner>}
      <Field label="违规类别">
        <select value={category} onChange={(e) => setCategory(e.target.value)}>
          {CATEGORY_OPTIONS.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
      </Field>
      <Field label="举报说明（必填，至少 2 字）">
        <textarea value={detail} onChange={(e) => setDetail(e.target.value)} placeholder="请说明具体问题，例如含公开电话/住址、辱骂、疑似保密审稿片段、冒认作者等；无禁发标记但需人工辨认的内容也请描述。" />
      </Field>
      <Field label="私密证明材料（可选，仅授权值班编辑可见，不会展示给被举报人或其他读者）">
        <textarea value={evidence} onChange={(e) => setEvidence(e.target.value)} placeholder="如截图描述、来源线索、时间等；普通读者无法通过任何公开接口取回。" />
      </Field>
      <label className="check-line">
        <input type="checkbox" checked={pause} onChange={(e) => setPause(e.target.checked)} />
        <span>申请值班员先行<b>暂隐</b>该争议帖（暂隐是处置中的临时措施，不等于确认违规；发帖者可补证申辩）</span>
      </label>
      <div className="modal-actions">
        <Button variant="ghost" onClick={onClose}>取消</Button>
        <Button variant="danger" disabled={busy} onClick={submit}>{busy ? '提交中…' : '提交举报'}</Button>
      </div>
    </Modal>
  )
}

// ---------------------------------------------------------------- 内联回复框

export function ReplyBox({ articleId, parent, citePost, onDone, onCancel, itemNo, itemLabel }: {
  articleId: number
  parent: DNode
  citePost?: boolean
  onDone: () => void
  onCancel: () => void
  itemNo?: number | null
  itemLabel?: string
}) {
  const [content, setContent] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    if (content.trim().length < 2) { setError('回复内容至少 2 个字'); return }
    setBusy(true); setError('')
    try {
      await createPost(articleId, {
        content: content.trim(),
        parent_id: parent.id,
        ...(citePost ? { cite_post_id: parent.id, cite_quote: (parent.content || '').slice(0, 200) } : {}),
        ...(itemNo !== undefined && itemNo !== null ? { answer_item_no: itemNo } : {}),
      })
      onDone()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="reply-box">
      {itemLabel && <div className="reply-item-label">针对问题条目：{itemLabel}</div>}
      {citePost && <div className="small muted">将引用 #{parent.id} 的发言作为引文（保留当时原文快照）。</div>}
      {error && <Banner kind="error">{error}</Banner>}
      <textarea
        value={content}
        onChange={(e) => setContent(e.target.value)}
        placeholder={itemNo !== undefined && itemNo !== null ? '作者逐项答复内容（同样先经值班审看）…' : '写下你的回复（提交后先由值班编辑审看，通过后公开）…'}
        autoFocus
      />
      <div className="action-bar" style={{ justifyContent: 'flex-end' }}>
        <Button size="sm" variant="ghost" onClick={onCancel}>取消</Button>
        <Button size="sm" disabled={busy} onClick={submit}>{busy ? '提交中…' : '提交回复'}</Button>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- 递归楼层

export function NodeView({ node, articleId, onChanged, depth = 0 }: {
  node: DNode
  articleId: number
  onChanged: () => void
  depth?: number
}) {
  const [replyOpen, setReplyOpen] = useState(false)
  const [citeMode, setCiteMode] = useState(false)
  const [reportOpen, setReportOpen] = useState(false)
  const [notice, setNotice] = useState('')

  if (node.kind === 'tombstone') {
    return (
      <div className="node node-tombstone">
        <div className="tombstone-box">
          <span className="tombstone-icon">▣</span>
          <div>
            <div className="tombstone-title">该楼层（#{node.id}）已被值班编辑移除，讨论结构保留</div>
            <div className="tombstone-reason">处置原因：{node.removed_reason}</div>
            <div className="small muted">原内容与作者信息不再公开；其下合法回复保留。处置时间 {fmtTime(node.moderated_at || node.created_at)}</div>
          </div>
        </div>
        {node.children.length > 0 && (
          <div className="node-children">
            {node.children.map((c) => <NodeView key={c.id} node={c} articleId={articleId} onChanged={onChanged} depth={depth + 1} />)}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className={`node ${node.author_verified ? 'node-author' : ''}`}>
      <div className="node-head">
        <span className="node-name">{node.author_name}</span>
        {node.author_verified && <Badge color="green">✓ {node.author_badge || '作者答复'}</Badge>}
        {node.answer_item_no !== null && node.answer_item_no !== undefined && (
          <Badge color="blue">答复条目 {node.answer_item_no + 1}</Badge>
        )}
        <span className="node-time muted">{fmtTime(node.created_at)}</span>
        {node.status !== 'public' && <Badge color="orange">{node.status_label}</Badge>}
      </div>
      {node.identity_notice && <div className="identity-notice"><Badge color="orange">身份核验</Badge><span>{node.identity_notice}</span></div>}
      <div className="node-content whitespace-pre-wrap">{node.content}</div>
      {node.cite_paragraph && <ParagraphCite cite={node.cite_paragraph} />}
      {node.cite_post && <PostCite cite={node.cite_post} />}
      {node.question_items.length > 0 && (
        <ol className="question-items">
          {node.question_items.map((q, i) => <li key={i}><span className="q-no">问{i + 1}</span>{q}</li>)}
        </ol>
      )}
      <div className="node-actions">
        <button className="link-btn" onClick={() => { setCiteMode(false); setReplyOpen((v) => !v); setNotice('') }}>回复</button>
        <button className="link-btn" onClick={() => { setCiteMode(true); setReplyOpen(true) }}>引用此帖</button>
        <button className="link-btn link-danger" onClick={() => setReportOpen(true)}>举报</button>
        {notice && <span className="small green-text">{notice}</span>}
      </div>
      {replyOpen && (
        <ReplyBox
          articleId={articleId}
          parent={node}
          citePost={citeMode}
          onDone={() => { setReplyOpen(false); setNotice('已提交，等待值班编辑审看'); onChanged() }}
          onCancel={() => setReplyOpen(false)}
        />
      )}
      <ReportModal node={node} open={reportOpen} onClose={() => setReportOpen(false)} onDone={() => { onChanged(); setNotice('举报已提交值班队列') }} />
      {node.children.length > 0 && (
        <div className="node-children">
          {node.children.map((c) => <NodeView key={c.id} node={c} articleId={articleId} onChanged={onChanged} depth={depth + 1} />)}
        </div>
      )}
    </div>
  )
}
