import { AlertTriangle, ArrowUp, BookMarked, History, Info, MessageSquarePlus, Square, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Components } from 'react-markdown'
import { useParams } from 'react-router-dom'
import { useConfig, useConversation, useConversations, useDeleteConversation, useDocuments } from '@/api/hooks'
import { Markdown } from '@/components/Markdown'
import { Button } from '@/components/ui/button'
import { Dropdown_ } from './dropdown'
import { Badge, EmptyState, Segmented } from '@/components/ui/misc'
import { cn } from '@/lib/utils'
import { CitationDialog, loc, type Citation } from './Citation'
import { fromServer, useTutorStream, type ChatMessage, type Mode } from './useTutorStream'

const MODES: { value: Mode; label: string; hint: string }[] = [
  { value: 'teaching', label: 'Teach', hint: 'Step-by-step explanation with a check question' },
  { value: 'socratic', label: 'Socratic', hint: 'Guiding questions instead of the answer' },
  { value: 'hint', label: 'Hint', hint: 'A single nudge, no spoilers' },
  { value: 'direct', label: 'Direct', hint: 'Concise answer with citations' },
]

const SUGGESTIONS = ['Summarize the key ideas in my materials', 'Explain the most important concept simply', 'What should I focus on for the exam?']

/** Convert [S1] markers into links we render as clickable citation chips. */
const withChips = (t: string) => t.replace(/\[S(\d+)\]/g, (_m, n) => `[S${n}](#cite-S${n})`)

