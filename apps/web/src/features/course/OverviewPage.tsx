import { ArrowRight, FileText, Layers, MessageSquare, ScrollText, Sparkles, Upload } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { useCourse, useRecs } from '@/api/hooks'
import { Badge, ErrorState, Panel, Progress, Skeleton, Stat } from '@/components/ui/misc'
import { pct } from '@/lib/utils'

const icon: Record<string, React.ReactNode> = { flashcards: <Layers />, practice: <ScrollText />, mock_exam: <ScrollText />, assess: <Sparkles />, upload: <Upload /> }
const target: Record<string, string> = { flashcards: 'flashcards', practice: 'exams', mock_exam: 'exams', assess: 'exams', upload: 'documents' }

export default function OverviewPage() {
  const { courseId = '' } = useParams()
  const { data: c, error } = useCourse(courseId)
  const { data: recs } = useRecs(courseId)
  const s = c?.stats
  if (error) return <div className="p-8"><ErrorState error={error} /></div>
  return (
    <div className="mx-auto max-w-4xl space-y-8 p-4 md:p-8">
      {!c || !s ? <Skeleton className="h-24" /> : (
        <>
          {c.description && <p className="max-w-2xl text-[13px] text-muted-foreground">{c.description}</p>}
          {c.is_sample && <p className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-xs">This course contains <strong>sample data</strong>: bundled lecture notes and a <strong>synthetic, simulated</strong> study history so every screen has something to show. Delete the course at any time.</p>}
          <Panel className="grid grid-cols-2 gap-6 p-5 sm:grid-cols-4">
            <Stat label="Documents" value={s.documents_ready} sub={s.documents_processing ? `${s.documents_processing} processing` : s.documents_failed ? `${s.documents_failed} failed` : 'indexed'} />
            <Stat label="Topics assessed" value={`${s.topics_assessed}/${s.topics}`} sub={<Progress value={s.progress * 100} className="mt-1.5" />} />
            <Stat label="Average mastery" value={pct(s.avg_mastery)} tone={s.avg_mastery == null ? undefined : s.avg_mastery >= 0.7 ? 'success' : s.avg_mastery < 0.5 ? 'danger' : undefined} />
            <Stat label="Cards due" value={s.flashcards_due} sub={`${s.flashcards} total`} />
          </Panel>
        </>
      )}
      <section>
        <h2 className="mb-2 text-[13px] font-semibold">Recommended next</h2>
        {!recs ? <Skeleton className="h-24" /> : recs.length === 0 ? <p className="text-[13px] text-muted-foreground">Nothing urgent. Ask the tutor a question or generate flashcards to keep momentum.</p> : (
          <Panel className="divide-y divide-border">
            {recs.slice(0, 5).map((r, i) => (
              <Link key={i} to={target[r.kind] ?? 'mastery'} className="flex items-center gap-3 px-4 py-3 hover:bg-muted/50">
                <span className="flex size-7 items-center justify-center rounded-md bg-primary-soft text-primary [&_svg]:size-4">{icon[r.kind] ?? <Sparkles />}</span>
                <span className="min-w-0 flex-1"><span className="block text-[13px] font-medium">{r.title}</span><span className="block truncate text-xs text-muted-foreground">{r.reason}</span></span>
                <ArrowRight className="size-4 text-muted-foreground" />
              </Link>
            ))}
          </Panel>
        )}
      </section>
      <section className="grid gap-3 sm:grid-cols-3">
        {[{ to: 'documents', i: <FileText />, t: 'Upload materials', d: 'PDF, TXT or Markdown' }, { to: 'tutor', i: <MessageSquare />, t: 'Ask the tutor', d: 'Answers cite your pages' }, { to: 'flashcards', i: <Layers />, t: 'Review flashcards', d: 'Spaced repetition (SM-2)' }].map((x) => (
          <Link key={x.to} to={x.to} className="flex items-center gap-3 rounded-lg border border-border bg-surface p-4 transition-colors hover:border-border-strong [&_svg]:size-4 [&_svg]:text-muted-foreground">
            {x.i}<span><span className="block text-[13px] font-medium">{x.t}</span><span className="block text-xs text-muted-foreground">{x.d}</span></span>
          </Link>
        ))}
      </section>
      {s && s.documents_failed > 0 && <Badge tone="danger">{s.documents_failed} document(s) failed to process. See Documents.</Badge>}
    </div>
  )
}
