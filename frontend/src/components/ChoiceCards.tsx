import type { Choice } from '../types'

function timeText(iso: string): string {
  const match = iso?.match(/T(\d{2}:\d{2})/)
  return match ? match[1] : iso
}

export default function ChoiceCards({
  choices,
  onChoose,
}: {
  choices: Choice[]
  onChoose: (text: string) => void
}) {
  if (!choices || choices.length === 0) return null

  return (
    <div className="choice-wrap">
      <div className="choice-title">选一场，我接着帮你算怎么走：</div>
      <div className="choice-list">
        {choices.map((choice) => (
          <button
            key={choice.id}
            className="choice-card"
            type="button"
            onClick={() => onChoose(`第${choice.index}场`)}
          >
            <span className="choice-index">{choice.index}</span>
            <span className="choice-body">
              <strong>{choice.title}</strong>
              <span>
                {timeText(choice.start_at)} · {choice.location_name}
                {choice.organizer ? ` · ${choice.organizer}` : ''}
              </span>
            </span>
            <span className="choice-go">选这场</span>
          </button>
        ))}
      </div>
    </div>
  )
}