function Assistant({ m, onOpen }: { m: ChatMessage; onOpen: (id: string) => void }) {
  const byTag = useMemo(() => new Map((m.sources ?? m.citations ?? []).map((c) => [c.tag, c])), [m.sources, m.citations])
  const components: Components = {
    a: ({ href, children }) => {
      if (href?.startsWith('#cite-')) {
        const c = byTag.get(href.slice(6))
        return (
          <button type="button" disabled={!c} onClick={() => c && onOpen(c.chunk_id)} title={c ? `${c.filename} ${loc(c)}` : 'Unknown source'}
            className="mx-0.5 inline-flex -translate-y-px items-center rounded bg-primary-soft px-1.5 text-[11px] font-semibold leading-5 text-primary no-underline hover:bg-primary hover:text-primary-foreground">
            {children}
          </button>
        )
      }
      return <a href={href} target="_blank" rel="noreferrer noopener">{children}</a>
    },
  }
  const g = m.grounding
  const used = m.citations ?? []
  const unverified = (g?.counts.weak ?? 0) + (g?.counts.uncited ?? 0)
  return (
    <div className="min-w-0">
      {m.content ? <Markdown components={components}>{withChips(m.content)}</Markdown> : m.streaming ? <span className="inline-flex gap-1 py-2" aria-label="Thinking">{[0, 1, 2].map((i) => <span key={i} className="size-1.5 animate-pulse rounded-full bg-muted-foreground/50" style={{ animationDelay: `${i * 150}ms` }} />)}</span> : null}
      {m.streaming && m.content && <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-primary align-middle" aria-hidden />}
      {m.error && <p role="alert" className="mt-2 flex items-center gap-2 rounded-md bg-danger/10 p-2 text-xs text-danger"><AlertTriangle className="size-4" />{m.error}</p>}
      {!m.streaming && (used.length > 0 || g) && (
        <div className="mt-3 space-y-2 border-t border-border pt-2.5">
          {used.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <BookMarked className="size-3.5 text-muted-foreground" />
              {used.map((c) => (
                <button key={c.tag} onClick={() => onOpen(c.chunk_id)} className="rounded-md border border-border bg-surface px-2 py-0.5 text-xs hover:border-border-strong">
                  <span className="font-semibold text-primary">{c.tag}</span> <span className="text-muted-foreground">{c.filename} · {loc(c)}</span>
                </button>
              ))}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-1.5">
            {g && g.groundedness != null && <Badge tone={g.groundedness >= 0.99 ? 'success' : g.groundedness >= 0.6 ? 'warning' : 'danger'} title="Share of factual sentences whose cited passage lexically supports them">{Math.round(g.groundedness * 100)}% grounded</Badge>}
            {unverified > 0 && <Badge tone="warning" title={g?.weak_sentences.join('\n')}>{unverified} unverified claim{unverified > 1 ? 's' : ''}</Badge>}
            {g?.has_general_knowledge && <Badge tone="neutral" title="Sentences marked “(General knowledge)” are not from your documents">Includes general knowledge</Badge>}
            {m.supported === false && <Badge tone="neutral">No relevant passage found</Badge>}
            {g && g.invalid_citations.length > 0 && <Badge tone="danger" title="The model cited sources that were not retrieved; they were removed.">{g.invalid_citations.length} invalid citation removed</Badge>}
            {m.meta && typeof m.meta.total_ms === 'number' && <span className="text-[11px] text-muted-foreground">{((m.meta.total_ms as number) / 1000).toFixed(1)}s{(m.meta.output_tokens as number) > 0 ? ` · ${m.meta.input_tokens}→${m.meta.output_tokens} tokens` : ''}</span>}
          </div>
        </div>
      )}
    </div>
  )
}

export default function TutorPage() {
  const { courseId = '' } = useParams()
  const { data: cfg } = useConfig()
  const { data: docs } = useDocuments(courseId)
  const { data: convs } = useConversations(courseId)
  const del = useDeleteConversation(courseId)
  const { messages, conversationId, busy, send, stop, load } = useTutorStream(courseId)
  const [mode, setMode] = useState<Mode>('teaching')
  const [text, setText] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const [pick, setPick] = useState<string | null>(null)
  const { data: picked } = useConversation(pick)
  const end = useRef<HTMLDivElement>(null)
  const ready = docs?.some((d) => d.status === 'ready')

  useEffect(() => { if (picked && picked.id === pick) load(picked.id, picked.messages.map(fromServer)) }, [picked, pick, load])
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages])

  const submit = () => { const t = text.trim(); if (!t || busy) return; setText(''); setPick(null); send(t, mode) }

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-border px-4 py-2 md:px-8">
        <Segmented label="Tutor mode" value={mode} onChange={setMode} options={MODES} />
        <div className="ml-auto flex items-center gap-1">
          <Dropdown_ trigger={<Button variant="ghost" size="sm"><History />History</Button>}>
            {convs?.length ? convs.map((c) => (
              <div key={c.id} className="flex items-center gap-1">
                <button className={cn('min-w-0 flex-1 truncate rounded px-2 py-1.5 text-left text-[13px] hover:bg-muted', conversationId === c.id && 'bg-muted')} onClick={() => setPick(c.id)}>{c.title}</button>
                <button aria-label="Delete conversation" className="rounded p-1 text-muted-foreground hover:text-danger" onClick={() => { del.mutate(c.id); if (conversationId === c.id) load(null) }}><Trash2 className="size-3.5" /></button>
              </div>
            )) : <p className="px-2 py-1.5 text-xs text-muted-foreground">No conversations yet</p>}
          </Dropdown_>
          <Button variant="ghost" size="sm" onClick={() => { setPick(null); load(null) }}><MessageSquarePlus />New</Button>
        </div>
      </div>
      {cfg && !cfg.generative && (
        <div className="flex items-center gap-2 border-b border-border bg-muted/60 px-4 py-1.5 text-xs text-muted-foreground md:px-8"><Info className="size-3.5" />Offline mode shows cited passages from your materials without generating explanations.</div>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl space-y-6 px-4 py-6 md:px-8">
          {messages.length === 0 && (
            <div className="pt-8">
              {ready === false ? <EmptyState icon={BookMarked} title="Upload a document first" description="The tutor answers only from your course materials, so it needs something to read." /> : (
                <div className="text-center">
                  <h2 className="display text-3xl">What would you like to understand?</h2>
                  <p className="mt-1 text-[13px] text-muted-foreground">Answers cite the exact document and page. Click a citation to verify it.</p>
                  <div className="mx-auto mt-6 grid max-w-md divide-y divide-border border-y">{SUGGESTIONS.map((s) => <button key={s} onClick={() => send(s, mode)} className="flex items-center justify-between px-3 py-4 text-left text-sm hover:bg-muted after:text-primary after:content-['↗']">{s}</button>)}</div>
                </div>
              )}
            </div>
          )}
          {messages.map((m) => m.role === 'user' ? (
            <div key={m.id} className="flex justify-end"><div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-muted px-3.5 py-2 text-[14px]">{m.content}</div></div>
          ) : (
            <Assistant key={m.id} m={m} onOpen={setOpen} />
          ))}
          <div ref={end} />
        </div>
      </div>
      <div className="border-t border-border bg-background px-4 py-3 md:px-8">
        <form className="mx-auto flex max-w-3xl items-end gap-2" onSubmit={(e) => { e.preventDefault(); submit() }}>
          <textarea
            value={text} onChange={(e) => setText(e.target.value)} rows={1} aria-label="Message the tutor" placeholder={ready === false ? 'Upload a document to begin' : 'Ask about your materials…'} disabled={ready === false}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() } }}
            className="max-h-40 min-h-10 flex-1 resize-none rounded-xl border border-border-strong bg-surface px-3.5 py-2.5 text-[14px] placeholder:text-muted-foreground/70 focus-visible:border-primary disabled:opacity-60"
          />
          {busy ? <Button type="button" size="icon" onClick={stop} aria-label="Stop generating"><Square /></Button> : <Button type="submit" variant="primary" size="icon" disabled={!text.trim() || ready === false} aria-label="Send"><ArrowUp /></Button>}
        </form>
        <p className="mx-auto mt-1.5 max-w-3xl text-center text-[11px] text-muted-foreground">Enter to send · Shift+Enter for a new line · Uploaded text is treated as untrusted data.</p>
      </div>
      <CitationDialog chunkId={open} onClose={() => setOpen(null)} />
    </div>
  )
}

export type { Citation }
