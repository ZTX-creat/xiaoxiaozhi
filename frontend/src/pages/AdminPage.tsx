import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import ActivityForm from '../components/ActivityForm'
import type { ActivityPayload } from '../components/ActivityForm'
import CrawlPanel from '../components/CrawlPanel'
import AuditPanel from '../components/admin/AuditPanel'
import OverviewPanel from '../components/admin/OverviewPanel'
import RosterPanel from '../components/admin/RosterPanel'
import SettingsPanel from '../components/admin/SettingsPanel'
import UserPanel from '../components/admin/UserPanel'
import { downloadFile } from '../download'
import type { Activity, Place } from '../types'

type Section = 'overview' | 'activities' | 'roster' | 'crawl' | 'users' | 'logs' | 'settings'

const SECTIONS: { key: Section; label: string; superOnly?: boolean }[] = [
  { key: 'overview', label: '概览' },
  { key: 'activities', label: '活动管理' },
  { key: 'roster', label: '报名名单' },
  { key: 'crawl', label: '通知采集' },
  { key: 'users', label: '用户管理', superOnly: true },
  { key: 'logs', label: '操作日志' },
  { key: 'settings', label: '系统设置', superOnly: true },
]

const TITLES: Record<Section, { title: string; desc: string }> = {
  overview: { title: '概览', desc: '今天要处理的事，一页看完。' },
  activities: { title: '活动管理', desc: '发布、下架、修改活动；支持批量操作与导出。' },
  roster: { title: '报名名单', desc: '看谁报了名、候补排第几，可手动加人、移出、导出。' },
  crawl: { title: '通知采集', desc: '数据源管理、关键词过滤、抓取历史、待审草稿。' },
  users: { title: '用户管理', desc: '禁用账号、重置密码、调整角色。' },
  logs: { title: '操作日志', desc: '谁在什么时候改了什么，可追溯。' },
  settings: { title: '系统设置', desc: '步行速度、提醒默认值、采集间隔。' },
}

