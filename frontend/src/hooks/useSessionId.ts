// Identifiant de session du navigateur, pour retrouver son propre historique.

import { useState } from 'react'

const KEY = 'jobcheck.session_id'

export function useSessionId(): string {
  const [id] = useState(() => {
    try {
      const saved = localStorage.getItem(KEY)
      if (saved) return saved
      const fresh = crypto.randomUUID()
      localStorage.setItem(KEY, fresh)
      return fresh
    } catch {
      return crypto.randomUUID() // navigation privée : l'historique ne survivra pas au rechargement
    }
  })
  return id
}
