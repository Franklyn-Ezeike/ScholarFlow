import { CheckCircle2, Pencil, Plus, Sparkles, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { S } from '@/api/client'
import { useCardMutations, useCards, useCardStats, useConfig, useMastery, useQueue } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { Field, Input, Select, Textarea } from '@/components/ui/form'
import { Badge, EmptyState, Panel, Progress, Segmented, Skeleton, Stat } from '@/components/ui/misc'
import { cn, pct } from '@/lib/utils'
import { AXIS, GRID, SimpleTooltip } from '../analytics/charts'

const BUTTONS = [{ key: 'again', label: 'Again', q: 1 }, { key: 'hard', label: 'Hard', q: 3 }, { key: 'good', label: 'Good', q: 4 }, { key: 'easy', label: 'Easy', q: 5 }] as const
const ivl = (d: number) => (d <= 0 ? '<1d' : d === 1 ? '1d' : d < 30 ? `${d}d` : d < 365 ? `${Math.round(d / 30)}mo` : `${(d / 365).toFixed(1)}y`)

function ReviewSession({ courseId }: { courseId: string }) {
  const { data: queue, isLoading } = useQueue(courseId)
  const { review } = useCardMutations(courseId)
  const [i, setI] = useState(0)
  const [flipped, setFlipped] = useState(false)
  const [done, setDone] = useState(0)
  const card = queue?.[i]

  const answer = useCallback((q: number) => {
    if (!card) return
    review.mutate({ id: card.id, quality: q })
    setDone((d) => d + 1); setFlipped(false); setI((x) => x + 1)
  }, [card, review])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('input,textarea,select')) return
      if (e.code === 'Space') { e.preventDefault(); setFlipped((f) => !f) }
      else if (flipped && ['1', '2', '3', '4'].includes(e.key)) answer(BUTTONS[Number(e.key) - 1].q)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [flipped, answer])

  if (isLoading) return <Skeleton className="mx-auto h-72 max-w-xl" />
  if (!queue || !card) return (
    <EmptyState icon={CheckCircle2} title={done ? `Session complete: ${done} card${done > 1 ? 's' : ''} reviewed` : 'Nothing due right now'} description="Cards come back on the schedule SM-2 computes from your answers. Generate more cards from your documents or come back later." />
  )
  return (
    <div className="mx-auto max-w-xl">
      <div className="mb-3 flex items-center gap-3 text-xs text-muted-foreground"><Progress value={(i / queue.length) * 100} /><span className="tabular-nums">{i + 1}/{queue.length}</span></div>
      <button onClick={() => setFlipped((f) => !f)} aria-label={flipped ? 'Hide answer' : 'Show answer'} className="block w-full text-left">
        <Panel className="flex min-h-64 flex-col justify-center p-8 shadow-sm transition-colors hover:border-border-strong">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">{flipped ? 'Answer' : 'Question'}</p>
          <p className="mt-3 whitespace-pre-wrap text-[17px] leading-relaxed">{flipped ? card.back : card.front}</p>
          {flipped && card.source && <p className="mt-6 text-xs text-muted-foreground">Source: {(card.source as { filename: string }).filename} · {(card.source as { page_kind?: string }).page_kind === 'page' ? 'p.' : '§'}{(card.source as { page: number }).page}</p>}
          {!flipped && <p className="mt-6 text-xs text-muted-foreground">Click or press <kbd className="rounded border border-border-strong px-1">Space</kbd> to reveal</p>}
        </Panel>
      </button>
      <div className={cn('mt-4 grid grid-cols-4 gap-2 transition-opacity', !flipped && 'pointer-events-none opacity-40')} aria-hidden={!flipped}>
        {BUTTONS.map((b, n) => (
          <Button key={b.key} size="lg" className="h-auto flex-col gap-0 py-2" variant={b.key === 'good' ? 'primary' : 'secondary'} onClick={() => answer(b.q)} tabIndex={flipped ? 0 : -1}>
            <span>{b.label}</span><span className="text-[11px] font-normal opacity-70">{ivl(card.next_intervals[b.key])} · {n + 1}</span>
          </Button>
        ))}
      </div>
    </div>
  )
}

