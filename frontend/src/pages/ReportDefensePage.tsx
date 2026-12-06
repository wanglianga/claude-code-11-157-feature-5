import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { errText } from '../api'
import { Button, Badge, Card, Field, Banner, Loading, Empty, Tabs, useAsync } from '../components/ui'
import {
  myReports, myPosts, addDefense, fmtTime, STATUS_COLOR, type ReportItem, type MyPost,
} from '../discussion'

export default function ReportDefensePage() {
  const nav = useNavigate()
  const [tab, setTab] = useState('filed')
  const { data, loading, error, reload } = useAsync<{ reports: ReportItem[]; posts: MyPost[] }>(async () => {
    const [r, p] = await Promise.all([myReports(), myPosts()])
    return { reports: r.reports, posts: p.posts }
  }, [])

  if (loading) return <Loading text="正在加载举报与申辩…" />
  if (error || !data) return <Banner kind="error">{error || '加载失败'}</Banner>

  const defendedPosts = data.posts.filter((p) => ['hidden', 'rejected', 'removed'].includes(p.status) || p.can_defend)

  return (
    <div>
      <div className="page-head disc-page-head">
        <div>
          <h1>举报与补证申辩</h1>
          <p>举报材料与举报人私密证明仅授权值班编辑可见；你只能看到自己提交的举报、以及针对你本人帖子的处置与申辩通道。</p>
        </div>
        <div className="page-head-actions">
          <Button size="sm" variant="secondary" onClick={() => nav('/discussion')}>返回讨论页</Button>
          <Button size="sm" variant="secondary" onClick={() => nav('/inbox')}>站内提醒</Button>
        </div>
      </div>

      <Banner kind="info">
        暂隐与确认违规分开：举报申请暂停后，争议帖先<b>暂隐待判</b>（不等于违规）；发帖者可在此补证申辩，
        编辑恢复时仍是原帖且保留原顺序。公开过的帖子若后被移除，引用它的合法回复不级联删除，讨论树保留带原因占位。
      </Banner>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { key: 'filed', label: `我的举报（${data.reports.length}）` },
          { key: 'mine', label: `我的帖子被处置 / 申辩（${defendedPosts.length}）` },
        ]}
      />

      {tab === 'filed' && (
        <div className="report-list">
          {data.reports.length === 0 && <Empty text="你还没有提交过举报。在讨论楼层点“举报”即可提交。" />}
          {data.reports.map((r) => (
            <Card key={r.id} className="report-card">
              <div className="report-card-head">
                <span className="mono small">举报单 #{r.id} · 帖子 #{r.post_id}</span>
                <Badge color={STATUS_COLOR[r.status] || 'gray'}>{r.status_label}</Badge>
                {r.self_reported && <Badge color="blue">自我举报</Badge>}
                {r.pause_requested && <Badge color="orange">申请暂停</Badge>}
                <span className="small muted">{fmtTime(r.created_at)}</span>
              </div>
              <div className="report-category"><b>类别：</b>{r.category_label}</div>
              <div className="report-detail">{r.reason_detail}</div>
              {r.evidence_text && (
                <div className="report-evidence-mine">
                  <div className="small muted">我提交的私密证明（仅授权编辑可见）：</div>
                  <div>{r.evidence_text}</div>
                </div>
              )}
              {r.defenses.length > 0 && (
                <div className="report-defenses">
                  {r.defenses.map((d) => (
                    <div key={d.id} className="defense-item">
                      <div className="small muted">申辩（{d.author_name} · {fmtTime(d.created_at)}）</div>
                      <div>{d.content}</div>
                      {d.evidence_text && <div className="small muted">证据说明：{d.evidence_text}</div>}
                    </div>
                  ))}
                </div>
              )}
              {r.handled_at ? (
                <div className={`report-verdict ${r.verdict === 'upheld' ? 'verdict-upheld' : 'verdict-dismissed'}`}>
                  <b>处置结论：{r.verdict === 'upheld' ? '举报成立' : '举报不成立'}（{fmtTime(r.handled_at)}）</b>
                  <div>{r.resolution_note}</div>
                  <div className="small muted">被举报帖子当前状态：{r.post_status_label}</div>
                </div>
              ) : (
                <div className="report-pending small muted">值班编辑尚未处理；处置结果会投递到你的站内收件箱。</div>
              )}
              <div className="action-bar">
                <Button size="sm" variant="ghost" onClick={() => nav('/discussion')}>去讨论页查看</Button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {tab === 'mine' && (
        <div className="report-list">
          {defendedPosts.length === 0 && <Empty text="你的帖子目前没有被举报、暂隐或移除。" />}
          {defendedPosts.map((p) => (
            <MyPostDefense key={p.id} post={p} onDone={reload} />
          ))}
        </div>
      )}
    </div>
  )
}

function MyPostDefense({ post, onDone }: { post: MyPost; onDone: () => void }) {
  const [content, setContent] = useState('')
  const [evidence, setEvidence] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')

  const submit = async () => {
    if (!post.open_report_id) { setError('该帖子没有待处理的举报单，无法提交申辩'); return }
    if (content.trim().length < 2) { setError('申辩内容至少 2 个字'); return }
    setBusy(true); setError(''); setOk('')
    try {
      await addDefense(post.open_report_id, { content: content.trim(), evidence_text: evidence.trim() })
      setOk('补证申辩已提交值班编辑，复核结果将投递到站内收件箱。')
      setContent(''); setEvidence('')
      onDone()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="report-card">
      <div className="report-card-head">
        <span className="mono small">我的帖子 #{post.id}</span>
        <Badge color={STATUS_COLOR[post.status] || 'gray'}>{post.status_label}</Badge>
        <span className="small muted">提交于 {fmtTime(post.created_at)}</span>
      </div>
      <div className="my-post-content">{post.content}</div>
      {(post.hidden_reason || post.removed_reason || post.moderation_note) && (
        <div className="report-verdict verdict-upheld">
          <b>值班处置说明：</b>{post.hidden_reason || post.removed_reason || post.moderation_note}
        </div>
      )}
      {post.intervals.length > 0 && (
        <div className="interval-line small muted">
          可见起止台账：
          {post.intervals.map((iv, i) => (
            <span key={iv.id} className="interval-chip">
              第{i + 1}段 {fmtTime(iv.visible_from)} → {iv.visible_to ? fmtTime(iv.visible_to) : '至今'}
            </span>
          ))}
        </div>
      )}
      {post.can_defend && post.open_report_id ? (
        <div className="defense-form">
          <Field label={`补证申辩（对应举报单 #${post.open_report_id}）`} hint="说明内容合法、来源真实；可附证据线索。申辩材料仅值班编辑可见。">
            <textarea rows={4} value={content} onChange={(e) => setContent(e.target.value)}
              placeholder="例如：该内容引用的是论文已公开段落/我自己的复现笔记，不包含保密审稿意见或他人隐私……" />
          </Field>
          <Field label="证据材料（可选，仅授权编辑可见）">
            <textarea rows={2} value={evidence} onChange={(e) => setEvidence(e.target.value)} placeholder="如公开来源链接描述、笔记条目、时间线等（本地虚构演示，无需真实材料）。" />
          </Field>
          {error && <Banner kind="error">{error}</Banner>}
          {ok && <Banner kind="success">{ok}</Banner>}
          <div className="action-bar" style={{ justifyContent: 'flex-end' }}>
            <Button variant="success" disabled={busy} onClick={submit}>{busy ? '提交中…' : '提交补证申辩'}</Button>
          </div>
        </div>
      ) : (
        <div className="small muted" style={{ marginTop: 8 }}>
          {post.status === 'hidden'
            ? '暂隐处置关联的举报单已办结；如对结论有疑问可通过站内提醒联系值班编辑。'
            : '该帖子已终态处置（驳回/移除）。被移除帖在公开讨论树中以带原因占位保留，引用它的合法回复不受影响。'}
        </div>
      )}
    </Card>
  )
}
