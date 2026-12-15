/** Minimal Server-Sent Events reader for POST streams (EventSource only supports GET). */
export interface SSEEvent {
  event: string
  data: unknown
}

export function parseSSEChunk(buffer: string): { events: SSEEvent[]; rest: string } {
  const events: SSEEvent[] = []
  const frames = buffer.split('\n\n')
  const rest = frames.pop() ?? ''
  for (const frame of frames) {
    let event = 'message'
    const dataLines: string[] = []
    for (const line of frame.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''))
    }
    if (!dataLines.length) continue
    try {
      events.push({ event, data: JSON.parse(dataLines.join('\n')) })
    } catch {
      /* ignore malformed frame */
    }
  }
  return { events, rest }
}

export async function* readSSE(res: Response): AsyncGenerator<SSEEvent> {
  if (!res.body) return
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const { events, rest } = parseSSEChunk(buf)
    buf = rest
    for (const e of events) yield e
  }
  if (buf.trim()) {
    const { events } = parseSSEChunk(buf + '\n\n')
    for (const e of events) yield e
  }
}
