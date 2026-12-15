import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useRef, useState } from 'react'
import { apiStream, ApiError, type S } from '@/api/client'
import { invalidateLearning, qk } from '@/api/hooks'
import { readSSE } from '@/lib/sse'
import type { Citation } from './Citation'

export type Mode = 'teaching' | 'socratic' | 'hint' | 'direct'

export interface Grounding { groundedness: number | null; counts: Record<string, number>; invalid_citations: string[]; has_general_knowledge: boolean; weak_sentences: string[] }
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  sources?: Citation[] // everything retrieved (used or not) — shown while streaming
  grounding?: Grounding
  supported?: boolean
  generator?: string
  meta?: Record<string, unknown>
  streaming?: boolean
  error?: string
}

export function fromServer(m: S['MessageOut']): ChatMessage {
  const meta = m.meta as Record<string, unknown>
  return { id: m.id, role: m.role as 'user' | 'assistant', content: m.content, citations: m.citations as Citation[], grounding: meta?.grounding as Grounding | undefined, supported: meta?.supported as boolean | undefined, generator: meta?.generator as string | undefined, meta }
}

export function useTutorStream(courseId: string) {
  const qc = useQueryClient()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const abort = useRef<AbortController | null>(null)

  const load = useCallback((id: string | null, msgs: ChatMessage[] = []) => { abort.current?.abort(); setConversationId(id); setMessages(msgs); setBusy(false) }, [])

  const send = useCallback(async (text: string, mode: Mode, documentIds?: string[]) => {
    const uid = crypto.randomUUID(), aid = crypto.randomUUID()
    setMessages((m) => [...m, { id: uid, role: 'user', content: text }, { id: aid, role: 'assistant', content: '', streaming: true }])
    setBusy(true)
    const ctrl = new AbortController()
    abort.current = ctrl
    const patch = (p: Partial<ChatMessage>) => setMessages((ms) => ms.map((m) => (m.id === aid ? { ...m, ...p } : m)))
    let acc = ''
    try {
      const res = await apiStream(`/courses/${courseId}/tutor/stream`, { message: text, mode, conversation_id: conversationId, document_ids: documentIds?.length ? documentIds : null }, ctrl.signal)
      for await (const ev of readSSE(res)) {
        const d = ev.data as Record<string, unknown> & string
        if (ev.event === 'meta') {
          setConversationId(d.conversation_id as unknown as string)
          patch({ sources: d.sources as unknown as Citation[], supported: d.supported as unknown as boolean, generator: d.generator as unknown as string })
        } else if (ev.event === 'token') {
          acc += d as unknown as string
          patch({ content: acc })
        } else if (ev.event === 'error') {
          patch({ error: (d as unknown as { message: string }).message })
        } else if (ev.event === 'done') {
          const f = d as unknown as { text: string; citations: Citation[]; grounding: Grounding; meta: Record<string, unknown> }
          patch({ content: f.text, citations: f.citations, grounding: f.grounding, meta: f.meta, streaming: false })
        }
      }
      patch({ streaming: false })
    } catch (e) {
      if ((e as Error).name !== 'AbortError') patch({ streaming: false, error: e instanceof ApiError ? e.message : 'The connection was interrupted.' })
    } finally {
      setBusy(false)
      qc.invalidateQueries({ queryKey: qk.convs(courseId) })
      invalidateLearning(qc, courseId)
    }
  }, [courseId, conversationId, qc])

  const stop = useCallback(() => abort.current?.abort(), [])
  return { messages, conversationId, busy, send, stop, load }
}
