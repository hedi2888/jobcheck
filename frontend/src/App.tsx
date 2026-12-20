import { useState } from 'react'
import { Explanation } from './components/Explanation'
import { HistoryPanel } from './components/HistoryPanel'
import { OfferForm } from './components/OfferForm'
import { RiskGauge } from './components/RiskGauge'
import { SourceDrawer } from './components/SourceDrawer'
import { TelemetryBar } from './components/TelemetryBar'
import { useChatStream } from './hooks/useChatStream'
import { useSessionId } from './hooks/useSessionId'

export default function App() {
  const sessionId = useSessionId()
  const chat = useChatStream(sessionId)
  const [openRank, setOpenRank] = useState<number | null>(null)
  const started = chat.status !== 'idle'

  return (
    <div className="layout">
      <header className="top">
        <h1>JobCheck</h1>
        <p>Vérifiez une offre d'emploi avant d'y répondre : niveau de risque, signaux d'alerte et arnaques connues qui lui ressemblent.</p>
      </header>

      <main>
        <OfferForm
          streaming={chat.status === 'streaming'}
          onAnalyze={(text) => { setOpenRank(null); chat.start(text) }}
          onStop={chat.stop}
        />

        {started && (
          <div className="results">
            <RiskGauge verdict={chat.verdict} />
            <Explanation text={chat.explanation} status={chat.status} error={chat.error} onCite={setOpenRank} />
            {chat.sources.length > 0 && (
              <button type="button" className="btn secondary" onClick={() => setOpenRank(1)}>
                Voir les {chat.sources.length} offres similaires
              </button>
            )}
            <TelemetryBar metadata={chat.metadata} clientTtftMs={chat.clientTtftMs} />
          </div>
        )}

        <HistoryPanel sessionId={sessionId} refreshKey={chat.analysisId} />
      </main>

      <SourceDrawer sources={chat.sources} openRank={openRank} onClose={() => setOpenRank(null)} />

      <footer className="muted">
        JobCheck aide à repérer les signaux d'arnaque ; il ne garantit pas qu'une offre est sûre.
        Ne payez jamais pour obtenir un emploi.
      </footer>
    </div>
  )
}
