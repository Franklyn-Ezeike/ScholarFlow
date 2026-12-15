import { ChevronDown, Target } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import type { S } from '@/api/client'
import { useExamMutations, useMastery, useRecs } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Badge, EmptyState, ErrorState, PageHeader, Panel, Skeleton } from '@/components/ui/misc'
import { cn, pct, STATUS_LABEL } from '@/lib/utils'
import { STATUS_COLOR } from '../analytics/charts'

const tone = { unassessed: 'neutral', weak: 'danger', developing: 'warning', strong: 'success' } as const

export function TopicRow({ t, onPractice, busy }: { t: S['TopicOut']; onPractice: () => void; busy: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <li>
      <button className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-muted/40" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="w-48 min-w-0 shrink-0 truncate text-[13px] font-medium sm:w-64">{t.name}</span>
        <div className="relative h-2 min-w-0 flex-1 rounded-full bg-muted" role="img" aria-label={`${t.name}: ${t.status === 'unassessed' ? 'not assessed' : pct(t.mastery)} mastery`}>
          {t.status !== 'unassessed' && <>
            <div className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${t.mastery * 100}%`, background: STATUS_COLOR[t.status] }} />
            <div className="absolute -top-0.5 h-3 w-px bg-foreground/40" style={{ left: `${t.lower * 100}%` }} title={`Pessimistic estimate ${pct(t.lower)}`} />
          </>}
        </div>
        <span className="w-12 text-right text-[13px] tabular-nums">{t.status === 'unassessed' ? '—' : pct(t.mastery)}</span>
        <Badge tone={tone[t.status as keyof typeof tone]} className="hidden w-24 justify-center sm:inline-flex">{STATUS_LABEL[t.status]}</Badge>
        <ChevronDown className={cn('size-4 text-muted-foreground transition-transform', open && 'rotate-180')} />
      </button>
      {open && (
        <div className="space-y-3 border-t border-border bg-muted/30 px-4 py-3 text-[13px]">
          <p><span className="font-medium">Why this score:</span> {t.explanation}</p>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-xs sm:grid-cols-4">
            <div><dt className="text-muted-foreground">Confidence</dt><dd className="font-medium tabular-nums">{pct(t.confidence)}</dd></div>
            <div><dt className="text-muted-foreground">Pessimistic bound</dt><dd className="font-medium tabular-nums">{pct(t.lower)}</dd></div>
            <div><dt className="text-muted-foreground">Next quiz difficulty</dt><dd className="font-medium capitalize">{t.target_difficulty}</dd></div>
            <div><dt className="text-muted-foreground">Cards due</dt><dd className="font-medium tabular-nums">{t.due_cards}</dd></div>
          </dl>
          <Button size="sm" onClick={onPractice} loading={busy}><Target />Practice this topic ({t.target_difficulty})</Button>
        </div>
      )}
    </li>
  )
}

export default function MasteryPage() {
  const { courseId = '' } = useParams()
  const nav = useNavigate()
  const { data: topics, isLoading, error, refetch } = useMastery(courseId)
  const { data: recs } = useRecs(courseId)
  const { generate } = useExamMutations(courseId)
  const [busyId, setBusyId] = useState<string | null>(null)
  const practice = (t: S['TopicOut']) => { setBusyId(t.concept_id); generate.mutate({ count: 5, types: ['mcq', 'tf', 'short'], difficulty: t.target_difficulty as 'easy' | 'medium' | 'hard', topic: t.name, title: `Practice: ${t.name}` }, { onSuccess: (x) => nav(`../exams/${x.id}`), onSettled: () => setBusyId(null) }) }
  const counts = { weak: 0, developing: 0, strong: 0, unassessed: 0 } as Record<string, number>
  topics?.forEach((t) => counts[t.status]++)
  return (
    <div className="mx-auto max-w-4xl space-y-8 p-4 md:p-8">
      <PageHeader title="Topic mastery" description="Mastery is a Bayesian estimate from your exam answers and flashcard reviews, with recent evidence weighted more. Expand a topic to see exactly how its score was computed." />
      {error ? <ErrorState error={error} retry={refetch} /> : isLoading ? <Skeleton className="h-64" /> : !topics?.length ? (
        <EmptyState icon={Target} title="No topics yet" description="Topics come from the knowledge graph. Upload documents, then build the graph." />
      ) : (
        <>
          <div className="flex flex-wrap gap-2">{(['weak', 'developing', 'strong', 'unassessed'] as const).map((s) => <Badge key={s} tone={tone[s]}>{counts[s]} {STATUS_LABEL[s].toLowerCase()}</Badge>)}</div>
          {!!recs?.length && (
            <section><h2 className="mb-2 text-[13px] font-semibold">Recommended revision</h2>
              <Panel className="divide-y divide-border">{recs.slice(0, 4).map((r, i) => <div key={i} className="px-4 py-2.5"><p className="text-[13px] font-medium">{r.title}</p><p className="text-xs text-muted-foreground">{r.reason}</p></div>)}</Panel></section>
          )}
          <section><h2 className="mb-2 text-[13px] font-semibold">Topics (weakest first)</h2>
            <Panel><ul className="divide-y divide-border">{topics.map((t) => <TopicRow key={t.concept_id} t={t} busy={busyId === t.concept_id} onPractice={() => practice(t)} />)}</ul></Panel></section>
        </>
      )}
    </div>
  )
}
