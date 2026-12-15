import { parseSSEChunk } from './sse'

describe('parseSSEChunk', () => {
  it('parses complete frames and keeps the incomplete remainder', () => {
    const { events, rest } = parseSSEChunk('event: token\ndata: "Hel"\n\nevent: token\ndata: "lo"\n\nevent: do')
    expect(events).toEqual([{ event: 'token', data: 'Hel' }, { event: 'token', data: 'lo' }])
    expect(rest).toBe('event: do')
  })
  it('ignores malformed JSON frames', () => {
    expect(parseSSEChunk('event: x\ndata: {bad\n\n').events).toEqual([])
  })
})
