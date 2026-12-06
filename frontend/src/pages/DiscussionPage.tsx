import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { errText } from '../api'
import { Button, Badge, Card, Field, Banner, Loading, Empty, useAsync } from '../components/ui'
import { NodeView, AdmissionBanner } from '../components/discussion'
import {
  meta as fetchMeta,
  listArticles,
  getArticle,
  getTree,
  myPosts,
  createPost,
  bootstrapDemo,
  fmtTime,
  STATUS_COLOR,
  type ArticleDetail,
  type DNode,
  type MyPost,
} from '../discussion'

interface PageData {
  meta: any
  article: ArticleDetail
  tree: { roots: DNode[]; total_public_nodes: number }
  mine: { posts: MyPost[] }
}

export default function DiscussionPage() {
  const { user } = useAuth()
  const nav = useNavigate()
  const [booting, setBooting] = useState(false)

  const { data, loading, error, reload } = useAsync<PageData>(async () => {
    const m = await fetchMeta()
    const arts = await listArticles()
    const article = arts.articles[0]
    if (!article) throw new Error('公开文章样本尚未初始化')
    const [detail, tree, mine] = await Promise.all([
      getArticle(article.id),
      getTree(article.id),
      myPosts(article.id),
    ])
    return { meta: m, article: detail, tree, mine }
  }, [])

  const doBootstrap = async () => {
    setBooting(true)
    try {
      await bootstrapDemo()
      reload()
    } catch (e) {
      alert(errText(e))
    } finally {
      setBooting(false)
    }
  }

  return (
    <div>
      <div className="page-head disc-page-head">
        <div>
          <h1>公开文章讨论</h1>
          <p>读者以本地实名绑定账号公开署名；可质疑结论、要求补充方法。所有投稿与作者回复均先经值班编辑审看。</p>
        </div>
        <div className="page-head-actions">
          <Button size="sm" variant="secondary" onClick={() => nav('/discussion/reports')}>举报与申辩</Button>
          <Button size="sm" variant="secondary" onClick={() => nav('/inbox')}>站内提醒</Button>
          {user?.role === 'author' && <Button size="sm" onClick={() => nav('/author/discussion')}>作者逐项答复 →</Button>}
          {user?.role === 'editor' && <Button size="sm" onClick={() => nav('/editor/discussion')}>编辑值班队列 →</Button>}
        </div>
      </div>

      {error && (
        <Banner kind="warn">
          讨论数据未就绪：{error}
          <Button size="sm" style={{ marginLeft: 12 }} disabled={booting} onClick={doBootstrap}>
            {booting ? '载入中…' : '一键载入讨论演示数据'}
          </Button>
        </Banner>
      )}
      {loading ? <Loading text="正在加载讨论区…" /> : data && (
        <>
          <AdmissionBanner meta={data.meta} />

          <div className="grid-main-side disc-grid">
            <div>
              <Card
                title={data.article.title}
                extra={<Badge color="blue">{data.article.code}</Badge>}
              >
                <div className="small muted">{data.article.direction} · 公开样本发布于 {fmtTime(data.article.published_at)}</div>
                <p className="article-summary">{data.article.summary}</p>
                <div className="article-authors">
                  作者表：
                  {data.article.authors.map((a) => (
                    <Badge key={a.user_id} color="green">{a.name}（{a.role_label}）</Badge>
                  ))}
                  {data.article.my_is_article_author && <Badge color="green">当前账号已核验为本文作者</Badge>}
                </div>
              </Card>

              <Composer article={data.article} onDone={reload} />

              <Card title={`讨论树 · ${data.tree.total_public_nodes} 个公开楼层`}
                extra={<span className="small muted">按提交顺序排列 · 嵌套回复</span>}>
                {data.tree.roots.length === 0
                  ? <Empty text="还没有公开讨论。第一个合法问题提交并经值班审看后会出现在这里。" />
                  : (
                    <div className="tree-root-list">
                      {data.tree.roots.map((n) => (
                        <NodeView key={n.id} node={n} articleId={data.article.id} onChanged={reload} />
                      ))}
                    </div>
                  )}
              </Card>

              <Card title="我的投稿与处置状态" extra={<Button size="sm" variant="ghost" onClick={reload}>刷新</Button>}>
                {data.mine.posts.length === 0
                  ? <Empty text="你还没有提交过讨论。" />
                  : (
                    <div className="my-post-list">
                      {data.mine.posts.map((p) => (
                        <div key={p.id} className={`my-post my-post-${p.status}`}>
                          <div className="my-post-head">
                            <span className="mono small">#{p.id}</span>
                            <Badge color={STATUS_COLOR[p.status] || 'gray'}>{p.status_label}</Badge>
                            <span className="small muted">{fmtTime(p.created_at)}</span>
                            {p.can_defend && <Button size="sm" variant="secondary" onClick={() => nav('/discussion/reports')}>补证申辩 →</Button>}
                          </div>
                          <div className="my-post-content">{p.content}</div>
                          {p.rule_flags.length > 0 && (
                            <div className="flag-row">
                              {p.rule_flags.map((f, i) => <Badge key={i} color="orange">规则命中：{f.label}</Badge>)}
                            </div>
                          )}
                          {(p.moderation_note || p.hidden_reason || p.removed_reason) && (
                            <div className="my-post-note">
                              <b>处置说明：</b>{p.moderation_note || p.hidden_reason || p.removed_reason}
                            </div>
                          )}
                          {p.intervals.length > 0 && (
                            <div className="interval-line small muted">
                              可见区间：
                              {p.intervals.map((iv, i) => (
                                <span key={iv.id} className="interval-chip">
                                  第{i + 1}段 {fmtTime(iv.visible_from)} → {iv.visible_to ? fmtTime(iv.visible_to) : '至今'}
                                  {iv.close_reason ? `（闭合：${iv.close_reason}）` : ''}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
              </Card>
            </div>

            <aside className="disc-side">
              <Card title="正文段落号（点击引用）">
                <ParagraphPicker article={data.article} />
              </Card>
              <Card title="值班时序样例">
                <div className="timing-story">
                  <p><b>19:00</b> 读者提交合法方法问题 → 进入队列；</p>
                  <p><b>19:10</b> 另一人跟帖透露需人工辨认的保密审稿意见（无禁发标记）；</p>
                  <p><b>次日 09:00</b> 值班员处理：合法问题审看通过并公开（等待 <b>14 小时</b>）；保密跟帖被人工驳回，<b>从未公开</b>。</p>
                  <p className="small muted">完整可见起止与收件箱投递记录见「编辑值班队列 → 审计台账」。</p>
                </div>
              </Card>
              <Card title="边界与提醒">
                <ul className="side-links">
                  <li><a href="#/discussion/reports">举报 / 补证申辩</a></li>
                  <li><a href="#/inbox">站内收件箱提醒</a></li>
                  {user?.role === 'editor' && <li><a href="#/editor/discussion">编辑值班队列</a></li>}
                  {user?.role === 'author' && <li><a href="#/author/discussion">作者逐项答复与更正</a></li>}
                  <li><a href="#/calendar">模拟日历 / 时间线</a></li>
                </ul>
              </Card>
            </aside>
          </div>
        </>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- 根帖投稿框

function Composer({ article, onDone }: { article: ArticleDetail; onDone: () => void }) {
  const [content, setContent] = useState('')
  const [paraId, setParaId] = useState('')
  const [quote, setQuote] = useState('')
  const [items, setItems] = useState<string[]>([''])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')

  const pickPara = (id: string) => {
    setParaId(id)
    const p = article.paragraphs.find((x) => String(x.id) === id)
    setQuote(p ? p.content : '')
  }

  const submit = async () => {
    setBusy(true); setError(''); setOk('')
    try {
      const r = await createPost(article.id, {
        content: content.trim(),
        ...(paraId ? { cite_paragraph_id: Number(paraId) } : {}),
        ...(quote.trim() ? { cite_quote: quote.trim() } : {}),
        question_items: items.map((s) => s.trim()).filter(Boolean),
      })
      setOk(r.message || '已提交，等待值班编辑审看')
      setContent(''); setParaId(''); setQuote(''); setItems([''])
      onDone()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="发起讨论（顶层主帖）" extra={<Badge color="orange">提交后待审</Badge>}>
      {error && <Banner kind="error">{error}</Banner>}
      {ok && <Banner kind="success">{ok}</Banner>}
      <Field label="讨论内容" hint="允许质疑结论、要求补充方法；禁止公开电话住址、攻击性辱骂、未经同意的保密审稿片段。">
        <textarea rows={4} value={content} onChange={(e) => setContent(e.target.value)}
          placeholder="例如：第 8 段 r=0.62 的分析单位是图表还是被试？请作者补充口径。" />
      </Field>
      <Field label="引用文章段落（可选）">
        <select value={paraId} onChange={(e) => pickPara(e.target.value)}>
          <option value="">不引用段落</option>
          {article.paragraphs.map((p) => (
            <option key={p.id} value={p.id}>{p.para_no} · {p.label}：{p.content.slice(0, 28)}…</option>
          ))}
        </select>
      </Field>
      {paraId && (
        <Field label="引用原文（发言当时快照，可裁剪）">
          <textarea rows={2} value={quote} onChange={(e) => setQuote(e.target.value)} />
        </Field>
      )}
      <Field label="问题条目（可选；填写后作者可逐项答复）">
        <div className="item-input-list">
          {items.map((it, i) => (
            <div key={i} className="item-input-row">
              <span className="q-no">问{i + 1}</span>
              <input value={it} onChange={(e) => setItems(items.map((x, j) => (j === i ? e.target.value : x)))}
                placeholder={`问题条目 ${i + 1}，例如：r 值的分析单位是什么？`} />
              <Button size="sm" variant="ghost" onClick={() => setItems(items.filter((_, j) => j !== i))}>删</Button>
            </div>
          ))}
          <Button size="sm" variant="secondary" onClick={() => setItems([...items, ''])}>+ 添加条目</Button>
        </div>
      </Field>
      <div className="action-bar" style={{ justifyContent: 'flex-end' }}>
        <Button disabled={busy || content.trim().length < 2} onClick={submit}>{busy ? '提交中…' : '提交讨论（进入值班审看）'}</Button>
      </div>
    </Card>
  )
}

// ---------------------------------------------------------------- 段落选择侧栏

function ParagraphPicker({ article }: { article: ArticleDetail }) {
  const [open, setOpen] = useState<number | null>(null)
  return (
    <div className="para-list">
      {article.paragraphs.map((p) => (
        <div key={p.id} className={`para-item ${p.correction ? 'para-corrected' : ''}`}>
          <button className="para-head" onClick={() => setOpen(open === p.id ? null : p.id)}>
            <span className="para-no">{p.para_no}</span>
            <span className="para-label">{p.label}</span>
            {p.correction && <Badge color="orange">已更正</Badge>}
            <span className="para-toggle">{open === p.id ? '收起' : '展开'}</span>
          </button>
          {open === p.id && (
            <div className="para-body">
              <p>{p.content}</p>
              {p.correction && (
                <div className="para-corr-note">
                  <Badge color="orange">更正于 {fmtTime(p.correction.reviewed_at)}</Badge>
                  <div>现文已更新；讨论中引用该段的旧帖保留发言当时原文并提示变化。</div>
                </div>
              )}
              <div className="small muted">在左侧投稿框选择该段即可引用。</div>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
