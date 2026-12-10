import { useEffect, useState } from 'react'
import { api } from '../../api'
import type { AuditEntry } from '../../types'

export default function AuditPanel() {
  const [logs, setLogs] = useState<AuditEntry[]>([])
  const [actor, setActor] = useState('')
  const [action, setAction] = useState('')
  const [error, setError] = useState('')

  const load = async () => {
    const params = new URLSearchParams({ limit: '200' })
    if (actor.trim()) params.set('actor', actor.trim())
    if (action.trim()) params.set('action', action.trim())
    setLogs(await api.get<AuditEntry[]>(`/admin/audit-logs?${params.toString()}`))
  }

  useEffect(() => {
    void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [])

  return (
    <div>
      <div className="filter-bar">
        <input placeholder="操作人" value={actor} onChange={(event) => setActor(event.target.value)} />
        <input
          placeholder="动作，如 activity.delete"
          value={action}
          onChange={(event) => setAction(event.target.value)}
        />
        <button className="ghost-btn" type="button" onClick={() => void load()}>
          筛选
        </button>
      </div>

      {error && <div className="form-error">{error}</div>}

      <div className="table-card">
        <table>
          <thead>
            <tr>
              <th>时间</th>
              <th>操作人</th>
              <th>动作</th>
              <th>对象</th>
              <th>详情</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((item) => (
              <tr key={item.id}>
                <td className="mono">{item.created_at.slice(5, 16).replace('T', ' ')}</td>
                <td>{item.actor_name}</td>
                <td className="mono">{item.action}</td>
                <td>
                  {item.target_type}
                  {item.target_id ? ` #${item.target_id}` : ''}
                </td>
                <td>{item.detail || '—'}</td>
              </tr>
            ))}
            {logs.length === 0 && (
              <tr>
                <td colSpan={5} className="table-empty">
                  还没有操作记录
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
