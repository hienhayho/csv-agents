import type { AssistantContent } from './types'

export async function uploadFiles(files: File[]): Promise<string[]> {
  const form = new FormData()
  for (const f of files) form.append('files', f)
  const res = await fetch('/upload', { method: 'POST', body: form, credentials: 'include' })
  if (!res.ok) throw new Error(await res.text())
  const json = await res.json()
  return json.file_paths as string[]
}

export interface ChatHistoryMessage {
  role: 'user' | 'assistant'
  content: string
}

export async function sendQuestion(
  question: string,
  filePaths: string[],
  chatHistory: ChatHistoryMessage[] = [],
): Promise<AssistantContent> {
  const res = await fetch('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ question, file_paths: filePaths, chat_history: chatHistory }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail ?? res.statusText)
  }
  return res.json()
}