function CardDialog({ courseId, card, onClose }: { courseId: string; card?: S['FlashcardOut']; onClose: () => void }) {
  const { create, update } = useCardMutations(courseId)
  const { data: topics } = useMastery(courseId)
  const [front, setFront] = useState(card?.front ?? '')
  const [back, setBack] = useState(card?.back ?? '')
  const [concept, setConcept] = useState(card?.concept_id ?? '')
  const m = card ? update : create
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={card ? 'Edit flashcard' : 'New flashcard'}>
        <form className="space-y-3" onSubmit={(e) => {
          e.preventDefault()
          const body = { front, back, concept_id: concept || null }
          if (card) update.mutate({ id: card.id, body }, { onSuccess: onClose }); else create.mutate(body, { onSuccess: onClose })
        }}>
          <Field label="Front" htmlFor="ff"><Textarea id="ff" required value={front} onChange={(e) => setFront(e.target.value)} rows={2} autoFocus /></Field>
          <Field label="Back" htmlFor="fb"><Textarea id="fb" required value={back} onChange={(e) => setBack(e.target.value)} rows={3} /></Field>
          <Field label="Topic (optional)" htmlFor="ft" hint="Linked topics contribute to mastery tracking."><Select id="ft" value={concept ?? ''} onChange={(e) => setConcept(e.target.value)}><option value="">None</option>{topics?.map((t) => <option key={t.concept_id} value={t.concept_id}>{t.name}</option>)}</Select></Field>
          <div className="flex justify-end gap-2"><Button type="button" onClick={onClose}>Cancel</Button><Button type="submit" variant="primary" loading={m.isPending}>Save</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function GenerateDialog({ courseId, onClose }: { courseId: string; onClose: () => void }) {
  const { generate } = useCardMutations(courseId)
  const { data: cfg } = useConfig()
  const [count, setCount] = useState(10)
  const [topic, setTopic] = useState('')
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title="Generate flashcards" description={cfg?.generative ? 'Created by your configured LLM from your documents; each card links back to its source.' : 'Offline mode builds definition and fill-in-the-blank cards from sentences in your documents (no LLM).'}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); generate.mutate({ count, topic: topic || null }, { onSuccess: (r) => { import('sonner').then(({ toast }) => toast.success(r.report.created ? `Created ${r.report.created} cards` : 'No new cards: everything relevant already exists')); onClose() } }) }}>
          <Field label="Number of cards" htmlFor="gc"><Input id="gc" type="number" min={1} max={40} value={count} onChange={(e) => setCount(Number(e.target.value))} /></Field>
          <Field label="Topic (optional)" htmlFor="gt" hint="Leave empty to cover the most important concepts."><Input id="gt" value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. regularization" /></Field>
          <div className="flex justify-end gap-2"><Button type="button" onClick={onClose}>Cancel</Button><Button type="submit" variant="primary" loading={generate.isPending}><Sparkles />Generate</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function Library({ courseId }: { courseId: string }) {
  const { data: cards, isLoading } = useCards(courseId)
  const { remove } = useCardMutations(courseId)
  const [edit, setEdit] = useState<S['FlashcardOut'] | 'new' | null>(null)
  const [gen, setGen] = useState(false)
  return (
    <div>
      <div className="mb-3 flex justify-end gap-2"><Button onClick={() => setGen(true)}><Sparkles />Generate</Button><Button variant="primary" onClick={() => setEdit('new')}><Plus />Add card</Button></div>
      {isLoading ? <Skeleton className="h-40" /> : !cards?.length ? <EmptyState icon={Sparkles} title="No flashcards yet" description="Generate cards from your documents or add your own." /> : (
        <Panel><ul className="divide-y divide-border">
          {cards.map((c) => (
            <li key={c.id} className="flex items-start gap-3 px-4 py-3">
              <div className="min-w-0 flex-1"><p className="text-[13px] font-medium">{c.front}</p><p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{c.back}</p>
                <div className="mt-1.5 flex flex-wrap gap-1.5"><Badge tone={c.origin === 'generated' ? 'primary' : 'neutral'}>{c.origin}</Badge><Badge>{c.repetitions === 0 && !c.last_reviewed_at ? 'new' : `every ${ivl(c.interval_days)}`}</Badge>{c.lapses > 0 && <Badge tone="warning">{c.lapses} lapse{c.lapses > 1 ? 's' : ''}</Badge>}{c.source && <Badge>{(c.source as { filename: string }).filename}</Badge>}</div></div>
              <Button size="icon" variant="ghost" aria-label="Edit card" onClick={() => setEdit(c)}><Pencil /></Button>
              <Button size="icon" variant="ghost" aria-label="Delete card" onClick={() => remove.mutate(c.id)}><Trash2 /></Button>
            </li>
          ))}
        </ul></Panel>
      )}
      {edit && <CardDialog courseId={courseId} card={edit === 'new' ? undefined : edit} onClose={() => setEdit(null)} />}
      {gen && <GenerateDialog courseId={courseId} onClose={() => setGen(false)} />}
    </div>
  )
}

