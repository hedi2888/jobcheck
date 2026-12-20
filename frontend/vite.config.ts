import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// En développement, /api est relayé vers l'API FastAPI (port 8000) : pas de souci de CORS.
// 127.0.0.1 et non localhost : sous Windows, Node résout localhost en IPv6 (::1),
// alors qu'uvicorn n'écoute qu'en IPv4 (127.0.0.1) -> ECONNREFUSED.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
