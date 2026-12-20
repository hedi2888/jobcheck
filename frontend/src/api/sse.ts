// Lecture d'un flux SSE envoyé en réponse à un POST.
// EventSource ne sait faire que des GET : on lit donc le corps de fetch() morceau par morceau.

import type { StreamEvent } from './types'

/** Découpe le texte reçu en événements complets ; renvoie aussi le reste incomplet. */
export function parseSSEChunk(buffer: string): { events: StreamEvent[]; rest: string } {
  const events: StreamEvent[] = []
  const blocks = buffer.replace(/\r\n/g, '\n').split('\n\n')
  const rest = blocks.pop() ?? '' // le dernier bloc n'est peut-être pas terminé
  for (const block of blocks) {
    const data = block
      .split('\n')
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trim())
      .join('\n')
    if (data) events.push(JSON.parse(data) as StreamEvent)
  }
  return { events, rest }
}

/** Envoie l'offre à l'API et rend les événements au fur et à mesure de leur arrivée. */
export async function* streamAnalysis(
  offerText: string,
  sessionId: string,
  signal: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const response = await fetch('/api/v1/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ offer_text: offerText, session_id: sessionId }),
    signal,
  })
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail?.[0]?.message ?? body?.error ?? `HTTP ${response.status}`
    throw new Error(detail)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { events, rest } = parseSSEChunk(buffer)
    buffer = rest
    yield* events
  }
}
