import type { StreamStatus } from '../hooks/useChatStream'
import { splitCitations } from '../lib/format'

interface Props {
  text: string
  status: StreamStatus
  error: string | null
  onCite: (rank: number) => void
}

export function Explanation({ text, status, error, onCite }: Props) {
  return (
    <div className="card explanation">
      <h2>Explication</h2>
      <p aria-live="polite">
        {splitCitations(text).map((part, i) =>
          part.kind === 'text' ? (
            <span key={i}>{part.value}</span>
          ) : (
            <button key={i} type="button" className="badge" onClick={() => onCite(part.rank)}
                    title="Voir l'offre similaire">
              [{part.rank}]
            </button>
          ),
        )}
        {status === 'streaming' && <span className="cursor" aria-hidden>▍</span>}
      </p>
      {status === 'aborted' && <p className="muted">Analyse arrêtée.</p>}
      {error && <p className="error">{error}</p>}
    </div>
  )
}