function Stats({ courseId }: { courseId: string }) {
  const { data: s } = useCardStats(courseId)
  if (!s) return <Skeleton className="h-40" />
  return (
    <div className="space-y-6">
      <Panel className="grid grid-cols-2 gap-6 p-5 sm:grid-cols-4">
        <Stat label="Retention" value={pct(s.retention)} sub="recall on previously-learned cards" />
        <Stat label="Overall accuracy" value={pct(s.accuracy)} sub={`${s.reviews_total} reviews`} />
        <Stat label="Mature cards" value={s.mature} sub="interval ≥ 21 days" />
        <Stat label="New / due" value={`${s.new} / ${s.due}`} />
      </Panel>
      <div className="grid gap-6 md:grid-cols-2">
        <Panel className="p-4"><h3 className="mb-3 text-[13px] font-semibold">Reviews per day</h3>
          {s.history.length === 0 ? <p className="py-10 text-center text-xs text-muted-foreground">No reviews yet</p> : (
            <div className="h-48"><ResponsiveContainer><AreaChart data={s.history} margin={{ left: -20, right: 4, top: 4 }}>
              <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="date" tick={AXIS} tickFormatter={(d) => d.slice(5)} axisLine={false} tickLine={false} /><YAxis tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
              <Tooltip content={<SimpleTooltip format={(p) => <><p className="font-medium">{String(p.date)}</p><p className="text-muted-foreground">{p.reviews} reviews · {p.correct} recalled ({pct(p.accuracy as number)})</p></>} />} />
              <Area type="monotone" dataKey="reviews" stroke="var(--primary)" strokeWidth={2} fill="var(--primary)" fillOpacity={0.12} />
            </AreaChart></ResponsiveContainer></div>)}
        </Panel>
        <Panel className="p-4"><h3 className="mb-3 text-[13px] font-semibold">Card maturity (SM-2 interval)</h3>
          <div className="h-48"><ResponsiveContainer><BarChart data={s.interval_distribution} margin={{ left: -20, right: 4, top: 4 }}>
            <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="bucket" tick={AXIS} axisLine={false} tickLine={false} /><YAxis tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
            <Tooltip cursor={{ fill: 'var(--muted)' }} content={<SimpleTooltip format={(p) => <p><span className="font-medium">{p.count}</span> cards · {p.bucket}</p>} />} />
            <Bar dataKey="count" fill="var(--primary)" radius={[4, 4, 0, 0]} maxBarSize={36} />
          </BarChart></ResponsiveContainer></div>
        </Panel>
      </div>
    </div>
  )
}

export default function FlashcardsPage() {
  const { courseId = '' } = useParams()
  const [tab, setTab] = useState<'review' | 'library' | 'stats'>('review')
  return (
    <div className="mx-auto max-w-4xl p-4 md:p-8">
      <div className="mb-6 flex justify-center"><Segmented label="Flashcards view" value={tab} onChange={setTab} options={[{ value: 'review', label: 'Review' }, { value: 'library', label: 'Library' }, { value: 'stats', label: 'Retention' }]} /></div>
      {tab === 'review' && <ReviewSession courseId={courseId} />}
      {tab === 'library' && <Library courseId={courseId} />}
      {tab === 'stats' && <Stats courseId={courseId} />}
    </div>
  )
}
