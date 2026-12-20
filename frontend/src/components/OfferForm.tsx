import { useState } from 'react'

const MIN_CHARS = 30
const MAX_CHARS = 20_000

const EXAMPLES = {
  suspecte: 'Work from home and earn 5000 dollars a week. No experience needed. Pay a small registration fee on WhatsApp to start today.',
  legitime: 'We are hiring a Senior Python Developer for our Berlin office. You will design REST APIs with FastAPI and PostgreSQL, mentor two junior engineers and take part in code reviews. Requirements: 5 years of Python experience, good knowledge of Docker and CI/CD. We offer a permanent contract, health insurance and 30 days of paid leave.',
}

interface Props {
  streaming: boolean
  onAnalyze: (text: string) => void
  onStop: () => void
}

export function OfferForm({ streaming, onAnalyze, onStop }: Props) {
  const [text, setText] = useState('')
  const length = text.trim().length
  const tooShort = length > 0 && length < MIN_CHARS

  return (
    <form className="card offer-form" onSubmit={(e) => { e.preventDefault(); if (length >= MIN_CHARS) onAnalyze(text) }}>
      <label htmlFor="offer">Collez l'offre d'emploi à vérifier</label>
      <textarea
        id="offer"
        value={text}
        maxLength={MAX_CHARS}
        rows={7}
        placeholder="Titre, description, conditions, contact…"
        onChange={(e) => setText(e.target.value)}
        disabled={streaming}
      />
      <div className="form-row">
        <span className={tooShort ? 'hint warn' : 'hint'}>
          {tooShort ? `Encore ${MIN_CHARS - length} caractères au minimum` : `${length} caractères`}
        </span>
        <span className="examples">
          Exemples :
          <button type="button" className="link" onClick={() => setText(EXAMPLES.suspecte)} disabled={streaming}>offre suspecte</button>
          <button type="button" className="link" onClick={() => setText(EXAMPLES.legitime)} disabled={streaming}>offre légitime</button>
        </span>
        {/* Des `key` différentes : React crée un nouveau bouton au lieu de transformer « Arrêter »
            en bouton d'envoi pendant le clic (sinon le clic sur Arrêter relancerait une analyse). */}
        {streaming ? (
          <button key="stop" type="button" className="btn stop" onClick={(e) => { e.preventDefault(); onStop() }}>
            ■ Arrêter
          </button>
        ) : (
          <button key="submit" type="submit" className="btn" disabled={length < MIN_CHARS}>Analyser</button>
        )}
      </div>
    </form>
  )
}
