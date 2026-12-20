import type { Metadata } from '../api/types'
import { formatMs } from '../lib/format'

interface Props {
  metadata: Metadata | null
  clientTtftMs: number | null
}

const STEPS: { key: 'retrieval_ms' | 'scoring_ms' | 'llm_ms'; label: string }[] = [
  { key: 'retrieval_ms', label: 'Recherche' },
  { key: 'scoring_ms', label: 'Score' },
  { key: 'llm_ms', label: 'Explication (LLM)' },
]

/** Barre de télémétrie : temps avant le premier mot et durée de chaque étape du pipeline. */
export function TelemetryBar({ metadata, clientTtftMs }: Props) {
  const total = Math.max(1, metadata?.total_ms ?? 0)
  return (
    <div className="card telemetry">
      <div className="kpis">
        <div><span>Premier mot</span><strong>{formatMs(clientTtftMs)}</strong></div>
        <div><span>Total</span><strong>{formatMs(metadata?.total_ms)}</strong></div>
        <div><span>Modèle</span><strong>{metadata?.model ?? '—'}</strong></div>
        <div><span>Recherche</span><strong>{metadata?.rag_mode ?? '—'}</strong></div>
      </div>
      {metadata && (
        <div className="steps">
          {STEPS.map(({ key, label }) => {
            const ms = metadata[key] ?? 0
            return (
              <div key={key} className="step">
                <span>{label}</span>
                <div className="step-track"><div className="step-fill" style={{ width: `${(100 * ms) / total}%` }} /></div>
                <span className="step-ms">{formatMs(ms)}</span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
