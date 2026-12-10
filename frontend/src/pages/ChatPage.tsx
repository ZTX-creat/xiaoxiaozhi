import { useCallback, useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import MessageBubble from '../components/MessageBubble'
import type { Message, Session, TurnResponse } from '../types'

const SUGGESTIONS = [
  { title: '今天工会有什么活动？', hint: '查活动日历，多场时让你选' },
  { title: '从 A3 到图书馆怎么走？', hint: '直接算步行路线' },
  { title: '明天有什么讲座？', hint: '按日期筛选活动' },
]

interface SessionDetail {
  session: Session
  messages: Message[]
}

export default function ChatPage() {
  const { user } = useAuth()
  const [sessions, setSessions] = useState<Session[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [railOpen, setRailOpen] = useState(false)
  const [model, setModel] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const tempId = useRef(-1)

  const refreshSessions = useCallback(async () => {
    const list = await api.get<Session[]>('/chat/sessions')
    setSessions(list)
  }, [])

  const openSession = useCallback(async (id: number) => {
    setLoading(true)
    setError('')
    setRailOpen(false)
    try {
      const detail = await api.get<SessionDetail>(`/chat/sessions/${id}`)
      setActiveId(id)
      setMessages(
        detail.messages.filter((item) => item.role !== 'tool' && !item.payload?.tool_calls),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : '会话加载失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const [list, config] = await Promise.all([
          api.get<Session[]>('/chat/sessions'),
          api.get<{ model: string }>('/config').catch(() => ({ model: '' })),
        ])
        if (cancelled) return
        setSessions(list)
        setModel(config.model)
        if (list.length > 0) await openSession(list[0].id)
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : '初始化失败')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [openSession])

  useEffect(() => {
    const list = listRef.current
    if (list) list.scrollTop = list.scrollHeight
  }, [messages, sending])

  const newChat = () => {
    setActiveId(null)
    setMessages([])
    setInput('')
    setError('')
    setRailOpen(false)
  }

  const send = async (text: string) => {
    const content = text.trim()
    if (!content || sending) return
    setError('')
    setInput('')
    setSending(true)
    const stamp = new Date().toISOString()
    setMessages((prev) => [
      ...prev,
      { id: tempId.current--, role: 'user', content, payload: null, created_at: stamp },
    ])

    try {
      let sessionId = activeId
      if (!sessionId) {
        const created = await api.post<Session>('/chat/sessions')
        sessionId = created.id
        setActiveId(sessionId)
      }
      const data = await api.post<TurnResponse>(`/chat/sessions/${sessionId}/turns`, { message: content })
      setMessages((prev) => [
        ...prev,
        {
          id: tempId.current--,
          role: 'assistant',
          content: data.answer,
          payload: {
            steps: data.steps,
            choices: data.choices,
            fallback: data.fallback,
            model: data.model,
          },
          created_at: new Date().toISOString(),
        },
      ])
      await refreshSessions()
    } catch (err) {
      setError(err instanceof Error ? err.message : '发送失败，请稍后再试')
    } finally {
      setSending(false)
    }
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void send(input)
    }
  }

  const removeSession = async (id: number, event: { stopPropagation: () => void }) => {
    event.stopPropagation()
    if (!window.confirm('删除这条对话记录？')) return
    await api.del(`/chat/sessions/${id}`)
    const list = await api.get<Session[]>('/chat/sessions')
    setSessions(list)
    if (activeId === id) newChat()
  }

  return (
    <div className={`chat-page ${railOpen ? 'rail-open' : ''}`}>
      <aside className="session-rail">
        <button className="new-chat" type="button" onClick={newChat}>
          <span>＋</span> 新对话
        </button>
        <div className="rail-label">最近对话</div>
        <div className="session-list">
          {sessions.length === 0 && <p className="rail-empty">还没有对话，问一句试试。</p>}
          {sessions.map((session) => (
            <button
              key={session.id}
              type="button"
              className={`session-item ${activeId === session.id ? 'active' : ''}`}
              onClick={() => void openSession(session.id)}
            >
              <span className="session-title">{session.title}</span>
              <span
                className="session-del"
                role="button"
                tabIndex={0}
                onClick={(event) => void removeSession(session.id, event)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') void removeSession(session.id, event)
                }}
              >
                ×
              </span>
            </button>
          ))}
        </div>
        <div className="rail-foot">
          <strong>ReAct 智能体</strong>
          <small>模型自己决定调用哪个工具，再根据结果决定下一步。</small>
        </div>
      </aside>

      <section className="chat-main">
        <header className="chat-head">
          <button className="rail-toggle" type="button" onClick={() => setRailOpen((open) => !open)}>
            历史
          </button>
          <div>
            <h2>和校小智聊聊</h2>
            <p>问活动、问路线，它会先查工具再回答</p>
          </div>
          {model && <span className="model-pill">{model}</span>}
        </header>

        <div className="messages" ref={listRef}>
          {loading ? (
            <div className="msg-loading">正在加载对话…</div>
          ) : messages.length === 0 ? (
            <div className="welcome">
              <h1>
                你好，{user?.display_name || user?.username}
                <span className="wave">👋</span>
              </h1>
              <p>今天想去哪儿？可以这样问我：</p>
              <div className="suggestion-grid">
                {SUGGESTIONS.map((item) => (
                  <button key={item.title} type="button" onClick={() => void send(item.title)}>
                    <strong>{item.title}</strong>
                    <span>{item.hint}</span>
                  </button>
                ))}
              </div>
              <p className="welcome-note">
                示例：问"今天工会有啥活动"，校小智会先查日历；有多场时让你选一场，再调用校园路线算步行时间。
                也可以说"这场我要去，我在 A3，提前 30 分钟提醒我"，它会算好出发时间并设提醒。
              </p>
            </div>
          ) : (
            messages.map((message) => (
              <MessageBubble key={message.id} message={message} onChoose={(text) => void send(text)} />
            ))
          )}

          {sending && (
            <div className="msg msg-assistant">
              <div className="avatar">智</div>
              <div className="msg-body">
                <div className="msg-head">
                  <span className="msg-name">校小智</span>
                </div>
                <div className="bubble typing">
                  <span className="dot" />
                  <span className="dot" />
                  <span className="dot" />
                  <span className="typing-text">正在判断要查什么、调用工具…</span>
                </div>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {error && <div className="chat-error">{error}</div>}

        <form
          className="composer"
          onSubmit={(event) => {
            event.preventDefault()
            void send(input)
          }}
        >
          <textarea
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={onKeyDown}
            placeholder="今天工会有啥活动？"
            rows={1}
          />
          <button className="primary-btn" type="submit" disabled={sending || !input.trim()}>
            {sending ? '思考中…' : '发送'}
          </button>
        </form>
        <div className="composer-hint">Enter 发送 · Shift + Enter 换行 · 回答基于校园数据与示意路网估算</div>
      </section>
    </div>
  )
}
