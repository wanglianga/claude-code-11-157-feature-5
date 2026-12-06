import { useState } from 'react'
import { Button, Badge, Card, Banner, Loading, Empty, useAsync } from '../components/ui'
import { inbox, markRead, markAllRead, fmtTime, type Notice } from '../discussion'

export default function InboxPage() {
  const [tick, setTick] = useState(0)
  const { data, loading, error, reload } = useAsync<{ notices: Notice[]; unread: number }>(() => inbox(), [tick])

  const readOne = async (n: Notice) => {
    if (!n.is_read) {
      try { await markRead(n.id) } catch { /* ignore */ }
      reload()
    }
  }
  const readAll = async () => {
    await markAllRead()
    reload()
  }

  return (
    <div>
      <div className="page-head disc-page-head">
        <div>
          <h1>站内收件箱提醒</h1>
          <p>讨论排队、审看结果、举报处置、申辩与更正办理的提醒均投递到对应账号的站内收件箱；每条记录投递时间与已读状态。</p>
        </div>
        <div className="page-head-actions">
          <Badge color={data && data.unread > 0 ? 'red' : 'gray'}>{data?.unread ?? 0} 条未读</Badge>
          <Button size="sm" variant="secondary" onClick={readAll}>全部标为已读</Button>
          <Button size="sm" variant="ghost" onClick={() => { setTick((x) => x + 1); reload() }}>刷新</Button>
        </div>
      </div>
      {error && <Banner kind="error">{error}</Banner>}
      {loading ? <Loading /> : !data?.notices.length ? <Card><Empty text="暂无提醒。" /></Card> : (
        <Card className="inbox-card">
          <ul className="inbox-list">
            {data.notices.map((n) => (
              <li key={n.id} className={`inbox-item ${n.is_read ? '' : 'unread'}`} onClick={() => readOne(n)}>
                <div className="inbox-dot" />
                <div className="inbox-body">
                  <div className="inbox-title">
                    {!n.is_read && <Badge color="red">未读</Badge>}
                    <span>{n.title}</span>
                    <Badge color="blue">{n.kind_label}</Badge>
                  </div>
                  {n.body && <div className="inbox-text">{n.body}</div>}
                  <div className="inbox-time small muted">{fmtTime(n.created_at)}{n.read_at ? ` · 已于 ${fmtTime(n.read_at)} 已读` : ''}</div>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  )
}
