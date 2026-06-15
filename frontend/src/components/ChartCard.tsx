import {
  AreaChart, Area,
  BarChart, Bar,
  LineChart, Line,
  PieChart, Pie, Cell,
  RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
  ScatterChart, Scatter,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts'
import type { ChartSpec } from '@/types'

const PALETTE = ['#4F81E1', '#22C55E', '#F97316', '#A855F7', '#EF4444', '#14B8A6', '#F59E0B', '#EC4899']
const c = (i: number) => PALETTE[i % PALETTE.length]

interface Props { spec: ChartSpec }

export default function ChartCard({ spec }: Props) {
  const { type, title, description, data, dataKeys, normalized } = spec

  const renderChart = () => {
    switch (type) {
      case 'bar': {
        const maxLabelLen = Math.max(...data.map(r => String(r[dataKeys.x] ?? '').length))
        const useHorizontal = data.length > 6 || maxLabelLen > 12

        if (useHorizontal) {
          // Horizontal bar: categories on Y axis, values on X axis
          return (
            <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v: number) => v >= 1e6 ? `${(v/1e6).toFixed(1)}M` : v >= 1e3 ? `${(v/1e3).toFixed(0)}K` : String(v)} />
              <YAxis type="category" dataKey={dataKeys.x} tick={{ fontSize: 11 }} width={140} />
              <Tooltip />
              {dataKeys.y.length > 1 && <Legend />}
              {dataKeys.y.map((key, si) =>
                dataKeys.y.length === 1 ? (
                  <Bar key={key} dataKey={key} radius={[0, 4, 4, 0]}>
                    {data.map((_, i) => <Cell key={i} fill={c(i)} />)}
                  </Bar>
                ) : (
                  <Bar key={key} dataKey={key} fill={c(si)} radius={[0, 4, 4, 0]} />
                )
              )}
            </BarChart>
          )
        }

        // Vertical bar: few categories with short labels
        return (
          <BarChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey={dataKeys.x} tick={{ fontSize: 11 }} interval={0} angle={-15} textAnchor="end" height={60} />
            <YAxis tick={{ fontSize: 12 }} />
            <Tooltip />
            <Legend />
            {dataKeys.y.map((key, si) =>
              dataKeys.y.length === 1 ? (
                <Bar key={key} dataKey={key} radius={[4, 4, 0, 0]}>
                  {data.map((_, i) => <Cell key={i} fill={c(i)} />)}
                </Bar>
              ) : (
                <Bar key={key} dataKey={key} fill={c(si)} radius={[4, 4, 0, 0]} />
              )
            )}
          </BarChart>
        )
      }

      case 'line':
        return (
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey={dataKeys.x} tick={{ fontSize: 12 }} />
            <YAxis tick={{ fontSize: 12 }} />
            <Tooltip />
            <Legend />
            {dataKeys.y.map((key, i) => (
              <Line key={key} dataKey={key} stroke={c(i)} strokeWidth={2} dot={{ r: 4 }} />
            ))}
          </LineChart>
        )

      case 'area':
        return (
          <AreaChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey={dataKeys.x} tick={{ fontSize: 12 }} />
            <YAxis tick={{ fontSize: 12 }} />
            <Tooltip />
            <Legend />
            {dataKeys.y.map((key, i) => (
              <Area key={key} dataKey={key} stroke={c(i)} fill={c(i)} fillOpacity={0.2} strokeWidth={2} />
            ))}
          </AreaChart>
        )

      case 'pie':
        return (
          <PieChart>
            <Pie
              data={data}
              dataKey={dataKeys.y[0]}
              nameKey={dataKeys.x}
              cx="50%"
              cy="50%"
              outerRadius={110}
              label={({ name, percent }: { name?: string | number; percent?: number }) => `${String(name ?? '').slice(0, 16)} ${((percent ?? 0) * 100).toFixed(0)}%`}
              labelLine={false}
            >
              {data.map((_, i) => <Cell key={i} fill={c(i)} />)}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        )

      case 'scatter':
        return (
          <ScatterChart>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey={dataKeys.x} tick={{ fontSize: 12 }} name={dataKeys.x} />
            <YAxis dataKey={dataKeys.y[0]} tick={{ fontSize: 12 }} name={dataKeys.y[0]} />
            <Tooltip cursor={{ strokeDasharray: '3 3' }} />
            <Scatter data={data} fill={c(0)} />
          </ScatterChart>
        )

      case 'radar':
        return (
          <RadarChart cx="50%" cy="50%" outerRadius={110} data={data}>
            <PolarGrid />
            <PolarAngleAxis dataKey={dataKeys.x} tick={{ fontSize: 11 }} />
            <PolarRadiusAxis tick={{ fontSize: 10 }} domain={normalized ? [0, 100] : undefined} tickFormatter={normalized ? (v: number) => `${v}%` : undefined} />
            <Tooltip />
            <Legend />
            {dataKeys.y.map((key, i) => (
              <Radar key={key} name={key} dataKey={key} stroke={c(i)} fill={c(i)} fillOpacity={0.25} />
            ))}
          </RadarChart>
        )
    }
  }

  const maxLabelLen = Math.max(...data.map(r => String(r[dataKeys.x] ?? '').length))
  const useHorizontal = type === 'bar' && (data.length > 6 || maxLabelLen > 12)
  const chartHeight = useHorizontal ? Math.max(300, data.length * 32 + 60) : 300

  return (
    <div className="chart-card">
      <div className="chart-card-header">
        <span className="chart-type-badge">{type} chart</span>
        <h3 className="chart-title">{title}</h3>
        <p className="chart-description">{description}</p>
      </div>
      <ResponsiveContainer width="100%" height={chartHeight}>
        {renderChart()!}
      </ResponsiveContainer>
    </div>
  )
}
