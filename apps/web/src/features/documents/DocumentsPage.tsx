import { useMutation } from '@tanstack/react-query'
import { AlertTriangle, FileText, RefreshCw, Search, Trash2, UploadCloud } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { api, type S } from '@/api/client'
import { errMessage, useConfig, useDocumentAction, useDocuments, useUploadDocument } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/form'
import { Badge, EmptyState, ErrorState, Panel, Progress, Skeleton } from '@/components/ui/misc'
import { cn, formatBytes } from '@/lib/utils'
import { CitationDialog } from '../tutor/Citation'

const STAGE: Record<string, string> = { queued: 'Queued', extracting: 'Extracting text', chunking: 'Splitting into chunks', embedding: 'Generating embeddings', done: 'Done' }

function DocRow({ d, onDelete, onRetry }: { d: S['DocumentOut']; onDelete: () => void; onRetry: () => void }) {
  const busy = d.status === 'queued' || d.status === 'processing'
  const flagged = (d.stats?.flagged_chunks as number | undefined) ?? 0
  const unit = d.page_kind === 'page' ? 'pages' : 'sections'
  return (
    <li className="flex items-start gap-3 px-4 py-3">
      <FileText className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate text-[13px] font-medium">{d.filename}</span>
          {d.is_sample && <Badge tone="warning">Sample</Badge>}
          {d.status === 'ready' && <Badge tone="success">Indexed</Badge>}
          {d.status === 'failed' && <Badge tone="danger">Failed</Badge>}
          {busy && <Badge tone="primary">{STAGE[d.stage] ?? d.stage}</Badge>}
          {flagged > 0 && <Badge tone="warning" title="Some passages contain text that looks like instructions to an AI. They are treated strictly as data."><AlertTriangle className="size-3" />{flagged} suspicious passage{flagged > 1 ? 's' : ''}</Badge>}
        </div>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {formatBytes(d.size_bytes)}
          {d.status === 'ready' && <> · {d.page_count} {unit} · {d.chunk_count} chunks{d.stats?.total_ms ? ` · processed in ${((d.stats.total_ms as number) / 1000).toFixed(1)}s` : ''}</>}
        </p>
        {busy && <Progress value={d.progress} className="mt-2 max-w-sm" />}
        {d.status === 'failed' && <p role="alert" className="mt-1.5 text-xs text-danger">{d.error}</p>}
      </div>
      <div className="flex shrink-0 gap-1">
        {d.status === 'failed' && <Button size="sm" onClick={onRetry}><RefreshCw />Retry</Button>}
        <Button size="icon" variant="ghost" aria-label={`Delete ${d.filename}`} onClick={() => confirm(`Delete “${d.filename}”? Flashcards and questions generated from it are kept.`) && onDelete()}><Trash2 /></Button>
      </div>
    </li>
  )
}

function SearchPanel({ courseId }: { courseId: string }) {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const search = useMutation({ mutationFn: (query: string) => api<S['SearchOut']>(`/courses/${courseId}/search`, { body: { query, k: 6 } }) })
  return (
    <section aria-labelledby="ss" className="mt-10">
      <h2 id="ss" className="mb-1 text-[13px] font-semibold">Semantic search</h2>
      <p className="mb-3 text-xs text-muted-foreground">Hybrid retrieval: vector similarity (pgvector) fused with full-text ranking.</p>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (q.trim()) search.mutate(q) }}>
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search across all documents in this course…" aria-label="Search query" />
        <Button type="submit" loading={search.isPending}><Search />Search</Button>
      </form>
      {search.error && <p role="alert" className="mt-2 text-xs text-danger">{errMessage(search.error)}</p>}
      {search.data && (
        <div className="mt-3 space-y-2">
          {!search.data.supported && <p className="text-xs text-warning">Weak match: nothing in your materials clearly covers this query.</p>}
          {search.data.hits.map((h) => (
            <button key={h.chunk_id} onClick={() => setOpen(h.chunk_id)} className="block w-full rounded-lg border border-border bg-surface p-3 text-left hover:border-border-strong">
              <div className="mb-1 flex items-center gap-2 text-xs text-muted-foreground"><span className="font-medium text-foreground">{h.filename}</span><span>{h.page_kind === 'page' ? 'p.' : '§'}{h.page}</span>{h.section && <span className="truncate">· {h.section}</span>}<span className="ml-auto tabular-nums">score {h.score.toFixed(3)}</span></div>
              <p className="line-clamp-3 text-[13px] text-muted-foreground">{h.text}</p>
            </button>
          ))}
          {search.data.hits.length === 0 && <p className="text-[13px] text-muted-foreground">No results.</p>}
        </div>
      )}
      <CitationDialog chunkId={open} onClose={() => setOpen(null)} />
    </section>
  )
}

export default function DocumentsPage() {
  const { courseId = '' } = useParams()
  const { data, isLoading, error, refetch } = useDocuments(courseId)
  const { data: cfg } = useConfig()
  const upload = useUploadDocument(courseId)
  const { remove, reprocess } = useDocumentAction(courseId)
  const input = useRef<HTMLInputElement>(null)
  const [drag, setDrag] = useState(false)
  const maxMb = cfg?.max_upload_mb ?? 25

  const onFiles = useCallback((files: FileList | File[]) => {
    for (const f of Array.from(files)) {
      if (f.size > maxMb * 1024 * 1024) {
        toast.error(`${f.name} is larger than ${maxMb} MB`)
        continue
      }
      upload.mutate(f)
    }
  }, [maxMb, upload])

  return (
    <div className="mx-auto max-w-3xl p-4 md:p-8">
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); onFiles(e.dataTransfer.files) }}
        className={cn('flex flex-col items-center rounded-xl border border-dashed px-6 py-8 text-center transition-colors', drag ? 'border-primary bg-primary-soft' : 'border-border-strong')}
      >
        <UploadCloud className="mb-2 size-6 text-muted-foreground" />
        <p className="text-[13px] font-medium">Drop PDF, TXT or Markdown files here</p>
        <p className="mt-0.5 text-xs text-muted-foreground">Up to {maxMb} MB each. Text is extracted, chunked, embedded and indexed in the background.</p>
        <input ref={input} type="file" accept=".pdf,.txt,.md,.markdown,application/pdf,text/plain,text/markdown" multiple hidden onChange={(e) => e.target.files && onFiles(e.target.files)} data-testid="file-input" />
        <Button className="mt-3" onClick={() => input.current?.click()} loading={upload.isPending}>Choose files</Button>
      </div>
      <div className="mt-6">
        {error ? <ErrorState error={error} retry={refetch} /> : isLoading ? <Skeleton className="h-24" /> : data?.length === 0 ? (
          <EmptyState icon={FileText} title="No documents yet" description="Upload your lecture notes or readings to unlock the tutor, flashcards and practice exams." />
        ) : (
          <Panel><ul className="divide-y divide-border">{data?.map((d) => <DocRow key={d.id} d={d} onDelete={() => remove.mutate(d.id)} onRetry={() => reprocess.mutate(d.id)} />)}</ul></Panel>
        )}
      </div>
      {!!data?.some((d) => d.status === 'ready') && <SearchPanel courseId={courseId} />}
    </div>
  )
}
