import type { Step } from '../types'

function formatArgs(args: Record<string, unknown>): string {
  const entries = Object.entries(args ?? {})
  if (!entries.length) return '（无参数）'
  return entries.map(([key, value]) => `${key}=${String(value)}`).join(' · ')
}

function resultText(step: Step): string {
  const result = step.result ?? {}
  if (result.error) return `返回错误：${result.error}${result.hint ? `（${result.hint}）` : ''}`
  if (step.name === 'list_activities') {
    const titles = (result.activities ?? []).map((item: any) => item.title).join('、')
    return `查到 ${result.count ?? 0} 场活动${titles ? `：${titles}` : ''}`
  }
  if (step.name === 'walk_route') {
    const segments = (result.steps ?? []).length
    return `步行 ${result.minutes} 分钟 / ${result.distance_m} 米 · ${segments} 段路`
  }
  if (step.name === 'save_intent') {
    if (result.error) return result.error
    return `已加入「${result.title}」· ${String(result.depart_at ?? '').slice(11, 16)} 出发 · ${String(result.remind_at ?? '').slice(5, 16)} 提醒`
  }
  if (step.name === 'list_my_intents') {
    return `我的行程 ${result.count ?? 0} 条`
  }
  if (step.name === 'cancel_intent') {
    return result.ok ? '已取消该行程和提醒' : result.error
  }
  if (step.name === 'enroll_activity') {
    if (result.error) return result.error
    if (result.status === 'confirmed') {
      return result.remaining === null || result.remaining === undefined
        ? '报名成功（不限名额）'
        : `报名成功 · 剩余 ${result.remaining} 个名额`
    }
    return `名额已满，进入候补第 ${result.position ?? '?'} 位`
  }
  if (step.name === 'cancel_enrollment') {
    return result.ok ? result.message : result.error
  }
  if (step.name === 'list_my_enrollments') {
    return `我的报名 ${result.count ?? 0} 条`
  }
  const text = JSON.stringify(result)
  return text.length > 120 ? `${text.slice(0, 120)}…` : text
}

export default function StepsTimeline({ steps }: { steps: Step[] }) {
  if (!steps || steps.length === 0) return null
  const total = steps.reduce((sum, step) => sum + (step.latency_ms || 0), 0)
  const elapsed = total < 1 ? '<1' : String(total)

  return (
    <details className="steps">
      <summary>
        <span className="steps-dot" />
        ReAct 过程 · {steps.length} 次工具调用 · {elapsed} ms
      </summary>
      <ol className="step-list">
        {steps.map((step, index) => (
          <li key={`${step.name}-${index}`}>
            <div className="step-head">
              <span className={`step-status ${step.ok ? 'ok' : 'fail'}`} />
              <strong>{step.label || step.name}</strong>
              <code>{step.name}</code>
            </div>
            <div className="step-args">{formatArgs(step.arguments)}</div>
            <div className="step-result">{resultText(step)}</div>
          </li>
        ))}
      </ol>
    </details>
  )
}
