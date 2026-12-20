import { describe, expect, it } from 'vitest'
import { formatMs, levelColor, splitCitations } from './format'

describe('splitCitations', () => {
  it('transforme [1] et [2] en citations', () => {
    expect(splitCitations('Voir [1] et [2].')).toEqual([
      { kind: 'text', value: 'Voir ' },
      { kind: 'citation', rank: 1 },
      { kind: 'text', value: ' et ' },
      { kind: 'citation', rank: 2 },
      { kind: 'text', value: '.' },
    ])
  })

  it('laisse un texte sans citation intact', () => {
    expect(splitCitations('Aucun signal.')).toEqual([{ kind: 'text', value: 'Aucun signal.' }])
  })
})

describe('levelColor', () => {
  it('donne vert, ambre, rouge selon le niveau', () => {
    expect(levelColor('faible')).toBe('var(--green)')
    expect(levelColor('moyen')).toBe('var(--amber)')
    expect(levelColor('eleve')).toBe('var(--red)')
    expect(levelColor(null)).toBe('var(--muted)')
  })
})

describe('formatMs', () => {
  it('affiche les millisecondes puis les secondes', () => {
    expect(formatMs(90)).toBe('90 ms')
    expect(formatMs(1261)).toBe('1.3 s')
    expect(formatMs(null)).toBe('—')
  })
})
