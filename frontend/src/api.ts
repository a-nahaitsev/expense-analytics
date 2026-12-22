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
}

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

function queryString(filters: Filters): string {
  const params = new URLSearchParams()
  if (filters.category) params.set('category', filters.category)
  if (filters.dateFrom) params.set('date_from', filters.dateFrom)
  if (filters.dateTo) params.set('date_to', filters.dateTo)
  const encoded = params.toString()
  return encoded ? `?${encoded}` : ''
}

async function readError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string }
    return body.detail ?? `Request failed with status ${response.status}`
  } catch {
    return `Request failed with status ${response.status}`
  }
}

export async function fetchTransactions(filters: Filters): Promise<Transaction[]> {
  const response = await apiFetch(`${API_URL}/transactions${queryString(filters)}`)
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as Transaction[]
}

export async function fetchSummary(filters: Filters): Promise<CategorySummary[]> {
  const params = new URLSearchParams()
  if (filters.dateFrom) params.set('date_from', filters.dateFrom)
  if (filters.dateTo) params.set('date_to', filters.dateTo)
  const encoded = params.toString()
  const suffix = encoded ? `?${encoded}` : ''
  const response = await apiFetch(`${API_URL}/summary/by-category${suffix}`)
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as CategorySummary[]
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
