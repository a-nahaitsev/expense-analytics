import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchSummary, fetchTransactions, importCsv, type Transaction } from '../api'
import App from '../App'

vi.mock('../api', () => ({
  fetchTransactions: vi.fn(),
  fetchSummary: vi.fn(),
  importCsv: vi.fn(),
}))

const rows: Transaction[] = [
  { id: 1, booked_on: '2026-01-02', description: 'Salary payroll', amount: 3000, category: 'Income' },
  { id: 2, booked_on: '2026-01-05', description: 'Lidl supermarket', amount: -60, category: 'Groceries' },
  { id: 3, booked_on: '2026-01-06', description: 'Starbucks coffee', amount: -5, category: 'Dining' },
]

beforeEach(() => {
  // jsdom has no layout engine; the chart container only needs this to exist.
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
  vi.mocked(fetchTransactions).mockResolvedValue(rows)
  vi.mocked(fetchSummary).mockResolvedValue([])
})

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
  vi.unstubAllGlobals()
})

// The text of one of the four summary cards at the top.
function kpi(label: string): string {
  const title = screen.getAllByText(label, { selector: '.kpi span' })[0]
  return title.parentElement!.querySelector('strong')!.textContent!
}

async function renderLoaded() {
  render(<App />)
  await screen.findByText('3 transactions loaded.')
}

describe('App', () => {
  it('shows totals for the loaded transactions', async () => {
    await renderLoaded()

    expect(kpi('Income')).toBe('$3,000.00')
    expect(kpi('Spending')).toBe('$65.00')
    expect(kpi('Net')).toBe('$2,935.00')
    expect(kpi('Transactions')).toBe('3')
  })

  it('search narrows the table and totals, reset restores them', async () => {
    const user = userEvent.setup()
    await renderLoaded()

    await user.type(screen.getByPlaceholderText('Merchant or description'), 'LIDL')

    const table = screen.getByRole('table')
    expect(within(table).getByText('Lidl supermarket')).toBeTruthy()
    expect(within(table).queryByText('Starbucks coffee')).toBeNull()
    expect(kpi('Spending')).toBe('$60.00')

    await user.click(screen.getByRole('button', { name: 'Reset' }))
    expect(kpi('Spending')).toBe('$65.00')
  })

  it('reloads data when a category is picked', async () => {
    const user = userEvent.setup()
    await renderLoaded()

    await user.click(screen.getByRole('button', { name: 'Dining' }))

    await waitFor(() =>
      expect(fetchTransactions).toHaveBeenLastCalledWith(
        expect.objectContaining({ category: 'Dining' }),
      ),
    )
  })

  it('asks for a file before importing', async () => {
    const user = userEvent.setup()
    await renderLoaded()

    await user.click(screen.getByRole('button', { name: 'Import CSV' }))

    expect(screen.getByText('Choose a CSV file first.')).toBeTruthy()
    expect(importCsv).not.toHaveBeenCalled()
  })

  it('imports the chosen file and reports the result', async () => {
    const user = userEvent.setup()
    vi.mocked(importCsv).mockResolvedValue({ imported: 2, skipped_duplicates: 1, rejected: 3 })
    await renderLoaded()

    await user.upload(screen.getByLabelText('Choose file'), new File(['x'], 'bank.csv', { type: 'text/csv' }))
    await user.click(screen.getByRole('button', { name: 'Import CSV' }))

    await screen.findByText('Imported 2 rows. Skipped 1 duplicates. Rejected 3 invalid rows.')
  })

  it('shows the error when loading fails', async () => {
    vi.mocked(fetchTransactions).mockRejectedValue(new Error('API is down'))
    render(<App />)

    expect(await screen.findByText('API is down')).toBeTruthy()
  })
})
