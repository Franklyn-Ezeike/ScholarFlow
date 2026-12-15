import { CalendarDays, Check, Layers, ScrollText, SkipForward, Trash2, BookOpen, RotateCcw } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { S } from '@/api/client'
import { useCourse, usePlan, usePlanMutations } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Field, Input, Select } from '@/components/ui/form'
import { Badge, EmptyState, PageHeader, Panel, Progress, Skeleton } from '@/components/ui/misc'
import { cn } from '@/lib/utils'

const ICON: Record<string, React.ReactNode> = { learn: <BookOpen />, review: <RotateCcw />, flashcards: <Layers />, practice: <ScrollText />, mock_exam: <ScrollText /> }
const LINK: Record<string, string> = { flashcards: '../flashcards', practice: '../exams', mock_exam: '../exams', learn: '../tutor', review: '../tutor' }
const iso = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)

export default function PlannerPage() {
  const { courseId = '' } = useParams()
  const { data: course } = useCourse(courseId)
  const { data: plan, isLoading } = usePlan(courseId)
  const { create, remove, setStatus } = usePlanMutations(courseId)
  const tomorrow = iso(new Date(Date.now() + 86400000))
  const [date, setDate] = useState('')
  const [mins, setMins] = useState(60)
  const [slen, setSlen] = useState(30)
  const examDate = date || course?.exam_date || ''
  const today = iso(new Date())

  const groups = useMemo(() => {
    const m = new Map<string, S['SessionOut'][]>()
    plan?.sessions.forEach((s) => m.set(s.scheduled_for, [...(m.get(s.scheduled_for) ?? []), s]))
    return [...m.entries()]
  }, [plan])
  const done = plan?.sessions.filter((s) => s.status === 'done').length ?? 0
  const total = plan?.sessions.length ?? 0

  return (
    <div className="mx-auto max-w-3xl space-y-8 p-4 md:p-8">
      <PageHeader title="Study planner" description="Sessions are scheduled from your exam date, daily time budget, topic mastery and due cards. Weak and high-importance topics get more time, interleaved rather than blocked." />
      <Panel className="p-5">
        <form className="grid gap-4 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); create.mutate({ exam_date: examDate, minutes_per_day: mins, session_minutes: slen }) }}>
          <Field label="Exam date" htmlFor="pd"><Input id="pd" type="date" required min={tomorrow} value={examDate} onChange={(e) => setDate(e.target.value)} /></Field>
          <Field label="Minutes per day" htmlFor="pm"><Input id="pm" type="number" min={10} max={600} step={5} value={mins} onChange={(e) => setMins(Number(e.target.value))} /></Field>
          <Field label="Session length" htmlFor="ps"><Select id="ps" value={slen} onChange={(e) => setSlen(Number(e.target.value))}>{[15, 25, 30, 45, 60].map((m) => <option key={m} value={m}>{m} min</option>)}</Select></Field>
          <div className="flex items-end"><Button type="submit" variant="primary" className="w-full" loading={create.isPending}>{plan ? 'Regenerate plan' : 'Create plan'}</Button></div>
        </form>
      </Panel>

      {isLoading ? <Skeleton className="h-48" /> : !plan ? <EmptyState icon={CalendarDays} title="No study plan yet" description="Set your exam date and how much time you have each day." /> : (
        <section>
          <div className="mb-3 flex items-center gap-3">
            <div className="flex-1"><div className="mb-1 flex justify-between text-xs text-muted-foreground"><span>{done} of {total} sessions done</span><span>exam {new Date(plan.exam_date + 'T00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</span></div><Progress value={total ? (done / total) * 100 : 0} tone="success" /></div>
            <Button variant="ghost" size="sm" onClick={() => confirm('Delete this plan?') && remove.mutate(plan.id)}><Trash2 />Delete</Button>
          </div>
          <div className="space-y-4">
            {groups.map(([day, sessions]) => (
              <div key={day}>
                <h3 className={cn('mb-1.5 text-xs font-semibold uppercase tracking-wider', day === today ? 'text-primary' : 'text-muted-foreground')}>{day === today ? 'Today · ' : ''}{new Date(day + 'T00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })}</h3>
                <Panel><ul className="divide-y divide-border">
                  {sessions.map((s) => (
                    <li key={s.id} className={cn('flex items-center gap-3 px-3 py-2.5', s.status !== 'pending' && 'opacity-60')}>
                      <button role="checkbox" aria-checked={s.status === 'done'} aria-label={`Mark “${s.title}” ${s.status === 'done' ? 'not done' : 'done'}`} onClick={() => setStatus.mutate({ id: s.id, status: s.status === 'done' ? 'pending' : 'done' })}
                        className={cn('flex size-5 shrink-0 items-center justify-center rounded border', s.status === 'done' ? 'border-success bg-success text-white' : 'border-border-strong hover:border-primary')}>{s.status === 'done' && <Check className="size-3.5" />}</button>
                      <span className="text-muted-foreground [&_svg]:size-4">{ICON[s.activity]}</span>
                      <div className="min-w-0 flex-1"><Link to={LINK[s.activity] ?? '..'} relative="path" className={cn('block truncate text-[13px] font-medium hover:text-primary', s.status === 'done' && 'line-through')}>{s.title}</Link><p className="truncate text-xs text-muted-foreground" title={s.rationale}>{s.rationale}</p></div>
                      <Badge>{s.minutes}m</Badge>
                      {s.status === 'skipped' ? <Badge tone="warning">skipped</Badge> : s.status === 'pending' && <button aria-label="Skip session" title="Skip" className="rounded p-1 text-muted-foreground hover:bg-muted" onClick={() => setStatus.mutate({ id: s.id, status: 'skipped' })}><SkipForward className="size-4" /></button>}
                    </li>
                  ))}
                </ul></Panel>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
