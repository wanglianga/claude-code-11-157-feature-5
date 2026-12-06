import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { unreadCount } from '../discussion'

/** 顶栏站内提醒铃铛：30 秒轮询未读数，点击进入收件箱。 */
export default function InboxBell() {
  const [unread, setUnread] = useState(0)
  const nav = useNavigate()

  useEffect(() => {
    let alive = true
    const load = () => {
      unreadCount().then((d) => { if (alive) setUnread(d.unread) }).catch(() => {})
    }
    load()
    const t = window.setInterval(load, 30000)
    const onFocus = () => load()
    window.addEventListener('focus', onFocus)
    return () => { alive = false; window.clearInterval(t); window.removeEventListener('focus', onFocus) }
  }, [])

  return (
    <button
      type="button"
      className="inbox-bell"
      title="站内收件箱"
      onClick={() => nav('/inbox')}
    >
      <span className="bell-icon">✉</span>
      <span className="bell-label">提醒</span>
      {unread > 0 && <span className="bell-count">{unread > 99 ? '99+' : unread}</span>}
    </button>
  )
}
