import { useEffect, useState } from 'react'
import { api } from '../../api'
import type { OverviewData } from '../../types'

const CARDS: { key: keyof OverviewData; label: string; hint: string; section: string }[] = [
  { key: 'pending_drafts', label: '待审草稿', hint: '采集回来还没发布', section: 'crawl' },
  { key: 'today_activities', label: '今日活动', hint: '已发布，今天开始', section: 'activities' },
  { key: 'week_activities', label: '未来 7 天活动', hint: '已发布', section: 'activities' },
  { key: 'week_enrollments', label: '本周报名', hint: '确认 + 候补', section: 'roster' },
  { key: 'students', label: '在校学生账号', hint: '未禁用', section: 'users' },
  { key: 'source_errors', label: '采集源异常', hint: '上次抓取失败', section: 'crawl' },
]

function clock(iso: string): string {
  return iso.slice(5, 16).replace('T', ' ')
}

export default function OverviewPanel({ onJump }: { onJump: (section: string) => void }) {
  const [data, setData] = useState<OverviewData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get<OverviewData>('/admin/overview')
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [])

  if (error) return <div className="form-error">{error}</div>
  if (!data) return <div className="empty-card">正在加载概览…</div>

  return (
    <div className="overview">
      <div className="overview-grid">
        {CARDS.map((card) => (
          <button key={String(card.key)} className="overview-card" type="button" onClick={() => onJump(card.section)}>
            <span>{card.label}</span>
            <strong>{data[card.key] as number}</strong>
            <small>{card.hint}</small>
          </button>
        ))}
      </div>

      <div className="overview-recent">
        <h3>最近操作</h3>
        {data.recent_audits.length === 0 ? (
          <p className="muted-2">还没有记录。</p>
        ) : (
          <ul>
            {data.recent_audits.map((item) => (
              <li key={item.id}>
                <span className="audit-actor">{item.actor_name}</span>
                <span className="audit-action">{item.action}</span>
                <span className="audit-detail">{item.detail}</span>
                <em>{clock(item.created_at)}</em>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
