import { useState } from 'react'
import { errText } from '../api'
import { Button, Badge, Card, Field, Banner, Loading, Empty, Tabs, Modal, useAsync } from '../components/ui'
import {
  edOverview, edPosts, edActPost, edReports, edResolve, edCorrections, edReviewCorrection,
  edAudit, fmtTime, STATUS_COLOR, CATEGORY_OPTIONS, type ReportItem, type AuditPayload,
} from '../discussion'

const POST_FILTERS = [
  { key: 'pending', label: '待审' },
  { key: 'open-reports', label: '举报' },
  { key: 'corrections', label: '更正' },
  { key: 'audit', label: '审计台账' },
]

export default function EditorDutyQueuePage() {
  const [tab, setTab] = useState('pending')
  const { data: overview, reload: reloadOverview } = useAsync(() => edOverview(), [])
  const counts = overview
    ? [
        { label: '待审帖子', value: overview.pending_posts, color: 'orange' },
        { label: '规则命中待审', value: overview.flagged_pending_posts, color: 'red' },
        { label: '未决举报', value: overview.open_reports, color: 'red' },
        { label: '暂隐待判', value: overview.hidden_posts, color: 'orange' },
        { label: '更正申请', value: overview.pending_corrections, color: 'blue' },
      ]
    : []

  return (
    <div>
      <div className="page-head">
        <h1>编辑值班队列 · 文章讨论办理</h1>
        <p>值班时间每日 09:00–17:00（模拟时钟）。先审后发：每条新帖与作者回复都需人工处理；举报暂隐与确认违规分开；处置、可见起止与提醒投递全部留痕。</p>
      </div>

      <div className="stat-row">
        {counts.map((c) => (
          <div key={c.label} className={`stat-card stat-${c.color}`}>
            <div className="stat-value">{c.value}</div>
            <div className="stat-label">{c.label}</div>
          </div>
        ))}
      </div>

      <Tabs active={tab} onChange={setTab} tabs={POST_FILTERS} />

      {tab === 'pending' && <PostQueue onChanged={reloadOverview} />}
      {tab === 'open-reports' && <ReportQueue onChanged={reloadOverview} />}
      {tab === 'corrections' && <CorrectionQueue onChanged={reloadOverview} />}
      {tab === 'audit' && <AuditLedger />}
    </div>
  )
}

// ============================================================ 帖子审看队列

