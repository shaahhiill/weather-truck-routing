import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { App } from './App'
import type { Plan } from './api/types'
import { PLAN } from './test/plan'

// The map needs WebGL, which the test browser does not have.
vi.mock('./map/RouteMap', () => ({ default: () => null }))

type Answer = { status?: number; body: unknown }
let planAnswer: Answer

const fetchMock = vi.fn((path: string) => {
  const answer: Answer = path.startsWith('/api/geocode')
    ? { body: { places: [place('Springfield, Illinois'), place('Springfield, Ohio')] } }
    : planAnswer
  return Promise.resolve(new Response(JSON.stringify(answer.body), { status: answer.status ?? 200 }))
})

function place(name: string) {
  return { name, lat: 40, lon: -89 }
}

beforeEach(() => {
  planAnswer = { body: PLAN }
  Element.prototype.scrollIntoView = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
})

afterEach(() => {
  cleanup()
  fetchMock.mockClear()
  vi.unstubAllGlobals()
})

function planExampleTrip() {
  render(<App />)
  fireEvent.click(screen.getByRole('button', { name: 'Fill in an example' }))
  fireEvent.click(screen.getByRole('button', { name: 'Find routes' }))
}

function changedPlan(changes: Partial<Plan>): Answer {
  return { body: { ...PLAN, ...changes } }
}

it('picks a place with the keyboard', async () => {
  render(<App />)
  const from = screen.getByRole('combobox', { name: 'From' })
  fireEvent.focus(from)
  fireEvent.change(from, { target: { value: 'spring' } })
  await screen.findAllByRole('option')

  fireEvent.keyDown(from, { key: 'ArrowDown' })
  expect(screen.getByRole('option', { selected: true }).textContent).toBe('Springfield, Ohio')
  fireEvent.keyDown(from, { key: 'Enter' })

  expect(from).toHaveProperty('value', 'Springfield, Ohio')
  expect(screen.queryByRole('option')).toBeNull()
})

it('does not send an incomplete trip', () => {
  render(<App />)
  fireEvent.click(screen.getByRole('button', { name: 'Find routes' }))

  expect(screen.getByText('Choose a starting place from the list.')).toBeTruthy()
  expect(fetchMock).not.toHaveBeenCalled()
})

it('shows the recommendation, its reason and every route', async () => {
  planExampleTrip()
  expect(screen.getByText(/Finding routes and checking/)).toBeTruthy()

  const heading = await screen.findByRole('heading', { name: 'Take Route 1' })
  expect(document.activeElement).toBe(heading)
  expect(screen.getByText(PLAN.recommendation.reason)).toBeTruthy()
  expect(screen.getAllByRole('article')).toHaveLength(2)
  expect(screen.getAllByText('Recommended')).toHaveLength(1)
})

it('switches the checkpoint list when another route is chosen', async () => {
  planExampleTrip()
  fireEvent.click(await screen.findByRole('button', { name: 'Route 2' }))

  const section = screen.getByRole('region', { name: 'Checkpoints on Route 2' })
  expect(within(section).getByText('Severe')).toBeTruthy()
  expect(within(section).getByText('No forecast')).toBeTruthy()

  const mile = within(section).getByRole('button', { name: '25' })
  fireEvent.click(mile)
  expect(mile.getAttribute('aria-pressed')).toBe('true')
})

it('shows unknown miles only on routes that have them', async () => {
  planExampleTrip()
  await screen.findByRole('heading', { name: 'Take Route 1' })
  const [first, second] = screen.getAllByRole('article')

  expect(within(first!).queryByText('No forecast')).toBeNull()
  expect(within(second!).getByText('No forecast')).toBeTruthy()
  expect(within(second!).getByText('7.5 mi')).toBeTruthy()
})

it('moves through the forecast without calling the API', async () => {
  planExampleTrip()
  const slider = await screen.findByRole('slider', { name: 'Hours after departure' })
  const bar = within(screen.getByRole('region', { name: 'Weather forecast on the map' }))
  expect(bar.getByText('Route 1: truck at mile 0')).toBeTruthy()
  fetchMock.mockClear()

  fireEvent.change(slider, { target: { value: '0.5' } })
  // Waits, because the bar can appear just before it starts listening to the slider.
  expect(await bar.findByText('Route 1: truck at mile 30')).toBeTruthy()
  fireEvent.change(slider, { target: { value: '12' } })
  expect(bar.getByText('Route 1: arrived')).toBeTruthy()
  expect(slider.getAttribute('aria-valuetext')).toContain('Route 1: arrived')

  expect(fetchMock).not.toHaveBeenCalled()
})

it('explains the levels in the units of the chosen view', async () => {
  planExampleTrip()
  fireEvent.click(await screen.findByRole('radio', { name: 'Wind' }))
  expect(screen.getByText('35 to 45 mph')).toBeTruthy()

  fireEvent.click(screen.getByRole('radio', { name: 'Overall risk' }))
  expect(screen.queryByText('35 to 45 mph')).toBeNull()
})

it('says not to travel when every route is unsafe', async () => {
  planAnswer = changedPlan({
    recommendation: { ...PLAN.recommendation, do_not_depart: true, reason: 'Do not depart.' },
  })
  planExampleTrip()

  expect(await screen.findByRole('heading', { name: 'Do not travel on any route' })).toBeTruthy()
  expect(screen.getByText('Least bad')).toBeTruthy()
  expect(screen.queryByText('Recommended')).toBeNull()
})

it('puts notices and the forecast note next to the results', async () => {
  planAnswer = changedPlan({
    notices: ['These are car routes.'],
    recommendation: { ...PLAN.recommendation, forecast_note: 'Missing forecasts changed it.' },
  })
  planExampleTrip()

  expect(await screen.findByText('These are car routes.')).toBeTruthy()
  expect(screen.getByText('Missing forecasts changed it.')).toBeTruthy()
})

it('shows an API message and marks the field it is about', async () => {
  const message = 'The forecast only runs to January 13.'
  planAnswer = { status: 400, body: { message, fields: { departure: message } } }
  planExampleTrip()

  expect((await screen.findByRole('alert')).textContent).toContain(message)
  expect(screen.getByLabelText('Departure').getAttribute('aria-invalid')).toBe('true')
})

it('clears the last trip when a new one fails', async () => {
  planExampleTrip()
  fireEvent.click(await screen.findByRole('button', { name: 'Edit trip' }))
  planAnswer = { status: 503, body: { message: 'The weather service is busy.', fields: {} } }
  fireEvent.click(screen.getByRole('button', { name: 'Find routes' }))

  expect((await screen.findByRole('alert')).textContent).toContain('The weather service is busy.')
  expect(screen.queryByRole('article')).toBeNull()
  expect(screen.queryByRole('slider')).toBeNull()
})

it('explains a long wait', () => {
  vi.useFakeTimers()
  planExampleTrip()
  expect(screen.queryByText(/Still working/)).toBeNull()

  act(() => void vi.advanceTimersByTime(20_000))
  expect(screen.getByText(/Still working/)).toBeTruthy()
  vi.useRealTimers()
})

it('explains a network failure', async () => {
  fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
  planExampleTrip()

  expect((await screen.findByRole('alert')).textContent).toContain('Check your connection')
})
