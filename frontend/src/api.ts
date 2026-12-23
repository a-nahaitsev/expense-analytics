export type Transaction = {
  id: number
  booked_on: string
  description: string
  amount: number
  category: string
}

export type CategorySummary = {
  category: string
  total: number
  count: number
  income: number
  spent: number
  spent_count: number
}

export type ImportResult = {
  imported: number
  skipped_duplicates: number
  rejected: number
}

export type Filters = {
  category: string
  dateFrom: string
  dateTo: string
  search?: string
}

// How many rows the table shows at once.
export const PAGE_SIZE = 100

const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

type TokenProvider = () => Promise<string>

let tokenProvider: TokenProvider | null = null

export function setTokenProvider(provider: TokenProvider | null): void {
  tokenProvider = provider
}

// fetch that adds the Auth0 access token once the user is logged in.
async function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  if (!tokenProvider) return fetch(url, init)
  const headers = new Headers(init.headers)
  headers.set('Authorization', `Bearer ${await tokenProvider()}`)
  return fetch(url, { ...init, headers })
}

function filterParams(filters: Filters): URLSearchParams {
  const params = new URLSearchParams()
  if (filters.category) params.set('category', filters.category)
  if (filters.search) params.set('search', filters.search)
  if (filters.dateFrom) params.set('date_from', filters.dateFrom)
  if (filters.dateTo) params.set('date_to', filters.dateTo)
  return params
}

async function readError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string }
    return body.detail ?? `Request failed with status ${response.status}`
  } catch {
    return `Request failed with status ${response.status}`
  }
}

export async function fetchTransactions(filters: Filters, offset = 0): Promise<Transaction[]> {
  const params = filterParams(filters)
  params.set('limit', String(PAGE_SIZE))
  params.set('offset', String(offset))
  const response = await apiFetch(`${API_URL}/transactions?${params}`)
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as Transaction[]
}

export async function fetchSummary(filters: Filters): Promise<CategorySummary[]> {
  const encoded = filterParams(filters).toString()
  const suffix = encoded ? `?${encoded}` : ''
  const response = await apiFetch(`${API_URL}/summary/by-category${suffix}`)
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as CategorySummary[]
}

export async function deleteTransactions(): Promise<{ deleted: number }> {
  const response = await apiFetch(`${API_URL}/transactions`, { method: 'DELETE' })
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as { deleted: number }
}

export async function importCsv(file: File): Promise<ImportResult> {
  const body = new FormData()
  body.append('file', file)
  const response = await apiFetch(`${API_URL}/imports`, {
    method: 'POST',
    body,
  })
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as ImportResult
}
