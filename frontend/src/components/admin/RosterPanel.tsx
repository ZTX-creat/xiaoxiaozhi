import { useEffect, useState } from 'react'
import { api } from '../../api'
import { downloadFile } from '../../download'
import type { Activity, Roster } from '../../types'

export default function RosterPanel() {
  const [activities, setActivities] = useState<Activity[]>([])
  const [selected, setSelected] = useState<string>('')
  const [roster, setRoster] = useState<Roster | null>(null)
  const [username, setUsername] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api
      .get<Activity[]>('/activities')
      .then((list) => setActivities(list.filter((item) => item.enroll_enabled)))
      .catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [])

  const loadRoster = async (activityId: string) => {
    if (!activityId) {
      setRoster(null)
      return
    }
    const data = await api.get<Roster>(`/admin/activities/${activityId}/enrollments`)
    setRoster(data)
  }

  useEffect(() => {
    void loadRoster(selected).catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [selected])

  const add = async () => {
    if (!selected || !username.trim()) return
    setBusy(true)
    setError('')
    try {
      const data = await api.post<Roster>(`/admin/activities/${selected}/enrollments`, {
        username: username.trim(),
      })
      setRoster(data)
      setUsername('')
    } catch (err) {
      setError(err instanceof Error ? err.message : '添加失败')
    } finally {
      setBusy(false)
    }
  }

  const remove = async (entryId: number) => {
    if (!selected || !window.confirm('把这位同学移出名单？确认名额会自动转给候补。')) return
    const data = await api.del<Roster>(`/admin/activities/${selected}/enrollments/${entryId}`)
    setRoster(data)
  }

  const exportCsv = async () => {
    if (!selected) return
    await downloadFile(`/admin/activities/${selected}/enrollments.csv`, `roster-${selected}.csv`)
  }

  return (
    <div className="roster-panel">
      <div className="filter-bar">
        <select value={selected} onChange={(event) => setSelected(event.target.value)}>
          <option value="">选择活动（仅显示开放报名的）</option>
          {activities.map((activity) => (
            <option key={activity.id} value={activity.id}>
              {activity.start_at.slice(5, 16).replace('T', ' ')} · {activity.title}
            </option>
          ))}
        </select>
        <button className="ghost-btn" type="button" disabled={!selected} onClick={() => void exportCsv()}>
          导出 CSV
        </button>
      </div>

      {error && <div className="form-error">{error}</div>}

      {roster && (
        <>
          <div className="roster-summary">
            <strong>{roster.title}</strong>
            <span>
              已确认 {roster.confirmed} / {roster.capacity ?? '不限'} · 候补 {roster.waitlist}
            </span>
            <div className="roster-add">
              <input
                placeholder="按用户名手动加人"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
              <button className="primary-btn small" type="button" disabled={busy} onClick={() => void add()}>
                加人
              </button>
            </div>
          </div>

          <div className="table-card">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>用户名</th>
                  <th>姓名</th>
                  <th>学院</th>
                  <th>状态</th>
                  <th>报名时间</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {roster.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="table-empty">
                      还没有人报名
                    </td>
                  </tr>
                )}
                {roster.items.map((item, index) => (
                  <tr key={item.id}>
                    <td className="mono">{index + 1}</td>
                    <td>{item.username}</td>
                    <td>{item.display_name}</td>
                    <td>{item.college || '—'}</td>
                    <td>
                      {item.status === 'confirmed' ? (
                        <span className="enroll-status confirmed">已确认</span>
                      ) : (
                        <span className="enroll-status waitlist">候补 {item.position}</span>
                      )}
                    </td>
                    <td className="mono">{item.created_at.slice(5, 16).replace('T', ' ')}</td>
                    <td>
                      <button className="ghost-btn" type="button" onClick={() => void remove(item.id)}>
                        移出
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {!selected && <div className="empty-card">先选一场活动，再看报名名单。</div>}
    </div>
  )
}
