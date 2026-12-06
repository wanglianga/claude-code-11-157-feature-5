import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { errText } from '../api'
import { Button, Badge, Card, Field, Banner, Loading, Empty, useAsync } from '../components/ui'
import { ParagraphCite } from '../components/discussion'
import {
  getArticle, getTree, listArticles, createPost, createCorrection, myCorrections, fmtTime,
  type ArticleDetail, type DNode,
} from '../discussion'

interface AuthorData {
  article: ArticleDetail
  roots: DNode[]
  corrections: any[]
}

export default function AuthorReplyPage() {
  const { user } = useAuth()
  const nav = useNavigate()
  const { data, loading, error, reload } = useAsync<AuthorData>(async () => {
    const arts = await listArticles()
    const article = await getArticle(arts.articles[0].id)
    const tree = await getTree(article.id)
    const corr = await myCorrections()
    return { article, roots: tree.roots, corrections: corr.corrections }
  }, [])

  if (loading) return <Loading text="正在加载作者答复工作台…" />
  if (error || !data) return <Banner kind="error">{error || '加载失败'}</Banner>

  if (!data.article.my_is_article_author) {
    return (
      <div>
        <div className="page-head"><h1>作者逐项答复</h1></div>
        <Banner kind="warn">
          当前账号 <b>{user?.display_name}（{user?.username}）</b> 不在该文作者表中
          （ART-J2026-001 作者：{data.article.authors.map((a) => a.name).join('、')}）。
          作者答复标记严格以作者表为准，任何账号在正文自称作者都不会获得标记。
          <div style={{ marginTop: 10 }}>
            <Button size="sm" variant="secondary" onClick={() => nav('/discussion')}>返回讨论页</Button>
          </div>
        </Banner>
        <QuestionBoard article={data.article} roots={data.roots} reload={reload} readonly />
      </div>
    )
  }

  return (
    <div>
      <div className="page-head disc-page-head">
        <div>
          <h1>作者逐项答复与更正文段</h1>
          <p>你是 {data.article.code} 作者表中的 {data.article.authors.find((a) => a.user_id === user?.id)?.name || data.article.title}。
            对读者的方法问题可按条目逐项答复；作者回复与读者投稿受同一先审后发约束，值班审看通过后才显示“作者答复”标记。</p>
        </div>
        <div className="page-head-actions">
          <Button size="sm" variant="secondary" onClick={() => nav('/discussion')}>查看公开讨论页</Button>
          <Button size="sm" variant="secondary" onClick={() => nav('/discussion/reports')}>举报与申辩</Button>
        </div>
      </div>

      <QuestionBoard article={data.article} roots={data.roots} reload={reload} />

      <CorrectionBoard article={data.article} corrections={data.corrections} reload={reload} />
    </div>
  )
}

// ---------------------------------------------------------------- 问题逐项答复

function flatten(nodes: DNode[]): DNode[] {
  const out: DNode[] = []
  const walk = (ns: DNode[]) => {
    for (const n of ns) { out.push(n); walk(n.children) }
  }
  walk(nodes)
  return out
}

function QuestionBoard({ article, roots, reload, readonly = false }: {
  article: ArticleDetail
  roots: DNode[]
  reload: () => void
  readonly?: boolean
}) {
  const all = useMemo(() => flatten(roots), [roots])
  // 带问题条目的顶层主帖
  const questions = roots.filter((r) => r.kind === 'post' && r.question_items.length > 0)
  // 没有结构化条目、但仍可由作者回复的顶层提问
  const plainRoots = roots.filter((r) => r.kind === 'post' && r.question_items.length === 0)

  return (
    <>
      <Card title={`待逐项答复的问题（${questions.length} 个结构化问题）`}>
        {questions.length === 0 && <Empty text="当前公开树中没有带问题条目的主帖。读者在投稿时可添加问题条目。" />}
        {questions.map((q) => (
          <QuestionCard key={q.id} article={article} q={q} all={all} reload={reload} readonly={readonly} />
        ))}
      </Card>
      <Card title="其他顶层提问（可自由答复）">
        {plainRoots.length === 0 && <Empty text="没有其他顶层提问。" />}
        {plainRoots.map((q) => (
          <QuestionCard key={q.id} article={article} q={q} all={all} reload={reload} readonly={readonly} plain />
        ))}
      </Card>
    </>
  )
}

