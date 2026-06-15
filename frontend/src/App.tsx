import { useState } from 'react'
import { sendQuestion } from '@/api'
import type { ChatHistoryMessage } from '@/api'
import type { Message } from '@/types'
import FileUploadZone from '@/components/FileUploadZone'
import MessageList from '@/components/MessageList'
import ChatInput from '@/components/ChatInput'

export default function App() {
  const [filePaths, setFilePaths] = useState<string[]>([])
  const [messages, setMessages] = useState<Message[]>([])
  const [loading, setLoading] = useState(false)
  const [pendingQuestion, setPendingQuestion] = useState<string | undefined>()

  function addMessage(msg: Omit<Message, 'id' | 'timestamp'>): Message {
    const full: Message = { ...msg, id: crypto.randomUUID(), timestamp: Date.now() }
    setMessages(prev => [...prev, full])
    return full
  }

  async function handleSend(question: string) {
    if (!filePaths.length) {
      addMessage({ role: 'assistant', content: 'Upload at least one CSV file first.' })
      return
    }
    // Snapshot user messages before adding the new one
    const history: ChatHistoryMessage[] = messages
      .filter(m => m.role === 'user')
      .map(m => ({ role: 'user', content: m.content as string }))

    addMessage({ role: 'user', content: question })
    setLoading(true)
    setPendingQuestion(undefined)
    try {
      const result = await sendQuestion(question, filePaths, history)
      addMessage({ role: 'assistant', content: result })
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e)
      addMessage({ role: 'assistant', content: `Error: ${msg}` })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <span className="app-title">CSV Agent</span>
        <FileUploadZone
          onUploaded={paths => { setFilePaths(paths); setMessages([]) }}
          uploadedCount={filePaths.length}
        />
      </header>

      <main className="app-main">
        {messages.length === 0 && !loading && (
          <div className="empty-state">
            Upload CSV files then ask a question about your data.
          </div>
        )}
        <MessageList messages={messages} onFollowUp={q => setPendingQuestion(q)} />
        {loading && <div className="loading-indicator">Analyzing…</div>}
      </main>

      <footer className="app-footer">
        <ChatInput onSend={handleSend} disabled={loading} initialValue={pendingQuestion} />
      </footer>
    </div>
  )
}
