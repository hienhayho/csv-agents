import { useEffect, useRef } from 'react'
import type { Message } from '@/types'
import AssistantMessage from '@/components/AssistantMessage'

interface Props {
  messages: Message[]
  onFollowUp: (q: string) => void
}

export default function MessageList({ messages, onFollowUp }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  return (
    <div className="message-list">
      {messages.map(msg => (
        <div key={msg.id} className={`message-row ${msg.role}`}>
          {msg.role === 'user' ? (
            <div className="user-bubble">{msg.content as string}</div>
          ) : typeof msg.content === 'string' ? (
            <div className="assistant-bubble error">{msg.content}</div>
          ) : (
            <AssistantMessage content={msg.content} onFollowUp={onFollowUp} />
          )}
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  )
}
