import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { AssistantContent } from '@/types'
import ChartGrid from '@/components/ChartGrid'
import FollowUpChips from '@/components/FollowUpChips'

interface Props {
  content: AssistantContent
  onFollowUp: (q: string) => void
}

export default function AssistantMessage({ content, onFollowUp }: Props) {
  return (
    <div className="assistant-message">
      <div className="answer-text">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content.answer}</ReactMarkdown>
      </div>
      {content.sql && (
        <details className="sql-details">
          <summary>SQL</summary>
          <pre className="sql-block">{content.sql}</pre>
        </details>
      )}
      <ChartGrid charts={content.charts} />
      <FollowUpChips questions={content.follow_up_questions} onSelect={onFollowUp} />
    </div>
  )
}
