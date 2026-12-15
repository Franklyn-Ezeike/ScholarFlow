import { ShieldAlert } from 'lucide-react'
import { useChunk } from '@/api/hooks'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/misc'

export interface Citation { tag: string; chunk_id: string; document_id: string; filename: string; page: number; page_kind: string; section?: string | null; snippet: string; flagged?: boolean }

export const loc = (c: { page: number; page_kind: string }) => `${c.page_kind === 'page' ? 'p.' : '§'}${c.page}`

/** Shows the exact stored passage (plus neighbours) a citation points to, so users can verify it. */
export function CitationDialog({ chunkId, onClose }: { chunkId: string | null; onClose: () => void }) {
  const { data, isLoading } = useChunk(chunkId)
  return (
    <Dialog open={!!chunkId} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl" title={data ? `${data.filename} · ${loc({ page: data.chunk.page, page_kind: data.page_kind })}` : 'Source passage'} description={data?.chunk.section ? `Section: ${data.chunk.section}` : 'The exact text stored for this citation.'}>
        {isLoading || !data ? <Skeleton className="h-32" /> : (
          <div className="max-h-[60vh] space-y-3 overflow-y-auto text-[13px] leading-relaxed">
            {data.chunk.injection_score >= 0.5 && <p className="flex items-center gap-2 rounded-md bg-warning/15 p-2 text-xs"><ShieldAlert className="size-4" />This passage contains text that looks like instructions to an AI; it is always treated as data.</p>}
            {data.previous && <p className="text-muted-foreground/70">…{data.previous.text.slice(-220)}</p>}
            <p className="rounded-md border-l-2 border-primary bg-primary-soft/50 px-3 py-2">{data.chunk.text}</p>
            {data.next && <p className="text-muted-foreground/70">{data.next.text.slice(0, 220)}…</p>}
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
