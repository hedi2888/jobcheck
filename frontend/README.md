# Frontend JobCheck — React (Vite) + TypeScript

Interface où le candidat colle une offre d'emploi et suit l'analyse en direct.

| Élément | Fichier |
| --- | --- |
| Lecture du flux SSE (POST + `fetch`, morceau par morceau) | `src/api/sse.ts` |
| Hook `useChatStream` : démarrage, accumulation des événements, bouton Stop (`AbortController`) | `src/hooks/useChatStream.ts` |
| Jauge de risque (vert / ambre / rouge) et signaux d'alerte | `src/components/RiskGauge.tsx` |
| Explication en streaming, citations [1] [2] cliquables | `src/components/Explanation.tsx` |
| Tiroir des offres similaires (étiquette, extrait, scores) | `src/components/SourceDrawer.tsx` |
| Barre de télémétrie : premier mot (TTFT), durée de chaque étape | `src/components/TelemetryBar.tsx` |
| Historique de la session | `src/components/HistoryPanel.tsx` |

## Lancer en développement

Prérequis : Node.js 20 ou plus, l'API (port 8000) et le microservice IA (port 8001) démarrés.

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

En développement, Vite relaie `/api` vers `http://localhost:8000` (voir `vite.config.ts`).

## Qualité

```bash
npm test           # tests Vitest (lecture SSE, citations, couleurs, durées)
npm run build      # vérification TypeScript strict + build de production
npm run lint       # oxlint
```
