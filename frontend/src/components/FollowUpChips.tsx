interface Props {
  questions: string[]
  onSelect: (q: string) => void
}

export default function FollowUpChips({ questions, onSelect }: Props) {
  if (questions.length === 0) return null
  return (
    <div className="followup-section">
      <p className="followup-label">Follow-up questions</p>
      <div className="followup-chips">
        {questions.map((q, i) => (
          <button key={i} className="followup-chip" onClick={() => onSelect(q)}>
            {q}
          </button>
        ))}
      </div>
    </div>
  )
}
