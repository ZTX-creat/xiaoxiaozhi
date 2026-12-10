import { useState } from 'react'
import type { FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'

type Mode = 'login' | 'register'

export default function LoginPage() {
  const { user, login, register } = useAuth()
  const navigate = useNavigate()
  const location = useLocation() as { state?: { from?: string } }
  const [mode, setMode] = useState<Mode>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [college, setCollege] = useState('')
  const [grade, setGrade] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to={location.state?.from || '/'} replace />

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      if (mode === 'login') {
        await login(username.trim(), password)
      } else {
        await register({
          username: username.trim(),
          password,
          display_name: displayName.trim(),
          college: college.trim(),
          grade: grade.trim(),
        })
      }
      navigate(location.state?.from || '/', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : '操作失败，请稍后再试')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-page">
      <section className="login-hero">
        <div className="login-brand">
          <span className="brand-mark large">智</span>
          <div>
            <h1>校小智</h1>
            <p>基于大模型的校园智能助手</p>
          </div>
        </div>

        <div className="hero-copy">
          <h2>
            问一句，
            <br />
            它自己会查、会想、会算。
          </h2>
          <p>不用翻通知、不用问同学。活动在哪、几点开始、从教学楼走过去要多久，一次问清楚。</p>
        </div>

        <ul className="hero-points">
          <li>
            <span>01</span>查活动日历：今天工会、团委、学院都有什么活动
          </li>
          <li>
            <span>02</span>多场活动让你自己选，不替你拿主意
          </li>
          <li>
            <span>03</span>选完自动算步行路线和到达时间
          </li>
        </ul>

        <div className="hero-foot">大连东软信息学院 · 软件园校区</div>
      </section>

      <section className="login-panel">
        <div className="login-card">
          <div className="login-tabs">
            <button className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')} type="button">
              登录
            </button>
            <button
              className={mode === 'register' ? 'active' : ''}
              onClick={() => setMode('register')}
              type="button"
            >
              注册
            </button>
          </div>

          <h3>{mode === 'login' ? '欢迎回来' : '创建学生账号'}</h3>
          <p className="login-sub">
            {mode === 'login' ? '用账号密码登录，继续和校小智对话。' : '注册后即可开始对话，管理员账号由系统初始化。'}
          </p>

          <form onSubmit={submit} className="form">
            <label>
              用户名
              <input
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                placeholder="学号或自定义用户名"
                autoComplete="username"
                required
              />
            </label>
            <label>
              密码
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="至少 6 位"
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                required
              />
            </label>

            {mode === 'register' && (
              <>
                <label>
                  昵称
                  <input
                    value={displayName}
                    onChange={(event) => setDisplayName(event.target.value)}
                    placeholder="同学怎么称呼你"
                  />
                </label>
                <div className="form-row">
                  <label>
                    学院
                    <input value={college} onChange={(event) => setCollege(event.target.value)} placeholder="选填" />
                  </label>
                  <label>
                    年级
                    <input value={grade} onChange={(event) => setGrade(event.target.value)} placeholder="选填" />
                  </label>
                </div>
              </>
            )}

            {error && <div className="form-error">{error}</div>}

            <button className="primary-btn" disabled={busy} type="submit">
              {busy ? '请稍候…' : mode === 'login' ? '登录' : '注册并进入'}
            </button>
          </form>

          {mode === 'login' && (
            <p className="login-hint">
              演示管理员：<code>admin / admin123456</code>
            </p>
          )}
        </div>
      </section>
    </div>
  )
}
