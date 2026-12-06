import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { errText } from '../api'
import { Button, Field, Banner } from '../components/ui'

const DEMO_ACCOUNTS = [
  { username: 'reader_su', role: '实名读者（19:00 提问）', name: '苏晚晴' },
  { username: 'reader_lu', role: '实名读者（19:10 跟帖）', name: '陆知行' },
  { username: 'reader_jiang', role: '实名读者（申辩恢复）', name: '江离' },
  { username: 'reader_meng', role: '实名读者（标记样本）', name: '孟青' },
  { username: 'linzy', role: '通讯作者（逐项答复/更正）', name: '林知远' },
  { username: 'editor_chen', role: '值班责任编辑', name: '陈砚秋' },
  { username: 'editor_gu', role: '责任编辑（共享值班收件箱）', name: '顾怀瑾' },
  { username: 'chief_zhou', role: '主编', name: '周明衡' },
  { username: 'rev_wang', role: '审稿人A（冒认作者演练）', name: '王佩珊' },
  { username: 'rev_li', role: '审稿人B', name: '李敬之' },
  { username: 'rev_zhao', role: '审稿人（拒绝补人）', name: '赵启铭' },
  { username: 'rev_sun', role: '审稿人（回避表）', name: '孙岚' },
  { username: 'rev_he', role: '审稿人（回避表）', name: '何静姝' },
]
const PASSWORD = 'Demo@2026'
const HOME: Record<string, string> = {
  author: '/author', editor: '/editor', reviewer: '/reviewer', chief: '/chief', reader: '/discussion',
}

export default function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [username, setUsername] = useState('reader_su')
  const [password, setPassword] = useState(PASSWORD)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e?: React.FormEvent) => {
    e?.preventDefault()
    setBusy(true); setError('')
    try {
      const u = await login(username.trim(), password)
      nav(HOME[u.role] || '/')
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const quickFill = (u: string) => {
    setUsername(u); setPassword(PASSWORD); setError('')
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="login-hero">
          <span className="seal-big">刊</span>
          <h1>学术期刊投稿与<br />编务协同平台</h1>
          <p>供通讯作者、责任编辑、审稿人与主编在同一套不可变稿件与逐轮记录上协作。</p>
          <ul>
            <li>实名作者信息与匿名正文分离，保密意见与可发意见分栏</li>
            <li>每轮绑定一份不可变匿名稿与两名不同审稿人</li>
            <li>逐份开放评审意见 · 可推进模拟日历复现样例时序</li>
            <li>文章公开讨论：读者实名提问、作者逐项答复、编辑值班先审后发与举报申辩</li>
            <li>全部数据本地虚构，不连接邮箱 / 论文数据库，不做自动评价</li>
          </ul>
        </div>
        <div className="login-form">
          <h2>登录工作台</h2>
          <p className="sub">本地虚构账号，统一口令见下方账号按钮或 README</p>
          {error && <Banner kind="error">{error}</Banner>}
          <form onSubmit={submit}>
            <Field label="账号用户名">
              <input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="如 linzy" autoComplete="username" />
            </Field>
            <Field label="口令">
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
            </Field>
            <Button type="submit" disabled={busy} style={{ width: '100%', marginTop: 4 }}>
              {busy ? '登录中…' : '登 录'}
            </Button>
          </form>
          <div className="demo-accounts">
            <div className="da-title">点击账号可一键填充（口令均为 {PASSWORD}）：</div>
            <div className="da-grid">
              {DEMO_ACCOUNTS.map((a) => (
                <button key={a.username} type="button" className="da-btn" onClick={() => quickFill(a.username)}>
                  <b>{a.name} · {a.role}</b>
                  <span>{a.username}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
