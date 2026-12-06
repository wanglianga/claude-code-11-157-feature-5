import { useNavigate } from 'react-router-dom'
import { get, MS_STATUS_COLOR } from '../api'
import { Banner, Empty, Loading, StatusPill, useAsync } from '../components/ui'
import { edOverview } from '../discussion'

function DiscDutyStrip() {
  const nav = useNavigate()
  const { data } = useAsync(() => edOverview(), [])
  return (
    <div className="disc-entry-strip disc-duty-strip" onClick={() => nav('/editor/discussion')}>
      <div>
        <b>文章讨论值班队列</b>
        <div className="small muted">
          先审后发：全部新帖与作者回复逐条人工处理；举报暂隐、补证申辩、段落更正与可见台账在此办理。
          {data && <> 当前待审 <b>{data.pending_posts}</b>（规则命中 {data.flagged_pending_posts}）· 未决举报 <b>{data.open_reports}</b> · 更正申请 <b>{data.pending_corrections}</b></>}
        </div>
      </div>
      <button className="btn btn-primary btn-sm" type="button" onClick={(e) => { e.stopPropagation(); nav('/editor/discussion') }}>进入值班队列 →</button>
    </div>
  )
}

export default function EditorDashboard() {
  const nav = useNavigate()
  const { data, loading, error } = useAsync<{ manuscripts: any[] }>(() => get('/editor/manuscripts'), [])
  return (
    <div>
      <div className="page-head">
        <h1>责任编辑工作台</h1>
        <p>仅显示当前分派给我的稿件；责任编辑变更后，原编辑的访问权限即时回收。</p>
      </div>
      <DiscDutyStrip />
      {error && <Banner kind="error">{error}</Banner>}
      {loading ? <Loading /> : !data?.manuscripts.length ? <Empty text="当前没有分派给我的稿件。" /> : (
        <div className="item-list">
          {data.manuscripts.map((m) => (
            <div key={m.id} className="item-card" onClick={() => nav(`/editor/manuscripts/${m.id}`)}>
              <div className="ic-top">
                <div>
                  <div className="small muted mono">{m.code} · {m.direction}</div>
                  <div className="ic-title">{m.title}</div>
                </div>
                <StatusPill label={m.status_label} color={MS_STATUS_COLOR[m.status]} />
              </div>
              <div className="ic-meta">
                <span>作者：{m.author_real_name}（{m.author_institution}）</span>
                <span>轮次状态：{m.latest_round_label || '尚未开轮'}</span>
                <span>有效报告：{m.formal_report_count}</span>
              </div>
              <div className="ic-tags">
                <StatusPill label={m.anonymity_findings?.length ? '有匿名发现' : '匿名材料待检/已过'} color={m.anonymity_findings?.length ? 'orange' : 'blue'} />
                <span className="btn btn-secondary btn-sm">进入编务处理 →</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
