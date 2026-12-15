import { ArrowLeft, Check, Clock, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { S } from '@/api/client'
import { useExam, useExamMutations } from '@/api/hooks'
import { Markdown } from '@/components/Markdown'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/form'
import { Badge, ErrorState, Panel, Progress, Skeleton, Stat } from '@/components/ui/misc'
import { cn, formatDuration, pct } from '@/lib/utils'
import { CitationDialog } from '../tutor/Citation'

type Q = S['QuestionOut']

function Question({ q, n, value, onChange, result }: { q: Q; n: number; value: string; onChange?: (v: string) => void; result?: boolean }) {
  const [cite, setCite] = useState<string | null>(null)
  const correct = result && q.score != null && q.score >= 0.999
  const partial = result && q.score != null && q.score > 0 && q.score < 0.999
  const opts = q.qtype === 'tf' ? ['True', 'False'] : q.options ?? []
  const keyOf = (i: number) => (q.qtype === 'tf' ? (i === 0 ? 'true' : 'false') : String(i))
  return (
    <Panel className="p-5">
      <div className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
        <span className="font-semibold text-foreground">Q{n}</span><Badge>{q.qtype === 'mcq' ? 'Multiple choice' : q.qtype === 'tf' ? 'True / false' : 'Short answer'}</Badge><Badge>{q.difficulty}</Badge>{q.concept_name && <span className="truncate">· {q.concept_name}</span>}
        {result && <span className="ml-auto">{correct ? <Badge tone="success"><Check className="size-3" />Correct</Badge> : partial ? <Badge tone="warning">Partial {pct(q.score)}</Badge> : <Badge tone="danger"><X className="size-3" />Incorrect</Badge>}</span>}
      </div>
      <p className="text-[15px] leading-relaxed">{q.prompt}</p>
      {q.qtype === 'short' ? (
        <Textarea className="mt-3" rows={4} value={value} disabled={result} onChange={(e) => onChange?.(e.target.value)} placeholder="Write your answer…" aria-label={`Answer to question ${n}`} />
      ) : (
        <div className="mt-3 space-y-2" role="radiogroup" aria-label={`Options for question ${n}`}>
          {opts.map((o, i) => {
            const k = keyOf(i), picked = value === k, isKey = result && q.answer === k
            return (
              <button key={i} role="radio" aria-checked={picked} disabled={result} onClick={() => onChange?.(k)}
                className={cn('flex w-full items-center gap-3 rounded-lg border px-3 py-2 text-left text-[13px] transition-colors', picked ? 'border-primary bg-primary-soft' : 'border-border hover:border-border-strong', result && isKey && 'border-success bg-success/10', result && picked && !isKey && 'border-danger bg-danger/10')}>
                <span className={cn('flex size-5 shrink-0 items-center justify-center rounded-full border text-[11px]', picked ? 'border-primary bg-primary text-primary-foreground' : 'border-border-strong')}>{q.qtype === 'mcq' ? String.fromCharCode(65 + i) : ''}</span>{o}
              </button>
            )
          })}
        </div>
      )}
      {result && (
        <div className="mt-4 space-y-2 rounded-lg bg-muted/60 p-3 text-[13px]">
          {q.qtype === 'short' && <div><p className="text-xs font-medium text-muted-foreground">Reference answer</p><Markdown>{q.answer ?? ''}</Markdown></div>}
          {q.feedback && <p><span className="font-medium">Feedback:</span> {q.feedback} <span className="text-xs text-muted-foreground">(graded by {q.graded_by === 'llm' ? 'AI evaluation' : q.graded_by === 'heuristic' ? 'key-term matching' : 'answer key'})</span></p>}
          {q.explanation && <p><span className="font-medium">Explanation:</span> {q.explanation}</p>}
          {!!q.sources?.length && <div className="flex flex-wrap gap-1.5 pt-1">{(q.sources as { chunk_id: string; filename: string; page: number; page_kind: string }[]).map((s) => <button key={s.chunk_id} onClick={() => setCite(s.chunk_id)} className="rounded-md border border-border bg-surface px-2 py-0.5 text-xs hover:border-border-strong">Source: {s.filename} · {s.page_kind === 'page' ? 'p.' : '§'}{s.page}</button>)}</div>}
        </div>
      )}
      <CitationDialog chunkId={cite} onClose={() => setCite(null)} />
    </Panel>
  )
}

function Timer({ startedAt, limit, onExpire }: { startedAt: string; limit: number; onExpire: () => void }) {
  const [left, setLeft] = useState(() => limit - (Date.now() - new Date(startedAt).getTime()) / 1000)
  const fired = useRef(false)
  useEffect(() => {
    const t = setInterval(() => setLeft(limit - (Date.now() - new Date(startedAt).getTime()) / 1000), 500)
    return () => clearInterval(t)
  }, [startedAt, limit])
  useEffect(() => { if (left <= 0 && !fired.current) { fired.current = true; onExpire() } }, [left, onExpire])
  return <span role="timer" aria-live="off" className={cn('inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[13px] font-medium tabular-nums', left < 60 ? 'border-danger text-danger' : 'border-border-strong')}><Clock className="size-3.5" />{formatDuration(left)}</span>
}

export default function ExamRunPage() {
  const { courseId = '', examId = '' } = useParams()
  const { data: exam, error, refetch } = useExam(examId)
  const { start, submit } = useExamMutations(courseId)
  const storeKey = `sf-exam-${examId}`
  const [answers, setAnswers] = useState<Record<string, string>>(() => { try { return JSON.parse(sessionStorage.getItem(storeKey) ?? '{}') } catch { return {} } })
  useEffect(() => { sessionStorage.setItem(storeKey, JSON.stringify(answers)) }, [answers, storeKey])
  const doSubmit = useMemo(() => () => { if (!exam || submit.isPending || exam.status === 'submitted') return; submit.mutate({ id: examId, answers: (exam.questions ?? []).map((q) => ({ question_id: q.id, response: answers[q.id] ?? '' })) }, { onSuccess: () => sessionStorage.removeItem(storeKey) }) }, [exam, answers, examId, submit, storeKey])

  if (error) return <div className="p-8"><ErrorState error={error} retry={refetch} /></div>
  if (!exam) return <div className="mx-auto max-w-3xl space-y-4 p-8"><Skeleton className="h-8 w-64" /><Skeleton className="h-48" /></div>
  const qs = exam.questions ?? []
  const answered = qs.filter((q) => (answers[q.id] ?? '').trim()).length
  const back = <Link to={`/courses/${courseId}/exams`} className="mb-4 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"><ArrowLeft className="size-3" />All exams</Link>

  if (exam.status === 'submitted') {
    const pc = (exam.score ?? 0) / (exam.max_score ?? 1)
    return (
      <div className="mx-auto max-w-3xl space-y-4 p-4 md:p-8">{back}
        <Panel className="grid grid-cols-3 gap-6 p-5"><Stat label="Score" value={pct(pc)} tone={pc >= 0.7 ? 'success' : pc < 0.5 ? 'danger' : undefined} sub={`${exam.score?.toFixed(1)} / ${exam.max_score} points`} /><Stat label="Questions" value={qs.length} /><Stat label="Time" value={exam.config.elapsed_s ? formatDuration(exam.config.elapsed_s as number) : '—'} sub={exam.config.late ? 'submitted after the limit' : undefined} /></Panel>
        {qs.map((q, i) => <Question key={q.id} q={q} n={i + 1} value={q.response ?? ''} result />)}
        <p className="text-xs text-muted-foreground">Your results updated your topic mastery. See the Mastery tab for what changed and why.</p>
      </div>
    )
  }
  if (exam.status === 'ready') {
    return (
      <div className="mx-auto max-w-xl p-4 pt-16 text-center md:p-8">
        <h1 className="text-xl font-semibold tracking-tight">{exam.title}</h1>
        <p className="mt-2 text-[13px] text-muted-foreground">{qs.length} questions{exam.time_limit_s ? ` · ${Math.round(exam.time_limit_s / 60)} minute limit. The clock starts when you begin and cannot be paused.` : ' · untimed'}</p>
        <Button className="mt-6" variant="primary" size="lg" loading={start.isPending} onClick={() => start.mutate(examId)}>Start exam</Button>
      </div>
    )
  }
  return (
    <div className="mx-auto max-w-3xl space-y-4 p-4 md:p-8">
      <div className="sticky top-0 z-10 -mx-4 flex items-center gap-3 border-b border-border bg-background/95 px-4 py-2 backdrop-blur md:-mx-8 md:px-8">
        <div className="min-w-0 flex-1"><p className="truncate text-[13px] font-medium">{exam.title}</p><Progress value={(answered / qs.length) * 100} className="mt-1.5 max-w-xs" /></div>
        <span className="text-xs text-muted-foreground tabular-nums">{answered}/{qs.length}</span>
        {exam.time_limit_s && exam.started_at && <Timer startedAt={exam.started_at} limit={exam.time_limit_s} onExpire={doSubmit} />}
        <Button variant="primary" loading={submit.isPending} onClick={() => (answered === qs.length || confirm(`${qs.length - answered} question(s) unanswered. Submit anyway?`)) && doSubmit()}>Submit</Button>
      </div>
      {qs.map((q, i) => <Question key={q.id} q={q} n={i + 1} value={answers[q.id] ?? ''} onChange={(v) => setAnswers((a) => ({ ...a, [q.id]: v }))} />)}
    </div>
  )
}
