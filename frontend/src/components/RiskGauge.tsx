import type { Verdict } from '../api/types'
import { LEVEL_LABEL, levelColor } from '../lib/format'

export function RiskGauge({ verdict }: { verdict: Verdict | null }) {
  if (!verdict) {
    return <div className="card gauge placeholder">Calcul du niveau de risque…</div>
  }
  const percent = Math.round(verdict.risk_score * 100)
  const color = levelColor(verdict.risk_level)
  return (
    <div className="card gauge" aria-label={`Niveau de risque ${LEVEL_LABEL[verdict.risk_level]}, ${percent} sur 100`}>
      <div className="gauge-head">
        <span>Niveau de risque</span>
        <strong style={{ color }}>{LEVEL_LABEL[verdict.risk_level]}</strong>
      </div>
      <div className="gauge-track">
        <div className="gauge-fill" style={{ width: `${percent}%`, background: color }} />
      </div>
      <div className="gauge-scale"><span>0</span><span>score {percent}/100</span><span>100</span></div>
      {verdict.signals.length > 0 ? (
        <ul className="signals">
          {verdict.signals.map((s) => (
            <li key={s.code}><strong>{s.label}</strong> <span className="evidence">« {s.evidence} »</span></li>
          ))}
        </ul>
      ) : (
        <p className="muted">Aucun signal d'alerte détecté dans le texte.</p>
      )}
    </div>
  )
}
