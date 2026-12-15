import { ScrollText, Sparkles, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useConfig, useExamMutations, useExams } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Field, Input } from '@/components/ui/form'
import { Badge, EmptyState, PageHeader, Panel, Segmented, Skeleton } from '@/components/ui/misc'
import { relativeDate } from '@/lib/utils'
import { AXIS, GRID, SimpleTooltip } from '../analytics/charts'

type Diff = 'adaptive' | 'easy' | 'medium' | 'hard'
const TYPES = [{ v: 'mcq', l: 'Multiple choice' }, { v: 'tf', l: 'True / false' }, { v: 'short', l: 'Short answer' }] as const

export default function ExamsPage() {
  const { courseId = '' } = useParams()
  const nav = useNavigate()
  const { data: exams, isLoading } = useExams(courseId)
  const { data: cfg } = useConfig()
  const { generate, remove } = useExamMutations(courseId)
  const [count, setCount] = useState(8)
  const [types, setTypes] = useState<string[]>(['mcq', 'tf', 'short'])
  const [difficulty, setDifficulty] = useState<Diff>('adaptive')
  const [limit, setLimit] = useState('')
  const [topic, setTopic] = useState('')
  const toggle = (t: string) => setTypes((x) => (x.includes(t) ? x.filter((y) => y !== t) : [...x, t]))
  const history = (exams ?? []).filter((e) => e.status === 'submitted' && e.max_score).slice().reverse().map((e, i) => ({ n: i + 1, title: e.title, percent: Math.round((100 * (e.score ?? 0)) / (e.max_score ?? 1)), when: e.submitted_at }))

  return (
    <div className="mx-auto max-w-4xl space-y-8 p-4 md:p-8">
      <PageHeader title="Practice exams" description="Generated from your documents. Objective questions are graded automatically; written answers get structured evaluation." />
      <Panel className="p-5">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!types.length) return; generate.mutate({ count, types: types as ('mcq' | 'tf' | 'short')[], difficulty, time_limit_min: limit ? Number(limit) : null, topic: topic || null }, { onSuccess: (x) => nav(x.id) }) }}>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Questions" htmlFor="ec"><Input id="ec" type="number" min={1} max={30} value={count} onChange={(e) => setCount(Number(e.target.value))} /></Field>
            <Field label="Time limit (min)" htmlFor="et" hint="Empty = untimed"><Input id="et" type="number" min={1} max={240} value={limit} onChange={(e) => setLimit(e.target.value)} placeholder="Untimed" /></Field>
            <Field label="Topic (optional)" htmlFor="etp"><Input id="etp" value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="All materials" /></Field>
          </div>
          <div className="flex flex-wrap items-end gap-6">
            <div><p className="mb-1.5 text-xs font-medium text-muted-foreground">Question types</p>
              <div className="flex gap-3">{TYPES.map((t) => <label key={t.v} className="flex items-center gap-1.5 text-[13px]"><input type="checkbox" checked={types.includes(t.v)} onChange={() => toggle(t.v)} className="accent-[var(--primary)]" />{t.l}</label>)}</div></div>
            <div><p className="mb-1.5 text-xs font-medium text-muted-foreground">Difficulty</p>
              <Segmented<Diff> label="Difficulty" value={difficulty} onChange={setDifficulty} options={[{ value: 'adaptive', label: 'Adaptive', hint: 'Per-topic difficulty from your mastery' }, { value: 'easy', label: 'Easy' }, { value: 'medium', label: 'Medium' }, { value: 'hard', label: 'Hard' }]} /></div>
            <Button type="submit" variant="primary" className="ml-auto" loading={generate.isPending} disabled={!types.length}><Sparkles />Generate exam</Button>
          </div>
          <p className="text-xs text-muted-foreground">{cfg?.generative ? 'Questions are written by your configured LLM and schema-validated before use.' : 'Offline mode synthesises questions from sentences in your documents (cloze MCQs, true/false swaps, explain-this prompts). Written answers are graded by key-term coverage.'}</p>
        </form>
      </Panel>

      {history.length > 1 && (
        <section><h2 className="mb-2 text-[13px] font-semibold">Score history</h2>
          <Panel className="p-4"><div className="h-44"><ResponsiveContainer><LineChart data={history} margin={{ left: -20, right: 8, top: 8 }}>
            <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="n" tick={AXIS} axisLine={false} tickLine={false} tickFormatter={(n) => `#${n}`} /><YAxis domain={[0, 100]} tick={AXIS} axisLine={false} tickLine={false} unit="%" />
            <Tooltip content={<SimpleTooltip format={(p) => <><p className="font-medium">{String(p.title)}</p><p className="text-muted-foreground">{p.percent}% · {relativeDate(p.when as string)}</p></>} />} />
            <Line dataKey="percent" stroke="var(--primary)" strokeWidth={2} dot={{ r: 4, fill: 'var(--primary)', stroke: 'var(--surface)', strokeWidth: 2 }} activeDot={{ r: 5 }} />
          </LineChart></ResponsiveContainer></div></Panel></section>
      )}

      <section><h2 className="mb-2 text-[13px] font-semibold">History</h2>
        {isLoading ? <Skeleton className="h-24" /> : !exams?.length ? <EmptyState icon={ScrollText} title="No exams yet" description="Generate your first practice exam above." /> : (
          <Panel><ul className="divide-y divide-border">{exams.map((e) => (
            <li key={e.id} className="flex items-center gap-3 px-4 py-3">
              <Link to={e.id} className="min-w-0 flex-1"><p className="truncate text-[13px] font-medium">{e.title}</p>
                <p className="text-xs text-muted-foreground">{e.question_count} questions · {String(e.config.difficulty)}{e.time_limit_s ? ` · ${Math.round(e.time_limit_s / 60)} min` : ''} · {relativeDate(e.created_at)}</p></Link>
              {e.status === 'submitted' ? <Badge tone={(e.score ?? 0) / (e.max_score ?? 1) >= 0.7 ? 'success' : 'warning'}>{Math.round((100 * (e.score ?? 0)) / (e.max_score ?? 1))}%</Badge> : <Badge tone="primary">{e.status === 'in_progress' ? 'In progress' : 'Not started'}</Badge>}
              <Button size="icon" variant="ghost" aria-label="Delete exam" onClick={() => remove.mutate(e.id)}><Trash2 /></Button>
            </li>))}</ul></Panel>
        )}
      </section>
    </div>
  )
}
