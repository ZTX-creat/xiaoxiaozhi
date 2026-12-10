import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import type { Activity } from '../types'

function isoDay(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function shiftDay(iso: string, offset: number): string {
  const date = new Date(`${iso}T12:00:00`)
  date.setDate(date.getDate() + offset)
  return isoDay(date)
}

function timeText(iso: string): string {
  return iso?.slice(11, 16) ?? ''
}

export default function CalendarPage() {
  const [date, setDate] = useState(isoDay(new Date()))
  const [items, setItems] = useState<Activity[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .get<Activity[]>(`/activities?date=${date}`)
      .then((list) => {
        if (!cancelled) setItems(list)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : '加载失败')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [date])

  const weekday = useMemo(() => {
    const names = ['日', '一', '二', '三', '四', '五', '六']
    return `星期${names[new Date(`${date}T12:00:00`).getDay()]}`
  }, [date])

  return (
    <div className="page-inner">
      <div className="page-head">
        <div>
          <h1>活动日历</h1>
          <p>全校活动都在这里，选好场次去对话页让校小智算路线。</p>
        </div>
        <div className="date-bar">
          <button type="button" className="ghost-btn" onClick={() => setDate(shiftDay(date, -1))}>
            前一天
          </button>
          <input type="date" value={date} onChange={(event) => setDate(event.target.value)} />
          <button type="button" className="ghost-btn" onClick={() => setDate(shiftDay(date, 1))}>
            后一天
          </button>
          <button type="button" className="ghost-btn" onClick={() => setDate(isoDay(new Date()))}>
            今天
          </button>
        </div>
      </div>

      <div className="day-title">
        {date} · {weekday} · 共 {items.length} 场
      </div>

      {loading && <div className="empty-card">正在加载活动…</div>}
      {error && <div className="form-error">{error}</div>}
      {!loading && !error && items.length === 0 && (
        <div className="empty-card">这一天还没有发布活动，换个日期看看。</div>
      )}

      <div className="activity-grid">
        {items.map((item) => (
          <article className="activity-card" key={item.id}>
            <div className="activity-time">
              <strong>{timeText(item.start_at)}</strong>
              <span>{item.end_at ? `- ${timeText(item.end_at)}` : '开始'}</span>
            </div>
            <div className="activity-body">
              <h3>
                {item.title}
                {item.is_demo && <span className="tag subtle">演示数据</span>}
              </h3>
              <p>{item.description || '暂无活动介绍。'}</p>
              <div className="activity-meta">
                <span>📍 {item.location_name || '地点待定'}</span>
                <span>🏷 {item.organizer || '未标注主办方'}</span>
                {item.enroll_enabled && (
                  <span className="tag enroll">
                    {item.capacity ? `可报名 · 限 ${item.capacity} 人` : '可报名 · 不限名额'}
                  </span>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>
    </div>
  )
}
