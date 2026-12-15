import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useAnalytics } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { ErrorState, PageHeader, Panel, Skeleton, Stat } from '@/components/ui/misc'
import { pct, STATUS_LABEL } from '@/lib/utils'
import { ActivityTooltip, AXIS, GRID, SimpleTooltip, STATUS_COLOR } from './charts'

export default function AnalyticsPage() {
  const { courseId = '' } = useParams()
  const { data, isLoading, error, refetch } = useAnalytics(courseId)
  const [table, setTable] = useState(false)
  if (error) return <div className="p-8"><ErrorState error={error} retry={refetch} /></div>
  if (isLoading || !data) return <div className="mx-auto max-w-5xl space-y-4 p-8"><Skeleton className="h-24" /><Skeleton className="h-64" /></div>
  const topics = data.topics.filter((t) => t.status !== 'unassessed').map((t) => ({ ...t, percent: Math.round(t.mastery * 100) }))
  const exams = data.exam_history.map((e, i) => ({ ...e, n: i + 1 })) as (Record<string, number | string> & { n: number })[]
  const fc = data.flashcards
  const lastTwo = exams.slice(-2)
  const delta = lastTwo.length === 2 ? Number(lastTwo[1].percent) - Number(lastTwo[0].percent) : null
  return (
    <div className="mx-auto max-w-5xl space-y-8 p-4 md:p-8">
      <PageHeader title="Analytics" description="Progress across mastery, assessments, flashcard retention and study activity." />
      <Panel className="grid grid-cols-2 gap-6 p-5 md:grid-cols-4">
        <Stat label="Average mastery" value={pct(data.stats?.avg_mastery)} sub={`${data.stats?.topics_assessed}/${data.stats?.topics} topics assessed`} />
        <Stat label="Latest exam" value={exams.length ? `${exams[exams.length - 1].percent}%` : '—'} sub={delta == null ? `${exams.length} attempt${exams.length === 1 ? '' : 's'}` : `${delta >= 0 ? '+' : ''}${delta.toFixed(0)} pts vs previous`} tone={delta == null ? undefined : delta >= 0 ? 'success' : 'danger'} />
        <Stat label="Flashcard retention" value={pct(fc.retention)} sub={`${fc.reviews_total} reviews`} />
        <Stat label="Cards due" value={fc.due} sub={`${fc.total} cards`} />
      </Panel>

      <section>
        <div className="mb-2 flex items-center justify-between"><h2 className="text-[13px] font-semibold">Topic mastery</h2><Button size="sm" variant="ghost" onClick={() => setTable(!table)}>{table ? 'Show chart' : 'View as table'}</Button></div>
        <Panel className="p-4">
          {topics.length === 0 ? <p className="py-10 text-center text-[13px] text-muted-foreground">No assessed topics yet. Take a practice exam or review flashcards.</p> : table ? (
            <table className="w-full text-[13px]"><thead><tr className="text-left text-xs text-muted-foreground"><th className="pb-2">Topic</th><th>Mastery</th><th>Status</th><th>Evidence</th></tr></thead><tbody>{topics.map((t) => <tr key={t.concept_id} className="border-t border-border"><td className="py-1.5">{t.name}</td><td className="tabular-nums">{t.percent}%</td><td>{STATUS_LABEL[t.status]}</td><td className="tabular-nums">{t.n_events}</td></tr>)}</tbody></table>
          ) : (
            <div style={{ height: Math.max(160, topics.length * 28 + 30) }}><ResponsiveContainer><BarChart data={topics} layout="vertical" margin={{ left: 8, right: 16, top: 0, bottom: 0 }}>
              <CartesianGrid stroke={GRID} horizontal={false} /><XAxis type="number" domain={[0, 100]} tick={AXIS} axisLine={false} tickLine={false} unit="%" /><YAxis type="category" dataKey="name" width={150} tick={AXIS} axisLine={false} tickLine={false} />
              <Tooltip cursor={{ fill: 'var(--muted)' }} content={<SimpleTooltip format={(p) => <><p className="font-medium">{String(p.name)}</p><p className="text-muted-foreground">{p.percent}% · {STATUS_LABEL[p.status as string]} · {p.n_events} events</p></>} />} />
              <Bar dataKey="percent" radius={[0, 4, 4, 0]} maxBarSize={14}>{topics.map((t) => <Cell key={t.concept_id} fill={STATUS_COLOR[t.status]} />)}</Bar>
            </BarChart></ResponsiveContainer></div>
          )}
          <p className="mt-2 text-[11px] text-muted-foreground">Bar colour shows status: weak &lt; 60%, developing 60–80%, strong ≥ 80%.</p>
        </Panel>
      </section>

      <div className="grid gap-6 md:grid-cols-2">
        <section><h2 className="mb-2 text-[13px] font-semibold">Assessment performance</h2>
          <Panel className="p-4">{exams.length < 1 ? <p className="py-10 text-center text-[13px] text-muted-foreground">No submitted exams yet</p> : (
            <div className="h-52"><ResponsiveContainer><LineChart data={exams} margin={{ left: -20, right: 8, top: 8 }}><CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="n" tick={AXIS} axisLine={false} tickLine={false} tickFormatter={(n) => `#${n}`} /><YAxis domain={[0, 100]} tick={AXIS} axisLine={false} tickLine={false} unit="%" />
              <Tooltip content={<SimpleTooltip format={(p) => <><p className="font-medium">{String(p.title)}</p><p className="text-muted-foreground">{p.percent}% ({p.score}/{p.max_score}) · {String(p.difficulty)}</p></>} />} />
              <Line dataKey="percent" stroke="var(--primary)" strokeWidth={2} dot={{ r: 4, fill: 'var(--primary)', stroke: 'var(--surface)', strokeWidth: 2 }} /></LineChart></ResponsiveContainer></div>)}</Panel></section>
        <section><h2 className="mb-2 text-[13px] font-semibold">Study activity, last 30 days</h2>
          <Panel className="p-4"><div className="h-52"><ResponsiveContainer><AreaChart data={data.activity} margin={{ left: -20, right: 8, top: 8 }}><CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="date" tick={AXIS} axisLine={false} tickLine={false} tickFormatter={(d) => d.slice(5)} interval={6} /><YAxis tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
            <Tooltip content={<ActivityTooltip />} /><Area type="monotone" dataKey="total" stroke="var(--primary)" strokeWidth={2} fill="var(--primary)" fillOpacity={0.12} /></AreaChart></ResponsiveContainer></div></Panel></section>
      </div>

      <section><h2 className="mb-2 text-[13px] font-semibold">Recommendations</h2>
        <Panel className="divide-y divide-border">{data.recommendations.length === 0 ? <p className="p-4 text-[13px] text-muted-foreground">You are on track. Nothing urgent.</p> : data.recommendations.map((r, i) => <div key={i} className="px-4 py-3"><p className="text-[13px] font-medium">{r.title}</p><p className="text-xs text-muted-foreground">{r.reason}</p></div>)}</Panel></section>
    </div>
  )
}
