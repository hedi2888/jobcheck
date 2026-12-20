import { describe, expect, it } from 'vitest'
import { parseSSEChunk } from './sse'

const event = (type: string, data: unknown) => `event: ${type}\ndata: ${JSON.stringify({ type, data })}\n\n`

describe('parseSSEChunk', () => {
  it('lit plusieurs événements complets', () => {
    const { events, rest } = parseSSEChunk(event('token', 'Bon') + event('token', 'jour'))
    expect(events.map((e) => e.data)).toEqual(['Bon', 'jour'])
    expect(rest).toBe('')
  })

  it('garde un événement coupé en deux pour le morceau suivant', () => {
    const full = event('verdict', { risk_score: 1, risk_level: 'eleve', signals: [] })
    const first = parseSSEChunk(full.slice(0, 20))
    expect(first.events).toEqual([])
    const second = parseSSEChunk(first.rest + full.slice(20))
    expect(second.events[0].type).toBe('verdict')
  })

  it('accepte les fins de ligne Windows', () => {
    const { events } = parseSSEChunk(event('done', { analysis_id: 'x' }).replace(/\n/g, '\r\n'))
    expect(events[0]).toEqual({ type: 'done', data: { analysis_id: 'x' } })
  })

  it('conserve les accents', () => {
    expect(parseSSEChunk(event('token', 'élevé')).events[0].data).toBe('élevé')
  })
})
