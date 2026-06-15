import { useState, useRef, useEffect } from 'react'

interface Props {
  onSend: (q: string) => void
  disabled: boolean
  initialValue?: string
}

export default function ChatInput({ onSend, disabled, initialValue }: Props) {
  const [value, setValue] = useState(initialValue ?? '')
  const ref = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (initialValue) { setValue(initialValue); ref.current?.focus() }
  }, [initialValue])

  function submit() {
    const q = value.trim()
    if (!q || disabled) return
    onSend(q)
    setValue('')
  }

  return (
    <div className="chat-input-row">
      <textarea
        ref={ref}
        className="chat-input"
        rows={2}
        placeholder="Ask a question about your data…"
        value={value}
        onChange={e => setValue(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() } }}
        disabled={disabled}
      />
      <button className="send-btn" onClick={submit} disabled={disabled || !value.trim()}>
        {disabled ? '…' : '↑'}
      </button>
    </div>
  )
}
