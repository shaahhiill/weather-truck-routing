import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Send API calls to the local Django server, so the browser sees one address
// here just as it does in production.
const proxy = { '/api': 'http://127.0.0.1:8000' }

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
  test: { environment: 'jsdom' },
})
