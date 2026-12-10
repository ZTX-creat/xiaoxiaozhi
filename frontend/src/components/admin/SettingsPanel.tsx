import { useEffect, useState } from 'react'
import { api } from '../../api'
import type { SettingsMap } from '../../types'

const FIELDS: { key: keyof SettingsMap; label: string; hint: string; type?: string }[] = [
  { key: 'walking_speed_m_per_min', label: '步行速度（米/分钟）', hint: '路线耗时按这个换算，默认 75', type: 'number' },
  { key: 'reminder_extra_minutes', label: '提醒默认提前量（分钟）', hint: '用户没说提前多久时，按"步行时间 + 这个值"提醒', type: 'number' },
  { key: 'crawl_interval_minutes', label: '自动采集间隔（分钟）', hint: '0 表示只手动抓取', type: 'number' },
  { key: 'announcement', label: '首页公告', hint: '暂时留空即可' },
]

export default function SettingsPanel() {
  const [values, setValues] = useState<SettingsMap | null>(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get<SettingsMap>('/admin/settings')
      .then(setValues)
      .catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [])

  const save = async () => {
    if (!values) return
    setError('')
    setMessage('')
    try {
      const updated = await api.put<SettingsMap>('/admin/settings', values)
      setValues(updated)
      setMessage('已保存，下一次请求开始生效。')
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败')
    }
  }

  if (error && !values) return <div className="form-error">{error}</div>
  if (!values) return <div className="empty-card">正在加载设置…</div>

  return (
    <div className="settings-panel">
      {FIELDS.map((field) => (
        <label key={field.key}>
          {field.label}
          <input
            type={field.type ?? 'text'}
            value={values[field.key]}
            onChange={(event) => setValues({ ...values, [field.key]: event.target.value })}
          />
          <small>{field.hint}</small>
        </label>
      ))}
      {error && <div className="form-error">{error}</div>}
      {message && <div className="notice-bar">{message}</div>}
      <div className="form-actions">
        <button className="primary-btn" type="button" onClick={() => void save()}>
          保存设置
        </button>
      </div>
    </div>
  )
}
