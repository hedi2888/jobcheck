// Types alignés sur les DTOs Pydantic de l'API (backend/app/schemas.py).

export type RiskLevel = 'faible' | 'moyen' | 'eleve'

export interface Signal {
  code: string
  label: string
  weight: number
  evidence: string
}

export interface Source {
  rank: number
  job_id: number
  fraudulent: boolean
  excerpt: string
  dense_score: number | null
  sparse_score: number | null
  rrf_score: number | null
  rerank_score: number | null
}

export interface Verdict {
  risk_score: number
  risk_level: RiskLevel
  signals: Signal[]
}

export interface Metadata {
  retrieval_ms?: number
  scoring_ms?: number
  llm_ms?: number
  total_ms?: number
  ttft_ms?: number | null
  model?: string
  rag_mode?: string
  invalid_citations?: number[]
}

// Un événement du flux SSE : le champ `type` dit comment lire `data`.
export type StreamEvent =
  | { type: 'sources'; data: Source[] }
  | { type: 'verdict'; data: Verdict }
  | { type: 'token'; data: string }
  | { type: 'error'; data: string }
  | { type: 'metadata'; data: Metadata }
  | { type: 'done'; data?: { analysis_id?: string } }

export interface HistoryItem {
  id: string
  excerpt: string
  risk_score: number | null
  risk_level: RiskLevel | null
  status: string
  created_at: string
}