function QuestionCard({ article, q, all, reload, readonly, plain = false }: {
  article: ArticleDetail
  q: DNode
  all: DNode[]
  reload: () => void
  readonly?: boolean
  plain?: boolean
}) {
  const answers = all.filter((n) => n.parent_id === q.id || (n.answer_item_no !== null && n.root_id === q.id))
  const itemAnswers = (i: number) => all.filter((n) => n.answer_item_no === i && n.root_id === q.id)

  return (
    <div className="author-q-card">
      <div className="aq-head">
        <span className="node-name">{q.author_name}</span>
        <span className="small muted">#{q.id} · {fmtTime(q.created_at)}</span>
        {q.cite_paragraph && <Badge color="blue">引用 {q.cite_paragraph.para_no}</Badge>}
      </div>
      <div className="node-content">{q.content}</div>
      {q.cite_paragraph && <ParagraphCite cite={q.cite_paragraph} />}
      {!plain && (
        <ol className="question-items">
          {q.question_items.map((it, i) => <li key={i}><span className="q-no">问{i + 1}</span>{it}</li>)}
        </ol>
      )}

      <div className="aq-answers">
        {!plain && q.question_items.map((it, i) => {
          const existing = itemAnswers(i)
          return (
            <div key={i} className="aq-item">
              <div className="aq-item-q"><Badge color="blue">条目 {i + 1}</Badge><span>{it}</span></div>
              {existing.map((a) => (
                <div key={a.id} className={`aq-answer ${a.author_verified ? 'aq-answer-author' : ''}`}>
                  <div className="aq-answer-head">
                    <b>{a.author_name}</b>
                    {a.author_verified && <Badge color="green">✓ 作者答复</Badge>}
                    <span className="small muted">{fmtTime(a.created_at)} · {a.status_label}</span>
                  </div>
                  <div className="node-content">{a.content}</div>
                </div>
              ))}
              {!readonly && <ItemAnswerForm articleId={article.id} rootId={q.id} itemNo={i} itemLabel={it} onDone={reload} />}
            </div>
          )
        })}
        {plain && answers.filter((a) => a.answer_item_no === null).map((a) => (
          <div key={a.id} className={`aq-answer ${a.author_verified ? 'aq-answer-author' : ''}`}>
            <div className="aq-answer-head">
              <b>{a.author_name}</b>
              {a.author_verified && <Badge color="green">✓ 作者答复</Badge>}
              <span className="small muted">{fmtTime(a.created_at)} · {a.status_label}</span>
            </div>
            <div className="node-content">{a.content}</div>
          </div>
        ))}
        {!readonly && plain && <ItemAnswerForm articleId={article.id} rootId={q.id} itemNo={null} onDone={reload} />}
        {!readonly && !plain && (
          <details className="aq-free">
            <summary>补充一段不对应具体条目的作者说明</summary>
            <ItemAnswerForm articleId={article.id} rootId={q.id} itemNo={null} onDone={reload} />
          </details>
        )}
      </div>
    </div>
  )
}

function ItemAnswerForm({ articleId, rootId, itemNo, itemLabel, onDone }: {
  articleId: number
  rootId: number
  itemNo: number | null
  itemLabel?: string
  onDone: () => void
}) {
  const [content, setContent] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [ok, setOk] = useState(false)
  const submit = async () => {
    if (content.trim().length < 2) { setError('答复内容至少 2 个字'); return }
    setBusy(true); setError('')
    try {
      await createPost(articleId, {
        content: content.trim(),
        parent_id: rootId,
        ...(itemNo !== null ? { answer_item_no: itemNo } : {}),
      })
      setContent(''); setOk(true); onDone()
      setTimeout(() => setOk(false), 4000)
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="item-answer-form">
      {itemLabel && <div className="small muted">答复：{itemLabel}</div>}
      {error && <Banner kind="error">{error}</Banner>}
      {ok && <Banner kind="success">已提交，等待值班编辑审看；通过后显示作者答复标记。</Banner>}
      <textarea rows={3} value={content} onChange={(e) => setContent(e.target.value)}
        placeholder="逐项说明方法口径、数据位置或更正安排…（作者回复同样先审后发）" />
      <div className="action-bar" style={{ justifyContent: 'flex-end' }}>
        <Button size="sm" disabled={busy} onClick={submit}>{busy ? '提交中…' : '提交作者答复'}</Button>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- 段落更正办理

function CorrectionBoard({ article, corrections, reload }: {
  article: ArticleDetail
  corrections: any[]
  reload: () => void
}) {
  const [paraId, setParaId] = useState(String(article.paragraphs[0]?.id ?? ''))
  const para = article.paragraphs.find((p) => String(p.id) === paraId)
  const [text, setText] = useState(para?.content || '')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')

  const pick = (id: string) => {
    setParaId(id)
    const p = article.paragraphs.find((x) => String(x.id) === id)
    setText(p?.content || '')
  }
  const submit = async () => {
    setBusy(true); setError(''); setOk('')
    try {
      await createCorrection(article.id, { paragraph_id: Number(paraId), proposed_text: text, reason })
      setOk('更正文段申请已提交值班编辑核准；核准后现文更新，旧帖引用原文保留并提示变化。')
      setReason('')
      reload()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="文章段落更正文段办理（简单更正，不做排版或整期发布）">
      {error && <Banner kind="error">{error}</Banner>}
      {ok && <Banner kind="success">{ok}</Banner>}
      <div className="correction-layout">
        <div>
          <Field label="选择要更正的段落（带段落号）">
            <select value={paraId} onChange={(e) => pick(e.target.value)}>
              {article.paragraphs.map((p) => <option key={p.id} value={p.id}>{p.para_no} · {p.label}</option>)}
            </select>
          </Field>
          <Field label="更正后的段落全文">
            <textarea rows={7} value={text} onChange={(e) => setText(e.target.value)} />
          </Field>
          <Field label="更正理由 / 依据">
            <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="如：复核原始数据后修正相关系数口径…" />
          </Field>
          <div className="action-bar" style={{ justifyContent: 'flex-end' }}>
            <Button disabled={busy || text.trim().length < 10} onClick={submit}>{busy ? '提交中…' : '提交更正申请（值班核准）'}</Button>
          </div>
        </div>
        <div>
          <div className="small muted" style={{ marginBottom: 6 }}>我的更正申请记录：</div>
          {corrections.length === 0 && <Empty text="暂无更正申请。" />}
          {corrections.map((c) => (
            <div key={c.id} className="corr-record">
              <div className="corr-record-head">
                <span className="mono small">#{c.id}</span>
                <Badge color={c.status === 'approved' ? 'green' : c.status === 'rejected' ? 'red' : 'orange'}>{c.status_label}</Badge>
                <span className="small muted">{fmtTime(c.created_at)}</span>
              </div>
              <div className="small">理由：{c.reason || '—'}</div>
              {c.review_note && <div className="small">编辑意见：{c.review_note}</div>}
              {c.status === 'approved' && <div className="small green-text">现文已更新；引用旧原文的讨论帖保留发言当时文字并显示变化提示。</div>}
            </div>
          ))}
        </div>
      </div>
    </Card>
  )
}
