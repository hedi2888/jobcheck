// Hook central : lance l'analyse, accumule les événements du flux et permet de l'arrêter (bouton Stop).

import { useCallback, useRef, useState } from 'react'
import { streamAnalysis } from '../api/sse'
import type { Metadata, Source, Verdict } from '../api/types'

export type StreamStatus = 'idle' | 'streaming' | 'done' | 'aborted' | 'error'

export interface ChatState {
  status: StreamStatus
  sources: Source[]
  verdict: Verdict | null
  explanation: string
  metadata: Metadata | null
  analysisId: string | null
  error: string | null
  clientTtftMs: number | null // mesuré dans le navigateur : ce que l'utilisateur ressent vraiment
}

const INITIAL: ChatState = {
  status: 'idle', sources: [], verdict: null, explanation: '', metadata: null,
  analysisId: null, error: null, clientTtftMs: null,
}

export function useChatStream(sessionId: string) {
  const [state, setState] = useState<ChatState>(INITIAL)
  const controller = useRef<AbortController | null>(null)

  const start = useCallback(async (offerText: string) => {
    controller.current?.abort()
    const abort = new AbortController()
    controller.current = abort
    const startedAt = performance.now()
    setState({ ...INITIAL, status: 'streaming' })

    try {
      for await (const event of streamAnalysis(offerText, sessionId, abort.signal)) {
        setState((s) => {
          switch (event.type) {
            case 'sources': return { ...s, sources: event.data }
            case 'verdict': return { ...s, verdict: event.data }
            case 'token': return {
              ...s,
              explanation: s.explanation + event.data,
              clientTtftMs: s.clientTtftMs ?? Math.round(performance.now() - startedAt),
            }
            case 'error': return { ...s, error: event.data }
            case 'metadata': return { ...s, metadata: event.data }
            case 'done': return { ...s, status: 'done', analysisId: event.data?.analysis_id ?? null }
            default: return s
          }
        })
      }
      // Après un arrêt, certains navigateurs terminent la lecture du flux sans lever d'erreur.
      const finalStatus: StreamStatus = abort.signal.aborted ? 'aborted' : 'done'
      setState((s) => (s.status === 'streaming' ? { ...s, status: finalStatus } : s))
    } catch (err) {
      if (abort.signal.aborted) {
        setState((s) => ({ ...s, status: 'aborted' }))
      } else {
        setState((s) => ({ ...s, status: 'error', error: err instanceof Error ? err.message : String(err) }))
      }
    }
  }, [sessionId])

  const stop = useCallback(() => controller.current?.abort(), [])
  const reset = useCallback(() => setState(INITIAL), [])

  return { ...state, start, stop, reset }
}
