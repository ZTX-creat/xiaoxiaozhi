import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Activity, Place } from '../types'

export interface ActivityPayload {
  title: string
  organizer: string
  description: string
  start_at: string
  end_at: string | null
  location_id: string
  location_name: string
  status: 'published' | 'draft' | 'expired'
  is_demo: boolean
  source_url: string
  enroll_enabled: boolean
  capacity: number | null
  enroll_deadline: string | null
}

function toInputValue(iso: string | null | undefined): string {
  if (!iso) return ''
  return iso.slice(0, 16)
}

export default function ActivityForm({
  places,
  initial,
  busy,
  onCancel,
  onSubmit,
}: {
  places: Place[]
  initial: Activity | null
  busy: boolean
  onCancel: () => void
  onSubmit: (payload: ActivityPayload) => void
}) {
  const [title, setTitle] = useState(initial?.title ?? '')
  const [organizer, setOrganizer] = useState(initial?.organizer ?? '')
  const [description, setDescription] = useState(initial?.description ?? '')
  const [startAt, setStartAt] = useState(toInputValue(initial?.start_at) || '')
  const [endAt, setEndAt] = useState(toInputValue(initial?.end_at))
  const [locationId, setLocationId] = useState(initial?.location_id ?? '')
  const [locationName, setLocationName] = useState(initial?.location_name ?? '')
  const [status, setStatus] = useState<'published' | 'draft' | 'expired'>(initial?.status ?? 'published')
  const [isDemo, setIsDemo] = useState(initial?.is_demo ?? false)
  const [sourceUrl, setSourceUrl] = useState(initial?.source_url ?? '')
  const [enrollEnabled, setEnrollEnabled] = useState(initial?.enroll_enabled ?? false)
  const [capacity, setCapacity] = useState(initial?.capacity != null ? String(initial.capacity) : '')
  const [enrollDeadline, setEnrollDeadline] = useState(toInputValue(initial?.enroll_deadline))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    onSubmit({
      title: title.trim(),
      organizer: organizer.trim(),
      description: description.trim(),
      start_at: startAt,
      end_at: endAt || null,
      location_id: locationId,
      location_name: locationName.trim(),
      status,
      is_demo: isDemo,
      source_url: sourceUrl.trim(),
      enroll_enabled: enrollEnabled,
      capacity: enrollEnabled && capacity.trim() !== '' ? Number(capacity) : null,
      enroll_deadline: enrollEnabled && enrollDeadline ? enrollDeadline : null,
    })
  }

  return (
    <form className="form activity-form" onSubmit={submit}>
      <div className="form-row">
        <label>
          活动名称
          <input value={title} onChange={(event) => setTitle(event.target.value)} required placeholder="例如：教职工读书分享会" />
        </label>
        <label>
          主办方
          <input value={organizer} onChange={(event) => setOrganizer(event.target.value)} placeholder="例如：校工会" />
        </label>
      </div>

      <div className="form-row">
        <label>
          开始时间
          <input
            type="datetime-local"
            value={startAt}
            onChange={(event) => setStartAt(event.target.value)}
            required
          />
        </label>
        <label>
          结束时间
          <input type="datetime-local" value={endAt} onChange={(event) => setEndAt(event.target.value)} />
        </label>
      </div>

      <div className="form-row">
        <label>
          校园地点
          <select
            value={locationId}
            onChange={(event) => {
              const next = event.target.value
              setLocationId(next)
              const place = places.find((item) => item.id === next)
              if (place) setLocationName(place.name)
            }}
          >
            <option value="">未指定</option>
            {places.map((place) => (
              <option key={place.id} value={place.id}>
                {place.name}（{place.zone}）
              </option>
            ))}
          </select>
        </label>
        <label>
          地点说明
          <input
            value={locationName}
            onChange={(event) => setLocationName(event.target.value)}
            placeholder="例如：图书馆报告厅"
          />
        </label>
      </div>

      <label>
        活动介绍
        <textarea
          rows={3}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          placeholder="面向谁、需要报名吗、有什么看点"
        />
      </label>

      <div className="form-row">
        <label>
          状态
          <select
            value={status}
            onChange={(event) => setStatus(event.target.value as 'published' | 'draft' | 'expired')}
          >
            <option value="published">已发布</option>
            <option value="draft">草稿</option>
            <option value="expired">已结束（归档）</option>
          </select>
        </label>
        <label>
          来源链接
          <input value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} placeholder="选填，通知原文地址" />
        </label>
      </div>

      <div className="enroll-box">
        <label className="checkbox-line">
          <input
            type="checkbox"
            checked={enrollEnabled}
            onChange={(event) => setEnrollEnabled(event.target.checked)}
          />
          开放系统内报名（名额与截止时间只在本系统内有效）
        </label>
        {enrollEnabled && (
          <div className="form-row">
            <label>
              名额
              <input
                type="number"
                min={0}
                value={capacity}
                onChange={(event) => setCapacity(event.target.value)}
                placeholder="留空表示不限"
              />
            </label>
            <label>
              报名截止
              <input
                type="datetime-local"
                value={enrollDeadline}
                onChange={(event) => setEnrollDeadline(event.target.value)}
              />
            </label>
          </div>
        )}
      </div>

      <label className="checkbox-line">
        <input type="checkbox" checked={isDemo} onChange={(event) => setIsDemo(event.target.checked)} />
        这是演示数据（不对应真实通知）
      </label>

      <div className="form-actions">
        <button type="button" className="ghost-btn" onClick={onCancel}>
          取消
        </button>
        <button type="submit" className="primary-btn" disabled={busy}>
          {busy ? '保存中…' : initial ? '保存修改' : '创建活动'}
        </button>
      </div>
    </form>
  )
}
