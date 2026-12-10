import { useEffect, useState } from 'react'
import { api } from '../../api'
import type { AdminUser } from '../../types'

const ROLE_LABEL: Record<string, string> = { student: '学生', operator: '运营', admin: '超级管理员' }

export default function UserPanel() {
  const [users, setUsers] = useState<AdminUser[]>([])
  const [keyword, setKeyword] = useState('')
  const [role, setRole] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = async () => {
    const params = new URLSearchParams()
    if (keyword.trim()) params.set('q', keyword.trim())
    if (role) params.set('role', role)
    const list = await api.get<AdminUser[]>(`/admin/users?${params.toString()}`)
    setUsers(list)
  }

  useEffect(() => {
    void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [])

  const update = async (user: AdminUser, payload: Record<string, unknown>) => {
    setBusy(true)
    setError('')
    try {
      const updated = await api.patch<AdminUser>(`/admin/users/${user.id}`, payload)
      setUsers((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败')
    } finally {
      setBusy(false)
    }
  }

  const resetPassword = async (user: AdminUser) => {
    const password = window.prompt(`给 ${user.username} 设置新密码（至少 6 位）`)
    if (!password) return
    try {
      await api.post(`/admin/users/${user.id}/reset-password`, { password })
      window.alert('密码已重置')
    } catch (err) {
      setError(err instanceof Error ? err.message : '重置失败')
    }
  }

  return (
    <div>
      <div className="filter-bar">
        <input
          placeholder="搜索用户名 / 姓名"
          value={keyword}
          onChange={(event) => setKeyword(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') void load()
          }}
        />
        <select value={role} onChange={(event) => setRole(event.target.value)}>
          <option value="">全部角色</option>
          <option value="student">学生</option>
          <option value="operator">运营</option>
          <option value="admin">超级管理员</option>
        </select>
        <button className="ghost-btn" type="button" onClick={() => void load()}>
          搜索
        </button>
      </div>

      {error && <div className="form-error">{error}</div>}

      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>用户名</th>
              <th>姓名</th>
              <th>角色</th>
              <th>学院 / 年级</th>
              <th>报名 / 行程</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.id}>
                <td>{user.username}</td>
                <td>{user.display_name}</td>
                <td>
                  <select
                    value={user.role}
                    disabled={busy}
                    onChange={(event) => void update(user, { role: event.target.value })}
                  >
                    <option value="student">学生</option>
                    <option value="operator">运营</option>
                    <option value="admin">超级管理员</option>
                  </select>
                </td>
                <td>{[user.college, user.grade].filter(Boolean).join(' · ') || '—'}</td>
                <td>
                  {user.enrollment_count} / {user.intent_count}
                </td>
                <td>
                  <span className={`status-pill ${user.disabled ? 'draft' : 'published'}`}>
                    {user.disabled ? '已禁用' : '正常'}
                  </span>
                </td>
                <td className="row-actions">
                  <button type="button" disabled={busy} onClick={() => void update(user, { disabled: !user.disabled })}>
                    {user.disabled ? '启用' : '禁用'}
                  </button>
                  <button type="button" onClick={() => void resetPassword(user)}>
                    重置密码
                  </button>
                </td>
              </tr>
            ))}
            {users.length === 0 && (
              <tr>
                <td colSpan={7} className="table-empty">
                  没有符合条件的用户
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="muted-2" style={{ marginTop: 10, fontSize: 12 }}>
        角色说明：学生只能用对话和报名；运营能管活动、报名和采集；超级管理员还能管用户、设置和删除数据源。
      </p>
    </div>
  )
}
