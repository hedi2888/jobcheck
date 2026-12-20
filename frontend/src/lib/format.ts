// Petites fonctions d'affichage, sans React : faciles à tester.

import type { RiskLevel } from '../api/types'

export const LEVEL_LABEL: Record<RiskLevel, string> = { faible: 'Faible', moyen: 'Moyen', eleve: 'Élevé' }

/** Couleur de la jauge : vert (faible), ambre (moyen), rouge (élevé). */
export function levelColor(level: RiskLevel | null | undefined): string {
  if (level === 'eleve') return 'var(--red)'
  if (level === 'moyen') return 'var(--amber)'
  if (level === 'faible') return 'var(--green)'
  return 'var(--muted)'
}

export type TextPart = { kind: 'text'; value: string } | { kind: 'citation'; rank: number }

/** Sépare l'explication en texte et en citations [1], [2]… pour en faire des badges cliquables. */
export function splitCitations(text: string): TextPart[] {
  const parts: TextPart[] = []
  let last = 0
  for (const match of text.matchAll(/\[(\d+)\]/g)) {
    const index = match.index ?? 0
    if (index > last) parts.push({ kind: 'text', value: text.slice(last, index) })
    parts.push({ kind: 'citation', rank: Number(match[1]) })
    last = index + match[0].length
  }
  if (last < text.length) parts.push({ kind: 'text', value: text.slice(last) })
  return parts
}

export function formatMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return '—'
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`
}
