import { useCallback, useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import type { NotificationList } from '../types'

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [notifications, setNotifications] = useState<NotificationList>({ unread: 0, items: [] })
  const [open, setOpen] = useState(false)

  const load = useCallback(async () => {
    try {
      const data = await api.get<NotificationList>('/notifications?limit=10')
      setNotifications(data)
    } catch {
      /* 未登录或网络波动时忽略 */
    }
  }, [])

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => void load(), 60000)
    return () => window.clearInterval(timer)
  }, [load])

  const markAll = async () => {
    const data = await api.post<NotificationList>('/notifications/read-all')
    setNotifications(data)
  }

  const openItem = async (id: number) => {
    await api.post(`/notifications/${id}/read`)
    await load()
    setOpen(false)
    navigate('/schedule')
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <button className="brand" onClick={() => navigate('/')} type="button">
            <span className="brand-mark">智</span>
            <span className="brand-text">
              <strong>校小智</strong>
              <small>校园智能助手</small>
            </span>
          </button>

          <nav className="nav">
            <NavLink to="/" end>
              对话
            </NavLink>
            <NavLink to="/calendar">活动日历</NavLink>
            <NavLink to="/schedule">我的日程</NavLink>
            {user?.role === 'admin' || user?.role === 'operator' ? <NavLink to="/admin">管理后台</NavLink> : null}
          </nav>

          <div className="user-box">
            <button
              className={`bell-btn ${notifications.unread > 0 ? 'has-unread' : ''}`}
              type="button"
              aria-label="通知"
              onClick={() => setOpen((value) => !value)}
            >
              <span className="bell-icon">🔔</span>
              {notifications.unread > 0 && (
                <span className="bell-badge">{notifications.unread > 9 ? '9+' : notifications.unread}</span>
              )}
            </button>
            <span className={`role-badge ${user?.role ?? ''}`}>
              {user?.role === 'admin' ? '管理员' : user?.role === 'operator' ? '运营' : '学生'}
            </span>
            <span className="user-name">{user?.display_name || user?.username}</span>
            <button
              className="ghost-btn"
              type="button"
              onClick={() => {
                logout()
                navigate('/login')
              }}
            >
              退出
            </button>
          </div>
        </div>

        {open && (
          <>
            <div className="bell-backdrop" onClick={() => setOpen(false)} />
            <div className="bell-panel">
              <div className="bell-head">
                <strong>通知</strong>
                <button className="ghost-btn" type="button" onClick={() => void markAll()}>
                  全部已读
                </button>
              </div>
              {notifications.items.length === 0 ? (
                <p className="bell-empty">
                  还没有提醒。可以对校小智说："这场我要去，提前 30 分钟提醒我。"
                </p>
              ) : (
                <ul className="bell-list">
                  {notifications.items.map((item) => (
                    <li
                      key={item.id}
                      className={item.read_at ? '' : 'unread'}
                      onClick={() => void openItem(item.id)}
                    >
                      <strong>{item.title}</strong>
                      <span>{item.body}</span>
                      <em>{item.created_at.slice(5, 16).replace('T', ' ')}</em>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </>
        )}
      </header>

      <main className="page">
        <Outlet />
      </main>
    </div>
  )
}
