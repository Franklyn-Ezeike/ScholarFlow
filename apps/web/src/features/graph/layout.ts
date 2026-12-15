import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation, type SimulationLinkDatum, type SimulationNodeDatum } from 'd3-force'

interface N extends SimulationNodeDatum { id: string }

/** Deterministic force-directed layout (seeded start positions, fixed tick count). */
export function layout(ids: string[], links: { source: string; target: string }[]): Record<string, { x: number; y: number }> {
  const nodes: N[] = ids.map((id, i) => ({ id, x: Math.cos(i * 2.4) * 200, y: Math.sin(i * 2.4) * 200 }))
  const sim = forceSimulation(nodes)
    .force('link', forceLink<N, SimulationLinkDatum<N>>(links.map((l) => ({ ...l }))).id((d) => d.id).distance(130).strength(0.6))
    .force('charge', forceManyBody().strength(-520))
    .force('center', forceCenter(0, 0))
    .force('collide', forceCollide(62))
    .stop()
  for (let i = 0; i < 320; i++) sim.tick()
  return Object.fromEntries(nodes.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]))
}
