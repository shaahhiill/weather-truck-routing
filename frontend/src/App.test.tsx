import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { App } from './App'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('says the service is connected when the health check passes', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{"status":"ok"}')))
  render(<App />)
  expect(await screen.findByText('Route service connected.')).toBeTruthy()
})

it.each([
  ['the server returns an error', () => Promise.resolve(new Response('', { status: 502 }))],
  ['the network fails', () => Promise.reject(new TypeError('Failed to fetch'))],
])('says the service is not responding when %s', async (_case, respond) => {
  vi.stubGlobal('fetch', vi.fn(respond))
  render(<App />)
  expect(await screen.findByText('The route service is not responding.')).toBeTruthy()
})