function PostQueue({ onChanged }: { onChanged: () => void }) {
  const [status, setStatus] = useState('pending')
  const [tick, setTick] = useState(0)
  const { data, loading, error, reload } = useAsync(() => edPosts(status || undefined), [status, tick])
  const [action, setAction] = useState<{ post: any; kind: string } | null>(null)

  const refresh = () => { reload(); onChanged() }

  return (
    <div>
      <div className="filter-row">
        {['pending', 'public', 'hidden', 'rejected', 'removed', ''].map((s) => (
          <Button key={s || 'all'} size="sm" variant={status === s ? 'primary' : 'ghost'}
            onClick={() => setStatus(s)}>
            {s === '' ? '全部' : { pending: '待审', public: '已公开', hidden: '暂隐', rejected: '已驳回', removed: '已移除' }[s]}
          </Button>
        ))}
        <Button size="sm" variant="ghost" onClick={() => setTick((x) => x + 1)}>刷新</Button>
      </div>
      {error && <Banner kind="error">{error}</Banner>}
      {loading ? <Loading /> : !data?.posts.length ? <Card><Empty text="该状态下没有帖子。" /></Card> : (
        <div className="editor-post-list">
          {data.posts.map((p) => (
            <Card key={p.id} className={`editor-post-card ep-${p.status}`}>
              <div className="ep-head">
                <div className="ep-poster">
                  <b>{p.poster?.display_name || `用户#${p.author_user_id}`}</b>
                  <span className="small muted mono"> {p.poster?.username} · {p.poster?.role_label} · {p.poster?.institution}</span>
                  {p.author_verified && <Badge color="green">本文作者表命中</Badge>}
                  {p.identity_mismatch && <Badge color="red">冒认作者嫌疑：不在作者表且自称作者</Badge>}
                </div>
                <div className="ep-meta">
                  <Badge color={STATUS_COLOR[p.status] || 'gray'}>{p.status_label}</Badge>
                  <span className="small muted">#{p.id} · {fmtTime(p.created_at)}</span>
                </div>
              </div>
              {p.demo_tag && <div className="small muted">演示标记：{p.demo_tag}</div>}
              <div className="ep-content whitespace-pre-wrap">{p.content}</div>
              {p.cite_paragraph_id && (
                <div className="small">引用段落 ID #{p.cite_paragraph_id}{p.cite_post_id ? ` · 引用帖 #${p.cite_post_id}` : ''}</div>
              )}
              {p.rule_flags?.length > 0 && (
                <div className="flag-row">
                  {p.rule_flags.map((f: any, i: number) => (
                    <Badge key={i} color="red">规则命中：{f.label}{f.match ? `（${f.match}）` : ''}</Badge>
                  ))}
                </div>
              )}
              {p.moderation_note && <div className="ep-note"><b>已有处置说明：</b>{p.moderation_note}</div>}
              {p.hidden_reason && <div className="ep-note"><b>暂隐原因：</b>{p.hidden_reason}</div>}
              {p.removed_reason && <div className="ep-note"><b>移除原因：</b>{p.removed_reason}</div>}
              {p.intervals?.length > 0 && (
                <div className="interval-line small muted">
                  可见区间：{p.intervals.map((iv: any, i: number) => (
                    <span key={iv.id} className="interval-chip">
                      {i + 1}. {fmtTime(iv.visible_from)} → {iv.visible_to ? fmtTime(iv.visible_to) : '至今'}
                    </span>
                  ))}
                </div>
              )}
              <div className="ep-actions">
                {p.status === 'pending' && (
                  <>
                    <Button size="sm" variant="success" onClick={() => setAction({ post: p, kind: 'approve' })}>审看通过 · 公开</Button>
                    <Button size="sm" variant="danger" onClick={() => setAction({ post: p, kind: 'reject' })}>驳回（未公开）</Button>
                  </>
                )}
                {p.status === 'public' && (
                  <>
                    <Button size="sm" variant="secondary" onClick={() => setAction({ post: p, kind: 'hide' })}>暂隐待判</Button>
                    <Button size="sm" variant="danger" onClick={() => setAction({ post: p, kind: 'remove' })}>确认违规 · 移除占位</Button>
                  </>
                )}
                {p.status === 'hidden' && (
                  <>
                    <Button size="sm" variant="success" onClick={() => setAction({ post: p, kind: 'restore' })}>恢复原帖</Button>
                    <Button size="sm" variant="danger" onClick={() => setAction({ post: p, kind: 'remove' })}>确认违规 · 移除</Button>
                  </>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
      {action && (
        <PostActionModal
          post={action.post}
          kind={action.kind}
          onClose={() => setAction(null)}
          onDone={() => { setAction(null); refresh() }}
        />
      )}
    </div>
  )
}

function PostActionModal({ post, kind, onClose, onDone }: { post: any; kind: string; onClose: () => void; onDone: () => void }) {
  const titles: Record<string, string> = {
    approve: `通过审看并公开帖子 #${post.id}`,
    reject: `驳回帖子 #${post.id}（从未公开）`,
    hide: `暂隐帖子 #${post.id}（处置中，非违规结论）`,
    restore: `恢复帖子 #${post.id}（原帖原顺序）`,
    remove: `移除帖子 #${post.id}（公开树保留原因占位）`,
  }
  const needReason = kind === 'reject' || kind === 'hide' || kind === 'remove'
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    if (needReason && text.trim().length < 2) { setError('该处置必须填写原因（将向投稿者/公开占位展示）'); return }
    setBusy(true); setError('')
    try {
      await edActPost(post.id, kind as any, { reason: text, note: text })
      onDone()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open title={titles[kind] || kind} onClose={onClose}>
      <div className="modal-post-preview">{post.content}</div>
      {error && <Banner kind="error">{error}</Banner>}
      <Field label={needReason ? '处置原因（必填）' : '备注（可选）'}>
        <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={
            kind === 'reject' ? '例如：内容披露未公开的刊前保密审稿片段（含保密标记与个人倾向），人工判定违规。'
              : kind === 'remove' ? '例如：含攻击性辱骂与公开住址，违反公开规则；移除原帖并保留占位。'
                : kind === 'hide' ? '例如：举报涉及保密审稿嫌疑，先行暂停公开待核。'
                  : '审看备注'
          } />
      </Field>
      <div className="modal-actions">
        <Button variant="ghost" onClick={onClose}>取消</Button>
        <Button variant={kind === 'approve' || kind === 'restore' ? 'success' : 'danger'} disabled={busy} onClick={submit}>
          {busy ? '处理中…' : '确认办理'}
        </Button>
      </div>
    </Modal>
  )
}

// ============================================================ 举报判断

function ReportQueue({ onChanged }: { onChanged: () => void }) {
  const [showAll, setShowAll] = useState(false)
  const [tick, setTick] = useState(0)
  const { data, loading, error, reload } = useAsync(() => edReports(showAll ? undefined : 'open'), [showAll, tick])
  const [resolve, setResolve] = useState<ReportItem | null>(null)
  const refresh = () => { reload(); onChanged() }

  return (
    <div>
      <div className="filter-row">
        <Button size="sm" variant={!showAll ? 'primary' : 'ghost'} onClick={() => setShowAll(false)}>未决举报</Button>
        <Button size="sm" variant={showAll ? 'primary' : 'ghost'} onClick={() => setShowAll(true)}>全部举报</Button>
        <Button size="sm" variant="ghost" onClick={() => setTick((x) => x + 1)}>刷新</Button>
      </div>
      {error && <Banner kind="error">{error}</Banner>}
      {loading ? <Loading /> : !data?.reports.length ? <Card><Empty text="没有举报单。" /></Card> : (
        <div className="editor-report-list">
          {data.reports.map((r) => (
            <Card key={r.id} className="editor-report-card">
              <div className="ep-head">
                <div>
                  <b>举报单 #{r.id}</b>
                  <Badge color={STATUS_COLOR[r.status] || 'gray'}>{r.status_label}</Badge>
                  <Badge color="blue">{r.category_label}</Badge>
                  {r.self_reported && <Badge color="gray">举报人=发帖者（自我举报）</Badge>}
                  {r.pause_requested && <Badge color="orange">已申请暂停</Badge>}
                </div>
                <span className="small muted">{fmtTime(r.created_at)}</span>
              </div>
              <div className="report-parties small">
                举报人：<b>{r.reporter?.display_name}</b>（{r.reporter?.username} / {r.reporter?.role_label} / {r.reporter?.institution}）
                {' '}→ 被举报帖子 #{r.post_id}，发帖人：<b>{r.post?.author_name_snapshot}</b>
                {r.post?.poster && <span className="muted">（账号 {r.post.poster.username}，角色 {r.post.poster.role_label}；作者表命中：{r.post.author_verified ? '是' : '否'}）</span>}
              </div>
              <div className="report-detail"><b>举报说明：</b>{r.reason_detail}</div>
              {r.evidence_text && (
                <div className="evidence-box">
                  <div className="evidence-title">🔒 举报人防身证明 / 私密材料（仅授权编辑可见，不进入任何读者 DTO）</div>
                  <div>{r.evidence_text}</div>
                </div>
              )}
              <div className="modal-post-preview">
                <div className="small muted">被举报原帖内容（编辑可见，移除后仍留档于处置记录）：</div>
                <div className="whitespace-pre-wrap">{r.post?.content}</div>
                <div className="small muted">帖子状态：{r.post?.status_label}</div>
              </div>
              {r.defenses.length > 0 && (
                <div className="defense-list">
                  {r.defenses.map((d) => (
                    <div key={d.id} className="defense-item editor-defense">
                      <div className="small muted">补证申辩 · {d.author_name} · {fmtTime(d.created_at)}</div>
                      <div>{d.content}</div>
                      {d.evidence_text && <div className="small">证据：{d.evidence_text}</div>}
                    </div>
                  ))}
                </div>
              )}
              {r.handled_at ? (
                <div className={`report-verdict ${r.verdict === 'upheld' ? 'verdict-upheld' : 'verdict-dismissed'}`}>
                  <b>已处置：{r.verdict === 'upheld' ? '成立' : '不成立'}（{fmtTime(r.handled_at)}）</b>
                  <div>{r.resolution_note}</div>
                </div>
              ) : (
                <div className="ep-actions">
                  <Button size="sm" onClick={() => setResolve(r)}>值班判断并办理</Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
      {resolve && <ResolveModal report={resolve} onClose={() => setResolve(null)} onDone={() => { setResolve(null); refresh() }} />}
    </div>
  )
}

function ResolveModal({ report, onClose, onDone }: { report: ReportItem; onClose: () => void; onDone: () => void }) {
  const [verdict, setVerdict] = useState<'upheld' | 'dismissed'>('dismissed')
  const [postAction, setPostAction] = useState('none')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    setBusy(true); setError('')
    try {
      await edResolve(report.id, { verdict, post_action: postAction, note })
      onDone()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open title={`办理举报 #${report.id}（${report.category_label}）`} onClose={onClose} wide>
      {error && <Banner kind="error">{error}</Banner>}
      <Field label="判断结论">
        <select value={verdict} onChange={(e) => {
          const v = e.target.value as 'upheld' | 'dismissed'
          setVerdict(v)
          if (v === 'upheld' && postAction === 'none') setPostAction('remove')
          if (v === 'dismissed' && postAction === 'none') setPostAction(report.post_status === 'hidden' ? 'restore' : 'none')
        }}>
          <option value="dismissed">举报不成立（维持/恢复讨论）</option>
          <option value="upheld">举报成立（按违规处置）</option>
        </select>
      </Field>
      <Field label={`对被举报帖子 #${report.post_id} 的动作`}>
        <select value={postAction} onChange={(e) => setPostAction(e.target.value)}>
          <option value="none">不改变帖子状态</option>
          <option value="restore">恢复原帖（暂隐→公开，原顺序不变）</option>
          <option value="hide">暂隐待进一步判断</option>
          <option value="remove">移除并保留原因占位（不级联删除合法回复）</option>
        </select>
      </Field>
      <Field label="处置说明（将通知举报人与发帖者，并写入审计台账）">
        <textarea rows={4} value={note} onChange={(e) => setNote(e.target.value)}
          placeholder="例如：人工复核确认含保密审稿片段，驳回/移除；或：申辩材料成立，内容针对公开段落，恢复原帖。" />
      </Field>
      <div className="modal-actions">
        <Button variant="ghost" onClick={onClose}>取消</Button>
        <Button variant={verdict === 'upheld' ? 'danger' : 'success'} disabled={busy} onClick={submit}>
          {busy ? '提交中…' : '确认处置并投递提醒'}
        </Button>
      </div>
    </Modal>
  )
}

// ============================================================ 更正办理

function CorrectionQueue({ onChanged }: { onChanged: () => void }) {
  const { data, loading, error, reload } = useAsync(() => edCorrections(), [])
  const [review, setReview] = useState<any | null>(null)
  return (
    <div>
      {error && <Banner kind="error">{error}</Banner>}
      {loading ? <Loading /> : !data?.corrections.length ? <Card><Empty text="没有段落更正申请。" /></Card> : (
        <div className="correction-queue">
          {data.corrections.map((c) => (
            <Card key={c.id} className="correction-card">
              <div className="ep-head">
                <div>
                  <b>更正申请 #{c.id} · 段落</b>
                  <span className="mono"> {c.paragraph_id}</span>
                  <Badge color={c.status === 'approved' ? 'green' : c.status === 'rejected' ? 'red' : 'orange'}>{c.status_label}</Badge>
                </div>
                <span className="small muted">申请人：{c.proposer_name} · {fmtTime(c.created_at)}</span>
              </div>
              <div className="corr-reason"><b>理由：</b>{c.reason}</div>
              <div className="corr-diff-block">
                <div className="diff-old"><b>申请时段落原文：</b>{c.old_text}</div>
                <div className="diff-new"><b>拟更正为：</b>{c.proposed_text}</div>
              </div>
              {c.review_note && <div className="ep-note"><b>办理意见：</b>{c.review_note}（{fmtTime(c.reviewed_at)}）</div>}
              {c.status === 'pending' && (
                <div className="ep-actions">
                  <Button size="sm" variant="success" onClick={() => setReview({ c, decision: 'approved' })}>核准并更新现文</Button>
                  <Button size="sm" variant="danger" onClick={() => setReview({ c, decision: 'rejected' })}>驳回</Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
      {review && (
        <CorrectionReviewModal
          c={review.c}
          decision={review.decision}
          onClose={() => setReview(null)}
          onDone={() => { setReview(null); reload(); onChanged() }}
        />
      )}
    </div>
  )
}

function CorrectionReviewModal({ c, decision, onClose, onDone }: { c: any; decision: 'approved' | 'rejected'; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async () => {
    setBusy(true); setError('')
    try {
      await edReviewCorrection(c.id, { decision, note })
      onDone()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal open title={`${decision === 'approved' ? '核准' : '驳回'}段落更正申请 #${c.id}`} onClose={onClose}>
      {error && <Banner kind="error">{error}</Banner>}
      <Field label="办理意见（可选）">
        <textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)}
          placeholder={decision === 'approved' ? '核准后段落现文更新；引用旧原文的讨论帖保留快照并提示变化。' : '驳回原因…'} />
      </Field>
      <div className="modal-actions">
        <Button variant="ghost" onClick={onClose}>取消</Button>
        <Button variant={decision === 'approved' ? 'success' : 'danger'} disabled={busy} onClick={submit}>{busy ? '处理中…' : '确认'}</Button>
      </div>
    </Modal>
  )
}

// ============================================================ 审计台账

function AuditLedger() {
  const { data, loading, error } = useAsync<AuditPayload>(() => edAudit(1), [])
  if (loading) return <Loading />
  if (error || !data) return <Banner kind="error">{error || '台账加载失败'}</Banner>

  return (
    <div className="audit-ledger">
      <Card title="可见起止台账（按帖子）">
        <div className="audit-posts">
          {data.posts.map((p) => (
            <div key={p.id} className="audit-post">
              <div className="audit-post-head">
                <span className="mono">#{p.id}</span>
                <b>{p.author_name_snapshot}</b>
                <Badge color={STATUS_COLOR[p.status] || 'gray'}>{p.status_label}</Badge>
                {p.demo_tag && <span className="small muted">{p.demo_tag}</span>}
              </div>
              <div className="audit-content small muted">{(p.content || '').slice(0, 90)}…</div>
              {p.intervals.length === 0
                ? <div className="interval-line"><Badge color="gray">无公开可见区间（从未公开）</Badge></div>
                : p.intervals.map((iv: any) => (
                  <div key={iv.id} className="interval-line">
                    <span className="interval-chip">
                      可见 {fmtTime(iv.visible_from)} → {iv.visible_to ? fmtTime(iv.visible_to) : '至今'}
                      {iv.open_reason ? `｜开启：${iv.open_reason}` : ''}
                      {iv.close_reason ? `｜闭合：${iv.close_reason}` : ''}
                    </span>
                  </div>
                ))}
            </div>
          ))}
        </div>
      </Card>

      <Card title="编辑内部处置流水（与公开讨论树分开）">
        <ul className="action-timeline">
          {data.actions.map((a) => (
            <li key={a.id}>
              <span className="action-time mono">{fmtTime(a.at)}</span>
              <Badge color="blue">{a.action}</Badge>
              <span className="action-actor">{a.actor_name}</span>
              <span className="action-reason">{a.reason}</span>
              {a.post_id && <span className="small muted">（帖 #{a.post_id}）</span>}
              {a.report_id && <span className="small muted">（举报 #{a.report_id}）</span>}
            </li>
          ))}
        </ul>
      </Card>

      <Card title={`站内提醒投递记录（${data.notices.length} 条，含收件人）`}>
        <div className="table-wrap">
          <table className="ledger-table">
            <thead><tr><th>时间</th><th>收件人</th><th>类型</th><th>标题</th><th>关联</th><th>已读</th></tr></thead>
            <tbody>
              {data.notices.map((n) => (
                <tr key={n.id}>
                  <td className="mono small">{fmtTime(n.created_at)}</td>
                  <td>{n.recipient_name || `用户#${n.user_id}`}</td>
                  <td><Badge color="gray">{n.kind_label}</Badge></td>
                  <td>{n.title}</td>
                  <td className="small muted">{n.ref_type}{n.ref_id ? ` #${n.ref_id}` : ''}</td>
                  <td>{n.read_at ? fmtTime(n.read_at) : <Badge color="red">未读</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}
