import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Enrollment, Intent } from '../types'

function dayOf(iso: string): string {
  return iso.slice(5, 10).replace('-', '/')
}

function clock(iso: string | null): string {
  if (!iso) return ''
  return iso.slice(11, 16)
}

export default function SchedulePage() {
  const [items, setItems] = useState<Intent[]>([])
  const [enrollments, setEnrollments] = useState<Enrollment[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = async () => {
    const [intentList, enrollmentList] = await Promise.all([
      api.get<Intent[]>('/intents'),
      api.get<Enrollment[]>('/enrollments'),
    ])
    setItems(intentList)
    setEnrollments(enrollmentList)
  }

  useEffect(() => {
    void load()
      .catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
      .finally(() => setLoading(false))
  }, [])

  const cancelIntent = async (intent: Intent) => {
    if (!window.confirm(`取消「${intent.title}」的行程和提醒？`)) return
    await api.del(`/intents/${intent.id}`)
    await load()
  }

  const cancelEnrollment = async (enrollment: Enrollment) => {
    if (!window.confirm(`取消「${enrollment.title}」的系统内报名？`)) return
    await api.del(`/enrollments/${enrollment.activity_id}`)
    await load()
  }

  return (
    <div className="page-inner">
      <div className="page-head">
        <div>
          <h1>我的日程</h1>
          <p>标记了"我要去"的活动、系统内报名，以及按步行时间算好的出发时间。</p>
        </div>
      </div>

      {error && <div className="form-error">{error}</div>}
      {loading && <div className="empty-card">正在加载…</div>}

      {!loading && (
        <>
          <div className="schedule-section">
            <h2>我要去</h2>
            {items.length === 0 ? (
              <div className="empty-card">
                还没有安排。去对话里说一句"这场我要去，我在 A3，提前 30 分钟提醒我"，这里就会出现。
              </div>
            ) : (
              <div className="schedule-list">
                {items.map((item) => (
                  <article className="schedule-card" key={item.id}>
                    <div className="schedule-date">
                      <strong>{dayOf(item.start_at)}</strong>
                      <span>{clock(item.start_at)}</span>
                    </div>
                    <div className="schedule-body">
                      <h3>{item.title}</h3>
                      <p>
                        {item.location_name || '地点待定'}
                        {item.organizer ? ` · ${item.organizer}` : ''}
                      </p>
                      <div className="schedule-times">
                        {item.depart_at && <span className="strong-meta">{clock(item.depart_at)} 出发</span>}
                        {item.remind_at && <span>{clock(item.remind_at)} 站内提醒</span>}
                        {item.walk_minutes > 0 && <span>步行约 {item.walk_minutes} 分钟</span>}
                        {item.origin_name && <span>从 {item.origin_name}</span>}
                      </div>
                    </div>
                    <button className="ghost-btn" type="button" onClick={() => void cancelIntent(item)}>
                      取消
                    </button>
                  </article>
                ))}
              </div>
            )}
          </div>

          <div className="schedule-section">
            <h2>我报名的活动</h2>
            {enrollments.length === 0 ? (
              <div className="empty-card">
                还没有报名。对校小智说"帮我报这场"，它会检查名额和截止时间。
              </div>
            ) : (
              <div className="schedule-list">
                {enrollments.map((item) => (
                  <article className="schedule-card" key={item.id}>
                    <div className="schedule-date">
                      <strong>{dayOf(item.start_at)}</strong>
                      <span>{clock(item.start_at)}</span>
                    </div>
                    <div className="schedule-body">
                      <h3>{item.title}</h3>
                      <p>
                        {item.location_name || '地点待定'}
                        {item.organizer ? ` · ${item.organizer}` : ''}
                      </p>
                      <div className="schedule-times">
                        {item.status === 'confirmed' ? (
                          <span className="enroll-status confirmed">已确认</span>
                        ) : (
                          <span className="enroll-status waitlist">
                            候补第 {item.position ?? '?'} 位
                          </span>
                        )}
                        <span>系统内报名，不代表学校官方报名结果</span>
                      </div>
                    </div>
                    <button className="ghost-btn" type="button" onClick={() => void cancelEnrollment(item)}>
                      取消报名
                    </button>
                  </article>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
