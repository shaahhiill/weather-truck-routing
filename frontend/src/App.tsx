import { useEffect, useState } from 'react'

type ApiStatus = 'checking' | 'connected' | 'unavailable'

const STATUS_TEXT: Record<ApiStatus, string> = {
  checking: 'Checking the route service…',
  connected: 'Route service connected.',
  unavailable: 'The route service is not responding.',
}

/** Setup-phase screen: proves the browser can reach Django through the proxy. */
export function App() {
  const [status, setStatus] = useState<ApiStatus>('checking')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/health', { signal: controller.signal })
      .then((response) => setStatus(response.ok ? 'connected' : 'unavailable'))
      .catch(() => {
        // An aborted request means the component was removed, not that the API failed.
        if (!controller.signal.aborted) setStatus('unavailable')
      })
    return () => controller.abort()
  }, [])

  return (
    <main>
      <h1>Weather-aware truck routing</h1>
      <p role="status">{STATUS_TEXT[status]}</p>
    </main>
  )
}