function isoDay(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function dayText(iso: string): string {
  return `${iso.slice(5, 10)} ${iso.slice(11, 16)}`
}

export default function AdminPage() {
  const { user } = useAuth()
  const isSuper = user?.role === 'admin'
  const [section, setSection] = useState<Section>('overview')
  const [activities, setActivities] = useState<Activity[]>([])
  const [places, setPlaces] = useState<Place[]>([])
  const [keyword, setKeyword] = useState('')
  const [organizer, setOrganizer] = useState('')
  const [status, setStatus] = useState('')
  const [date, setDate] = useState('')
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<Activity | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [modalError, setModalError] = useState('')

  const load = async () => {
    const [activityList, placeList] = await Promise.all([
      api.get<Activity[]>('/activities'),
      api.get<Place[]>('/campus/places'),
    ])
    setActivities(activityList)
    setPlaces(placeList)
  }

  useEffect(() => {
    void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [])

  const filtered = useMemo(() => {
    return activities.filter((item) => {
      if (keyword && !item.title.includes(keyword)) return false
      if (organizer && !item.organizer.includes(organizer)) return false
      if (status && item.status !== status) return false
      if (date && !item.start_at.startsWith(date)) return false
      return true
    })
  }, [activities, keyword, organizer, status, date])

  const today = isoDay(new Date())
  const stats = useMemo(() => {
    return {
      total: activities.length,
      today: activities.filter((item) => item.start_at.startsWith(today)).length,
      draft: activities.filter((item) => item.status === 'draft').length,
      crawled: activities.filter((item) => item.source_type === 'crawl').length,
    }
  }, [activities, today])

  const save = async (payload: ActivityPayload) => {
    setBusy(true)
    setError('')
    setModalError('')
    try {
      if (editing) await api.put(`/activities/${editing.id}`, payload)
      else await api.post('/activities', payload)
      setModalOpen(false)
      setEditing(null)
      await load()
    } catch (err) {
      setModalError(err instanceof Error ? err.message : '保存失败')
    } finally {
      setBusy(false)
    }
  }

  const remove = async (activity: Activity) => {
    if (!window.confirm(`删除活动「${activity.title}」？`)) return
    await api.del(`/activities/${activity.id}`)
    await load()
  }

  const batch = async (action: 'publish' | 'expire' | 'delete') => {
    if (selectedIds.length === 0) return
    if (action === 'delete' && !window.confirm(`删除选中的 ${selectedIds.length} 场活动？`)) return
    await api.post('/activities/batch', { ids: selectedIds, action })
    setSelectedIds([])
    await load()
  }

  const exportCsv = async () => {
    await downloadFile('/activities/export.csv', 'activities.csv')
  }

  const visibleSections = SECTIONS.filter((item) => !item.superOnly || isSuper)

  return (
    <div className="admin-shell">
      <aside className="admin-nav">
        <div className="admin-nav-head">
          <span className="brand-mark">智</span>
          <div>
            <strong>管理后台</strong>
            <small>{isSuper ? '超级管理员' : '运营'}</small>
          </div>
        </div>
        {visibleSections.map((item) => (
          <button
            key={item.key}
            type="button"
            className={section === item.key ? 'active' : ''}
            onClick={() => setSection(item.key)}
          >
            {item.label}
          </button>
        ))}
      </aside>

      <section className="admin-main">
        <div className="page-head">
          <div>
            <h1>{TITLES[section].title}</h1>
            <p>{TITLES[section].desc}</p>
          </div>
          {section === 'activities' && (
            <div className="head-actions">
              <button className="ghost-btn" type="button" onClick={() => void exportCsv()}>
                导出 CSV
              </button>
              <button className="primary-btn" type="button" onClick={() => { setEditing(null); setModalError(''); setModalOpen(true) }}>
                ＋ 新建活动
              </button>
            </div>
          )}
        </div>

        {section === 'overview' && <OverviewPanel onJump={(value) => setSection(value as Section)} />}

        {section === 'roster' && <RosterPanel />}

        {section === 'crawl' && <CrawlPanel places={places} onPublished={() => void load()} />}

        {section === 'users' && <UserPanel />}

        {section === 'logs' && <AuditPanel />}

        {section === 'settings' && <SettingsPanel />}

        {section === 'activities' && (
          <>
            <div className="stat-row">
              <div className="stat-card"><span>全部活动</span><strong>{stats.total}</strong></div>
              <div className="stat-card"><span>今日活动</span><strong>{stats.today}</strong></div>
              <div className="stat-card"><span>草稿</span><strong>{stats.draft}</strong></div>
              <div className="stat-card"><span>通知采集</span><strong>{stats.crawled}</strong></div>
            </div>

            <div className="filter-bar">
              <input placeholder="搜索活动名称" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
              <input placeholder="主办方" value={organizer} onChange={(event) => setOrganizer(event.target.value)} />
              <input type="date" value={date} onChange={(event) => setDate(event.target.value)} />
              <select value={status} onChange={(event) => setStatus(event.target.value)}>
                <option value="">全部状态</option>
                <option value="published">已发布</option>
                <option value="draft">草稿</option>
                <option value="expired">已结束</option>
              </select>
              <button
                type="button"
                className="ghost-btn"
                onClick={() => { setKeyword(''); setOrganizer(''); setDate(''); setStatus('') }}
              >
                重置
              </button>
            </div>

            {selectedIds.length > 0 && (
              <div className="batch-bar">
                已选 {selectedIds.length} 条
                <button className="ghost-btn" type="button" onClick={() => void batch('publish')}>批量发布</button>
                <button className="ghost-btn" type="button" onClick={() => void batch('expire')}>批量下架</button>
                <button className="ghost-btn danger" type="button" onClick={() => void batch('delete')}>批量删除</button>
                <button className="ghost-btn" type="button" onClick={() => setSelectedIds([])}>取消选择</button>
              </div>
            )}

            {error && <div className="form-error">{error}</div>}

            <div className="table-card">
              <table>
                <thead>
                  <tr>
                    <th className="check-col">
                      <input
                        type="checkbox"
                        checked={filtered.length > 0 && selectedIds.length === filtered.length}
                        onChange={(event) =>
                          setSelectedIds(event.target.checked ? filtered.map((item) => item.id) : [])
                        }
                      />
                    </th>
                    <th>时间</th>
                    <th>活动</th>
                    <th>主办方</th>
                    <th>地点</th>
                    <th>状态</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.length === 0 && (
                    <tr><td colSpan={7} className="table-empty">没有符合条件的活动</td></tr>
                  )}
                  {filtered.map((activity) => (
                    <tr key={activity.id}>
                      <td className="check-col">
                        <input
                          type="checkbox"
                          checked={selectedIds.includes(activity.id)}
                          onChange={(event) =>
                            setSelectedIds((previous) =>
                              event.target.checked
                                ? [...previous, activity.id]
                                : previous.filter((id) => id !== activity.id),
                            )
                          }
                        />
                      </td>
                      <td className="mono">{dayText(activity.start_at)}</td>
                      <td>
                        <div className="cell-title">
                          {activity.title}
                          {activity.is_demo && <span className="tag subtle">演示</span>}
                          {activity.source_type === 'crawl' && <span className="tag crawl">通知采集</span>}
                        </div>
                        <div className="cell-sub">{activity.description.slice(0, 40) || '—'}</div>
                      </td>
                      <td>{activity.organizer || '—'}</td>
                      <td>{activity.location_name || '—'}</td>
                      <td>
                        <span className={`status-pill ${activity.status}`}>
                          {activity.status === 'published' ? '已发布' : activity.status === 'expired' ? '已结束' : '草稿'}
                        </span>
                      </td>
                      <td className="row-actions">
                        <button type="button" onClick={() => { setEditing(activity); setModalError(''); setModalOpen(true) }}>编辑</button>
                        <button type="button" className="danger" onClick={() => void remove(activity)}>删除</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>

      {modalOpen && (
        <div className="modal-backdrop" onClick={() => { setModalOpen(false); setModalError('') }}>
          <div className="modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-head">
              <h2>{editing ? '编辑活动' : '新建活动'}</h2>
              <button type="button" className="ghost-btn" onClick={() => { setModalOpen(false); setModalError('') }}>关闭</button>
            </div>
            {modalError && <div className="form-error">{modalError}</div>}
            <ActivityForm
              key={editing?.id ?? 'new'}
              places={places}
              initial={editing}
              busy={busy}
              onCancel={() => { setModalOpen(false); setModalError('') }}
              onSubmit={(payload) => void save(payload)}
            />
          </div>
        </div>
      )}
    </div>
  )
}
