import type { Source } from '../api/types'

interface Props {
  sources: Source[]
  openRank: number | null
  onClose: () => void
}

function score(value: number | null): string {
  return value === null ? '—' : value.toFixed(3)
}

/** Tiroir latéral : les offres déjà connues qui ressemblent à l'offre analysée (la « preuve »). */
export function SourceDrawer({ sources, openRank, onClose }: Props) {
  if (openRank === null) return null
  return (
    <aside className="drawer" role="dialog" aria-label="Offres similaires">
      <div className="drawer-head">
        <h2>Offres similaires déjà connues</h2>
        <button type="button" className="link" onClick={onClose}>Fermer ✕</button>
      </div>
      {sources.length === 0 && <p className="muted">Aucune offre similaire trouvée.</p>}
      {sources.map((s) => (
        <article key={s.rank} className={s.rank === openRank ? 'source active' : 'source'}>
          <header>
            <span className="badge static">[{s.rank}]</span>
            <span className={s.fraudulent ? 'tag fraud' : 'tag legit'}>
              {s.fraudulent ? 'Frauduleuse (confirmée)' : 'Légitime'}
            </span>
            <span className="muted">offre n° {s.job_id}</span>
          </header>
          <p className="excerpt">{s.excerpt}…</p>
          <dl className="scores">
            <dt>Similarité (dense)</dt><dd>{score(s.dense_score)}</dd>
            <dt>Mots communs (plein texte)</dt><dd>{score(s.sparse_score)}</dd>
            <dt>Fusion RRF</dt><dd>{score(s.rrf_score)}</dd>
          </dl>
        </article>
      ))}
    </aside>
  )
}
