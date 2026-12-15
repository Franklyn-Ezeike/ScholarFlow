import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Network, RefreshCw, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useBuildGraph, useConcept, useDocuments, useGraph } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Badge, EmptyState, ErrorState, Skeleton } from '@/components/ui/misc'
import { cn, pct, STATUS_LABEL } from '@/lib/utils'
import { STATUS_COLOR } from '../analytics/charts'
import { CitationDialog } from '../tutor/Citation'
import { layout } from './layout'

type CData = { label: string; status: string; importance: number; selected: boolean }

function ConceptNode({ data }: NodeProps<Node<CData>>) {
  return (
    <div className={cn('flex items-center gap-2 rounded-full border bg-surface px-3 py-1.5 text-[12px] font-medium shadow-sm transition-shadow', data.selected ? 'border-primary shadow-md ring-2 ring-primary/30' : 'border-border-strong')} style={{ fontSize: 11 + data.importance * 3 }}>
      <Handle type="target" position={Position.Top} className="!size-1 !border-0 !bg-transparent" />
      <span className="size-2 shrink-0 rounded-full" style={{ background: STATUS_COLOR[data.status] }} />
      {data.label}
      <Handle type="source" position={Position.Bottom} className="!size-1 !border-0 !bg-transparent" />
    </div>
  )
}
const nodeTypes = { concept: ConceptNode }

function Detail({ id, onClose, onPick }: { id: string; onClose: () => void; onPick: (id: string) => void }) {
  const { data: c } = useConcept(id)
  const [cite, setCite] = useState<string | null>(null)
  return (
    <aside className="absolute inset-y-0 right-0 z-10 w-full max-w-sm overflow-y-auto border-l border-border bg-surface p-4 shadow-xl" aria-label="Concept details">
      <div className="mb-3 flex items-start justify-between gap-2">
        <h2 className="text-[15px] font-semibold">{c?.name ?? <Skeleton className="h-5 w-32" />}</h2>
        <button onClick={onClose} aria-label="Close details" className="rounded p-1 text-muted-foreground hover:bg-muted"><X className="size-4" /></button>
      </div>
      {!c ? <Skeleton className="h-32" /> : (
        <div className="space-y-4 text-[13px]">
          <div className="flex flex-wrap gap-1.5"><Badge tone={c.topic.status === 'strong' ? 'success' : c.topic.status === 'weak' ? 'danger' : c.topic.status === 'developing' ? 'warning' : 'neutral'}>{STATUS_LABEL[c.topic.status]}{c.topic.status !== 'unassessed' && ` · ${pct(c.topic.mastery)}`}</Badge><Badge>importance {pct(c.importance)}</Badge></div>
          {c.description && <p className="leading-relaxed">{c.description}</p>}
          {c.neighbors.length > 0 && <div><h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Related concepts</h3>
            <ul className="space-y-1">{c.neighbors.map((n) => <li key={String(n.id)}><button className="text-left hover:text-primary" onClick={() => onPick(String(n.id))}><span className="text-muted-foreground">{n.direction === 'out' ? `${String(n.relation)} →` : `← ${String(n.relation)}`}</span> <span className="font-medium">{String(n.name)}</span></button></li>)}</ul></div>}
          <div><h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Source passages</h3>
            <ul className="space-y-2">{c.sources.map((s) => <li key={s.chunk_id}><button onClick={() => setCite(s.chunk_id)} className="block w-full rounded-md border border-border p-2 text-left hover:border-border-strong"><p className="text-xs font-medium">{s.filename} · {s.page_kind === 'page' ? 'p.' : '§'}{s.page}</p><p className="mt-0.5 line-clamp-3 text-xs text-muted-foreground">{s.snippet}</p></button></li>)}</ul></div>
        </div>
      )}
      <CitationDialog chunkId={cite} onClose={() => setCite(null)} />
    </aside>
  )
}

export default function GraphPage() {
  const { courseId = '' } = useParams()
  const { data, isLoading, error, refetch } = useGraph(courseId)
  const { data: docs } = useDocuments(courseId)
  const build = useBuildGraph(courseId)
  const [sel, setSel] = useState<string | null>(null)

  const { nodes, edges } = useMemo(() => {
    if (!data) return { nodes: [] as Node<CData>[], edges: [] as Edge[] }
    const pos = layout(data.nodes.map((n) => n.id), data.edges.map((e) => ({ source: e.source, target: e.target })))
    return {
      nodes: data.nodes.map<Node<CData>>((n) => ({ id: n.id, type: 'concept', position: pos[n.id], data: { label: n.name, status: n.status, importance: n.importance, selected: n.id === sel } })),
      edges: data.edges.map<Edge>((e) => ({ id: e.id, source: e.source, target: e.target, label: e.relation, markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14 }, style: { stroke: 'var(--border-strong)' }, labelStyle: { fontSize: 10, fill: 'var(--muted-foreground)' }, labelBgStyle: { fill: 'var(--background)' } })),
    }
  }, [data, sel])
  const hasReady = docs?.some((d) => d.status === 'ready')

  return (
    <div className="relative h-[calc(100dvh-7.5rem)] min-h-96">
      {error ? <div className="p-8"><ErrorState error={error} retry={refetch} /></div> : isLoading ? <div className="p-8"><Skeleton className="h-96" /></div> : !data?.nodes.length ? (
        <div className="mx-auto max-w-lg p-8"><EmptyState icon={Network} title="No knowledge graph yet" description={hasReady ? 'Extract the key concepts and how they relate from your documents.' : 'Upload and index a document first.'} action={<Button variant="primary" disabled={!hasReady} loading={build.isPending} onClick={() => build.mutate()}>Build knowledge graph</Button>} /></div>
      ) : (
        <>
          <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.2 }} minZoom={0.2} onNodeClick={(_, n) => setSel(n.id)} onPaneClick={() => setSel(null)} nodesConnectable={false} proOptions={{ hideAttribution: true }}>
            <Background gap={24} color="var(--border)" />
            <Controls showInteractive={false} />
          </ReactFlow>
          <div className="pointer-events-none absolute left-3 top-3 flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface/90 px-3 py-1.5 text-xs backdrop-blur">
            {(['weak', 'developing', 'strong', 'unassessed'] as const).map((s) => <span key={s} className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: STATUS_COLOR[s] }} />{STATUS_LABEL[s]}</span>)}
          </div>
          <Button className="absolute bottom-3 left-14" size="sm" onClick={() => build.mutate()} loading={build.isPending}><RefreshCw />Rebuild</Button>
          {sel && <Detail id={sel} onClose={() => setSel(null)} onPick={setSel} />}
        </>
      )}
    </div>
  )
}
