import { useState } from 'react'
import type { ReactNode } from 'react'
import type { Message } from '../types'
import CampusMap from './CampusMap'
import ChoiceCards from './ChoiceCards'
import StepsTimeline from './StepsTimeline'

function RichText({ text }: { text: string }) {
  return (
    <div className="answer-text">
      {text.split('\n').map((line, lineIndex) => (
        <p key={lineIndex}>
          {line
            ? line.split(/(\*\*[^*]+\*\*)/g).map((part, partIndex) =>
                part.startsWith('**') && part.endsWith('**') ? (
                  <strong key={partIndex}>{part.slice(2, -2)}</strong>
                ) : (
                  <span key={partIndex}>{part}</span>
                ),
              )
            : '\u00A0'}
        </p>
      ))}
    </div>
  )
}

function clockText(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

export default function MessageBubble({
  message,
  onChoose,
}: {
  message: Message
  onChoose: (text: string) => void
}) {
  const isUser = message.role === 'user'
  const steps = message.payload?.steps ?? []
  const choices = message.payload?.choices ?? []
  const [mapOpen, setMapOpen] = useState(false)
  const routeStep = steps.find(
    (step) =>
      step.name === 'walk_route' &&
      Array.isArray(step.result?.map_points) &&
      step.result.map_points.length > 1,
  )
  const tags: ReactNode[] = []
  if (message.payload?.fallback) {
    tags.push(
      <span className="tag warn" key="fallback">
        本地兜底
      </span>,
    )
  }
  if (!isUser && message.payload?.model && !message.payload?.fallback) {
    tags.push(
      <span className="tag subtle" key="model">
        {message.payload.model}
      </span>,
    )
  }

  return (
    <div className={`msg ${isUser ? 'msg-user' : 'msg-assistant'}`}>
      {!isUser && <div className="avatar">智</div>}
      <div className="msg-body">
        <div className="msg-head">
          <span className="msg-name">{isUser ? '我' : '校小智'}</span>
          <span className="msg-time">{clockText(message.created_at)}</span>
          {tags}
        </div>
        <div className="bubble">
          {isUser ? (
            <p className="plain">{message.content}</p>
          ) : (
            <>
              <RichText text={message.content} />
              <StepsTimeline steps={steps} />
              {routeStep && (
                <button className="map-link" type="button" onClick={() => setMapOpen(true)}>
                  🗺 在示意图上查看这条路线
                </button>
              )}
              <ChoiceCards choices={choices} onChoose={onChoose} />
              {mapOpen && routeStep && (
                <div className="modal-backdrop" onClick={() => setMapOpen(false)}>
                  <div className="modal map-modal" onClick={(event) => event.stopPropagation()}>
                    <div className="modal-head">
                      <h2>
                        {routeStep.result.origin?.name} → {routeStep.result.destination?.name}
                      </h2>
                      <button className="ghost-btn" type="button" onClick={() => setMapOpen(false)}>
                        关闭
                      </button>
                    </div>
                    <p className="map-note">
                      步行约 {routeStep.result.minutes} 分钟、{routeStep.result.distance_m} 米。校园示意图估算，不是实时导航。
                      <span className="map-legend">🟢 起点 · 🔴 终点 · 蓝线为建议步行路线</span>
                    </p>
                    <CampusMap points={routeStep.result.map_points} />
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
