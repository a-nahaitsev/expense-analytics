import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchSummary, fetchTransactions, importCsv } from '../api'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockReset()
  fetchMock.mockResolvedValue(new Response('[]'))
})
afterEach(() => vi.unstubAllGlobals())

function requestedUrl(): URL {
  return new URL(String(fetchMock.mock.calls[0][0]))
}

const noFilters = { category: '', dateFrom: '', dateTo: '' }
const allFilters = { category: 'Dining', dateFrom: '2026-01-01', dateTo: '2026-01-31' }

describe('api', () => {
  it('asks for the first page without filters', async () => {
    await fetchTransactions(noFilters)
    expect(requestedUrl().pathname).toBe('/transactions')
    expect(requestedUrl().search).toBe('?limit=100&offset=0')
  })

  it('sends all filters for transactions', async () => {
    await fetchTransactions({ ...allFilters, search: 'cafe' }, 200)
    expect(Object.fromEntries(requestedUrl().searchParams)).toEqual({
      category: 'Dining',
      date_from: '2026-01-01',
      date_to: '2026-01-31',
      search: 'cafe',
      limit: '100',
      offset: '200',
    })
  })

  it('sends the same filters for the summary', async () => {
    await fetchSummary(allFilters)
    expect(requestedUrl().pathname).toBe('/summary/by-category')
    expect(Object.fromEntries(requestedUrl().searchParams)).toEqual({
      category: 'Dining',
      date_from: '2026-01-01',
      date_to: '2026-01-31',
    })
  })

  it('uploads the file as form data', async () => {
    fetchMock.mockResolvedValue(new Response('{"imported":1}'))
    await importCsv(new File(['x'], 'bank.csv'))

    const [, init] = fetchMock.mock.calls[0]
    expect(init?.method).toBe('POST')
    const body = init!.body as FormData
    expect((body.get('file') as File).name).toBe('bank.csv')
  })

  it('shows the server error detail', async () => {
    fetchMock.mockResolvedValue(new Response('{"detail":"Bad CSV"}', { status: 400 }))
    await expect(importCsv(new File(['x'], 'a.csv'))).rejects.toThrow('Bad CSV')
  })

  it('falls back to the status code when the body is not JSON', async () => {
    fetchMock.mockResolvedValue(new Response('oops', { status: 500 }))
    await expect(fetchTransactions(noFilters)).rejects.toThrow('Request failed with status 500')
  })
})
