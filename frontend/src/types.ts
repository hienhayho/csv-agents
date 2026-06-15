export interface ChartDataKeys {
  x: string
  y: string[]
}

export interface ChartSpec {
  type: 'bar' | 'line' | 'pie' | 'area' | 'scatter' | 'radar'
  title: string
  description: string
  data: Array<Record<string, string | number>>
  dataKeys: ChartDataKeys
  normalized?: boolean
}

export interface AssistantContent {
  answer: string
  charts: ChartSpec[]
  follow_up_questions: string[]
  sql: string
}

export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string | AssistantContent
  timestamp: number
}
