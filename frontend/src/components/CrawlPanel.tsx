import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api } from '../api'
import type { Activity, CrawlItem, CrawlRun, CrawlRunLog, CrawlSource, Place } from '../types'
import ActivityForm from './ActivityForm'
import type { ActivityPayload } from './ActivityForm'

interface DuplicateInfo {
  message: string
  candidate: { id: number; title: string; start_at: string; score: number }
}

function timeText(iso: string | null): string {
  if (!iso) return '从未'
  return iso.slice(5, 16).replace('T', ' ')
}

function dayText(iso: string | undefined): string {
  if (!iso) return ''
  return iso.slice(5, 16).replace('T', ' ')
}

function toActivity(item: CrawlItem): Activity {
  const data = item.extracted ?? {}
  return {
    id: -item.id,
    title: data.title || item.title,
    organizer: data.organizer || '',
    description: data.description || '',
    start_at: data.start_at || '',
    end_at: data.end_at || null,
    location_id: '',
    location_name: data.location_name || '',
    status: 'published',
    is_demo: false,
    source_url: item.url,
  }
}

export default function CrawlPanel({ places, onPublished }: { places: Place[]; onPublished: () => void }) {
  const [sources, setSources] = useState<CrawlSource[]>([])
  const [items, setItems] = useState<CrawlItem[]>([])
  const [statusFilter, setStatusFilter] = useState('pending')
  const [running, setRunning] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [modalError, setModalError] = useState('')
  const [notice, setNotice] = useState('')
  const [editing, setEditing] = useState<CrawlItem | null>(null)
  const [conflict, setConflict] = useState<{ info: DuplicateInfo; payload: ActivityPayload } | null>(null)
  const [sourceName, setSourceName] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [drafts, setDrafts] = useState<Record<number, { enabled: boolean; keywords: string }>>({})
  const [runsSource, setRunsSource] = useState<CrawlSource | null>(null)
  const [runs, setRuns] = useState<CrawlRunLog[]>([])

  const load = useCallback(async () => {
    const [sourceList, itemList] = await Promise.all([
      api.get<CrawlSource[]>('/admin/sources'),
      api.get<CrawlItem[]>(`/admin/crawl-items?status=${statusFilter}&limit=50`),
    ])
    setSources(sourceList)
    setItems(itemList)
    setDrafts((previous) => {
      const next = { ...previous }
      for (const source of sourceList) {
        if (!next[source.id]) next[source.id] = { enabled: source.enabled, keywords: source.keywords }
      }
      return next
    })
  }, [statusFilter])

  useEffect(() => {
    void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
  }, [load])

  const openEditor = (item: CrawlItem) => {
    setEditing(item)
    setConflict(null)
    setModalError('')
  }

  const closeEditor = () => {
    setEditing(null)
    setConflict(null)
    setModalError('')
  }

  const runSource = async (id: number) => {
    setRunning(id)
    setError('')
    setNotice('')
    try {
      const result = await api.post<CrawlRun>(`/admin/sources/${id}/fetch`)
      setNotice(`${result.name}：${result.message}`)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : '抓取失败')
    } finally {
      setRunning(null)
    }
  }

  const ignore = async (id: number) => {
    await api.post(`/admin/crawl-items/${id}/ignore`)
    await load()
  }

  const publish = async (payload: ActivityPayload, force = false) => {
    if (!editing) return
    setBusy(true)
    setError('')
    setModalError('')
    try {
      await api.post(
        `/admin/crawl-items/${editing.id}/publish${force ? '?force=true' : ''}`,
        payload,
      )
      setConflict(null)
      setEditing(null)
      setModalError('')
      await load()
      onPublished()
      setNotice(force ? '已强制新建活动。' : '已发布为活动，学生现在可以在对话里查到它。')
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && !force) {
        setConflict({ info: err.detail as DuplicateInfo, payload })
        return
      }
      setModalError(err instanceof Error ? err.message : '发布失败')
    } finally {
      setBusy(false)
    }
  }

  const merge = async () => {
    if (!conflict || !editing) return
    setBusy(true)
    setError('')
    setModalError('')
    try {
      await api.post(
        `/admin/crawl-items/${editing.id}/merge?activity_id=${conflict.info.candidate.id}`,
      )
      setConflict(null)
      setEditing(null)
      await load()
      onPublished()
      setNotice('已合并到已有活动，新的来源链接也记下了。')
    } catch (err) {
      setModalError(err instanceof Error ? err.message : '合并失败')
    } finally {
      setBusy(false)
    }
  }

  const addSource = async (event: FormEvent) => {
    event.preventDefault()
    if (!sourceName.trim() || !sourceUrl.trim()) return
    setError('')
    try {
      await api.post<CrawlSource>('/admin/sources', {
        name: sourceName.trim(),
        list_url: sourceUrl.trim(),
      })
      setSourceName('')
      setSourceUrl('')
      await load()
      setNotice('数据源已添加，点"立即抓取"试试。')
    } catch (err) {
      setError(err instanceof Error ? err.message : '添加失败')
    }
  }

  const saveSource = async (source: CrawlSource) => {
    const draft = drafts[source.id]
    if (!draft) return
    setError('')
    try {
      await api.patch<CrawlSource>(`/admin/sources/${source.id}`, draft)
      await load()
      setNotice(`数据源「${source.name}」已更新。`)
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败')
    }
  }

  const deleteSource = async (source: CrawlSource) => {
    if (!window.confirm(`删除数据源「${source.name}」？未审核的草稿会一起删除，已发布的活动保留。`)) return
    try {
      await api.del(`/admin/sources/${source.id}`)
      await load()
      setNotice('数据源已删除。')
    } catch (err) {
      setError(err instanceof Error ? err.message : '删除失败')
    }
  }

  const openRuns = async (source: CrawlSource) => {
    setRunsSource(source)
    try {
      setRuns(await api.get<CrawlRunLog[]>(`/admin/sources/${source.id}/runs?limit=20`))
    } catch (err) {
      setError(err instanceof Error ? err.message : '历史加载失败')
    }
  }

  return (
    <div className="crawl-panel">
      {error && <div className="form-error">{error}</div>}
      {notice && <div className="notice-bar">{notice}</div>}

      <div className="source-row">
        {sources.map((source) => {
          const draft = drafts[source.id] ?? { enabled: source.enabled, keywords: source.keywords }
          return (
            <article className="source-card" key={source.id}>
              <div className="source-head">
                <strong>{source.name}</strong>
                <span className={`status-pill ${source.last_status === 'error' ? 'draft' : 'published'}`}>
                  {source.last_status === 'error'
                    ? '抓取异常'
                    : source.last_status === 'partial'
                      ? '部分失败'
                      : source.last_status === 'ok'
                        ? '正常'
                        : '未运行'}
                </span>
              </div>
              <a className="source-url" href={source.list_url} target="_blank" rel="noreferrer">
                {source.list_url}
              </a>
              <div className="source-meta">
                待审 <strong>{source.pending_count}</strong> 条 · 上次抓取 {timeText(source.last_run_at)}
              </div>
              <p className="source-message">{source.last_message || '还没有抓取过，点"立即抓取"试试。'}</p>

              <input
                className="keywords-input"
                placeholder="标题关键词过滤，逗号分隔（留空=全部）"
                value={draft.keywords}
                onChange={(event) =>
                  setDrafts((previous) => ({
                    ...previous,
                    [source.id]: { ...draft, keywords: event.target.value },
                  }))
                }
              />
              <label className="checkbox-line">
                <input
                  type="checkbox"
                  checked={draft.enabled}
                  onChange={(event) =>
                    setDrafts((previous) => ({
                      ...previous,
                      [source.id]: { ...draft, enabled: event.target.checked },
                    }))
                  }
                />
                启用这个源
              </label>

              <div className="source-actions">
                <button
                  className="primary-btn small"
                  type="button"
                  disabled={running !== null}
                  onClick={() => void runSource(source.id)}
                >
                  {running === source.id ? '抓取中…' : running !== null ? '等待中' : '立即抓取'}
                </button>
                <button className="ghost-btn" type="button" onClick={() => void saveSource(source)}>
                  保存设置
                </button>
                <button className="ghost-btn" type="button" onClick={() => void openRuns(source)}>
                  历史
                </button>
                <button className="ghost-btn danger" type="button" onClick={() => void deleteSource(source)}>
                  删除
                </button>
              </div>
            </article>
          )
        })}
        {sources.length === 0 && <div className="empty-card">还没有配置数据源。</div>}
      </div>

      <form className="source-add" onSubmit={(event) => void addSource(event)}>
        <input
          placeholder="数据源名称，如 校团委"
          value={sourceName}
          onChange={(event) => setSourceName(event.target.value)}
        />
        <input
          placeholder="列表页地址，如 http://xtw.neusoft.edu.cn/26236/"
          value={sourceUrl}
          onChange={(event) => setSourceUrl(event.target.value)}
        />
        <button className="ghost-btn" type="submit">
          ＋ 添加数据源
        </button>
      </form>

      <div className="crawl-toolbar">
        <div>
          <h2>待审核草稿</h2>
          <p>采集到的通知不会自动上线，核对时间和地点后再发布。</p>
        </div>
        <div className="crawl-filters">
          <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
            <option value="pending">待审核</option>
            <option value="approved">已发布</option>
            <option value="ignored">已忽略</option>
            <option value="not_activity">非活动</option>
            <option value="failed">抓取失败</option>
            <option value="all">全部</option>
          </select>
          <button className="ghost-btn" type="button" onClick={() => void load()}>
            刷新
          </button>
        </div>
      </div>

      {items.length === 0 && <div className="empty-card">这个状态下没有草稿。</div>}

      <div className="crawl-list">
        {items.map((item) => {
          const data = item.extracted ?? {}
          return (
            <article className="crawl-item" key={item.id}>
              <div className="crawl-main">
                <h3>{item.title}</h3>
                <div className="crawl-meta">
                  <span>通知发布 {item.published_at ?? '未知'}</span>
                  {data.start_at && <span className="strong-meta">活动时间 {dayText(data.start_at)}</span>}
                  {data.location_name && <span>📍 {data.location_name}</span>}
                  <span className="tag subtle">{data.method === 'llm' ? '模型抽取' : '规则抽取'}</span>
                  {typeof data.confidence === 'number' && (
                    <span className="muted-2">置信度 {Math.round(data.confidence * 100)}%</span>
                  )}
                </div>
                {data.description && <p className="crawl-desc">{data.description}</p>}
                <a className="crawl-link" href={item.url} target="_blank" rel="noreferrer">
                  查看通知原文 ↗
                </a>
                {item.error && <div className="crawl-error">{item.error}</div>}
              </div>
              <div className="crawl-actions">
                {item.status === 'pending' && (
                  <>
                    <button className="primary-btn small" type="button" onClick={() => openEditor(item)}>
                      审核发布
                    </button>
                    <button className="ghost-btn" type="button" onClick={() => void ignore(item.id)}>
                      忽略
                    </button>
                  </>
                )}
                {item.status === 'approved' && <span className="status-pill published">已发布</span>}
                {item.status === 'ignored' && <span className="status-pill draft">已忽略</span>}
                {item.status === 'not_activity' && <span className="status-pill draft">非活动</span>}
                {item.status === 'failed' && <span className="status-pill draft">失败</span>}
              </div>
            </article>
          )
        })}
      </div>

      {editing && (
        <div className="modal-backdrop" onClick={closeEditor}>
          <div className="modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-head">
              <h2>审核发布</h2>
              <button className="ghost-btn" type="button" onClick={closeEditor}>
                关闭
              </button>
            </div>
            <p className="modal-note">
              来源通知：<a href={editing.url} target="_blank" rel="noreferrer">{editing.url}</a>
              <br />
              确认时间和地点后再发布；发布后智能体才能查到这场活动。
            </p>
            {modalError && <div className="form-error">{modalError}</div>}
            {conflict ? (
              <div className="conflict-box">
                <h3>疑似和已有活动重复</h3>
                <p>{conflict.info.message}</p>
                <p className="muted-2">
                  已有活动：{conflict.info.candidate.title} ·{' '}
                  {conflict.info.candidate.start_at.replace('T', ' ')} · 相似度{' '}
                  {Math.round(conflict.info.candidate.score * 100)}%
                </p>
                <div className="conflict-actions">
                  <button className="primary-btn small" type="button" disabled={busy} onClick={() => void merge()}>
                    合并到已有活动
                  </button>
                  <button
                    className="ghost-btn"
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      const payload = conflict.payload
                      setConflict(null)
                      void publish(payload, true)
                    }}
                  >
                    仍然新建
                  </button>
                  <button className="ghost-btn" type="button" onClick={() => setConflict(null)}>
                    返回修改
                  </button>
                </div>
              </div>
            ) : (
              <ActivityForm
                key={editing.id}
                places={places}
                initial={toActivity(editing)}
                busy={busy}
                onCancel={closeEditor}
                onSubmit={(payload) => void publish(payload)}
              />
            )}
          </div>
        </div>
      )}

      {runsSource && (
        <div className="modal-backdrop" onClick={() => setRunsSource(null)}>
          <div className="modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-head">
              <h2>抓取历史 · {runsSource.name}</h2>
              <button className="ghost-btn" type="button" onClick={() => setRunsSource(null)}>
                关闭
              </button>
            </div>
            <div className="table-card">
              <table>
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>状态</th>
                    <th>列表</th>
                    <th>新增</th>
                    <th>跳过</th>
                    <th>失败</th>
                    <th>说明</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.length === 0 && (
                    <tr>
                      <td colSpan={7} className="table-empty">
                        还没有抓取记录
                      </td>
                    </tr>
                  )}
                  {runs.map((run) => (
                    <tr key={run.id}>
                      <td className="mono">{run.created_at.slice(5, 16).replace('T', ' ')}</td>
                      <td>{run.status}</td>
                      <td>{run.fetched}</td>
                      <td>{run.new_items}</td>
                      <td>{run.skipped}</td>
                      <td>{run.failed}</td>
                      <td>{run.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
