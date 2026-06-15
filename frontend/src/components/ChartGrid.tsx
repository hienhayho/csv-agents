import type { ChartSpec } from '@/types'
import ChartCard from '@/components/ChartCard'

interface Props { charts: ChartSpec[] }

export default function ChartGrid({ charts }: Props) {
  if (charts.length === 0) return null
  return (
    <div className="chart-section">
      <p className="chart-section-label">RECOMMENDED VISUALIZATIONS</p>
      <div className="chart-grid">
        {charts.map((spec, i) => (
          <ChartCard key={i} spec={spec} />
        ))}
      </div>
    </div>
  )
}
