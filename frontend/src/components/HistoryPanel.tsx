import { useEffect, useState } from 'react'
import type { HistoryItem } from '../api/types'
import { LEVEL_LABEL, levelColor } from '../lib/format'

interface Props {
  sessionId: string
  refreshKey: string | null // change à chaque nouvelle analyse terminée
}

export function HistoryPanel({ sessionId, refreshKey }: Props) {
  const [items, setItems] = useState<HistoryItem[]>([])
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    fetch(`/api/v1/history?session_id=${sessionId}&limit=10`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data: HistoryItem[]) => { if (!cancelled) { setItems(data); setFailed(false) } })
      .catch(() => { if (!cancelled) setFailed(true) })
    return () => { cancelled = true }
  }, [sessionId, refreshKey])

  return (
    <section className="card history">
      <h2>Mes dernières analyses</h2>
      {failed && <p className="muted">Historique indisponible.</p>}
      {!failed && items.length === 0 && <p className="muted">Aucune analyse pour l'instant.</p>}
      <ul>
        {items.map((item) => (
          <li key={item.id}>
            <span className="dot" style={{ background: levelColor(item.risk_level) }} />
            <span className="h-level">{item.risk_level ? LEVEL_LABEL[item.risk_level] : item.status}</span>
            <span className="h-excerpt">{item.excerpt}</span>
            <time>{new Date(item.created_at).toLocaleString('fr-FR')}</time>
          </li>
        ))}
      </ul>
    </section>
  )
}
