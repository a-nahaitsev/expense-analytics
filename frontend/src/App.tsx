import { useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  PAGE_SIZE,
  deleteTransactions,
  fetchSummary,
  fetchTransactions,
  importCsv,
  type CategorySummary,
  type Filters,
  type Transaction,
} from './api'
import './App.css'

const CATEGORIES = [
  'Groceries',
  'Transport',
  'Rent',
  'Utilities',
  'Dining',
  'Shopping',
  'Health',
  'Sports',
  'Income',
  'Other',
]

const CATEGORY_COLORS: Record<string, string> = {
  Groceries: '#2f7d4a',
  Transport: '#3b6ea5',
  Rent: '#8a4b2f',
  Utilities: '#b8860b',
  Dining: '#c05621',
  Shopping: '#6b4c9a',
  Health: '#b42318',
  Sports: '#0f766e',
  Income: '#1f6b4a',
  Other: '#6b645b',
}

const emptyFilters: Filters = {
  category: '',
  dateFrom: '',
  dateTo: '',
}

function money(value: number): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
  }).format(value)
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date(`${value}T00:00:00`))
}

function App() {
  const [filters, setFilters] = useState<Filters>(emptyFilters)
  const [search, setSearch] = useState('')
  // The search text that is sent to the API, a moment after the typing stops.
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  // Bumped after the data changes, to load it again.
  const [version, setVersion] = useState(0)
  const [transactions, setTransactions] = useState<Transaction[]>([])
  const [summary, setSummary] = useState<CategorySummary[]>([])
  const [loaded, setLoaded] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  // Result of the last import or delete, shown until the view changes.
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const latestRequest = useRef(0)

  useEffect(() => {
    const timer = setTimeout(() => {
      const next = search.trim()
      if (next === query) return
      setQuery(next)
      setPage(0)
      setNotice('')
    }, 300)
    return () => clearTimeout(timer)
  }, [search, query])

  useEffect(() => {
    async function load() {
      // A slow earlier request must not overwrite the answer to a newer one.
      const request = ++latestRequest.current
      setLoading(true)
      setError('')
      try {
        const nextFilters = { ...filters, search: query }
        const [nextTransactions, nextSummary] = await Promise.all([
          fetchTransactions(nextFilters, page * PAGE_SIZE),
          fetchSummary(nextFilters),
        ])
        if (request !== latestRequest.current) return
        setTransactions(nextTransactions)
        setSummary(nextSummary)
        setLoaded(true)
      } catch (err) {
        if (request !== latestRequest.current) return
        setError(err instanceof Error ? err.message : 'Could not load dashboard data.')
      }
      setLoading(false)
    }
    void load()
  }, [filters, query, page, version])

  function changeFilters(change: Partial<Filters>) {
    setFilters((current) => ({ ...current, ...change }))
    setPage(0)
    setNotice('')
  }

  function changePage(next: number) {
    setPage(next)
    setNotice('')
  }

  function reload(message: string) {
    setNotice(message)
    setPage(0)
    setVersion((current) => current + 1)
  }

  async function runImport(nextFile: File) {
    setLoading(true)
    setError('')
    try {
      const result = await importCsv(nextFile)
      reload(
        `Imported ${result.imported} rows. Skipped ${result.skipped_duplicates} duplicates. Rejected ${result.rejected} invalid rows.`,
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Import failed.')
      setLoading(false)
    }
  }

  async function onDeleteData() {
    if (!window.confirm('Delete all your transactions? This cannot be undone.')) return
    setLoading(true)
    setError('')
    try {
      const result = await deleteTransactions()
      reload(`Deleted ${result.deleted} transaction${result.deleted === 1 ? '' : 's'}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete your data.')
      setLoading(false)
    }
  }

  async function onImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) {
      setError('Choose a CSV file first.')
      return
    }
    await runImport(file)
  }

  async function onImportSample() {
    setLoading(true)
    setError('')
    try {
      const response = await fetch('/sample_transactions.csv')
      if (!response.ok) throw new Error('Could not load the sample CSV.')
      const blob = await response.blob()
      const sampleFile = new File([blob], 'sample_transactions.csv', { type: 'text/csv' })
      await runImport(sampleFile)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sample import failed.')
      setLoading(false)
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setDragging(false)
    const dropped = event.dataTransfer.files[0]
    if (!dropped) return
    setFile(dropped)
    void runImport(dropped)
  }

  // Totals and the chart come from the API, which counts every matching row.
  const chartData = summary
    .filter((row) => row.spent_count > 0 && row.category !== 'Income')
    .map((row) => ({ category: row.category, spent: row.spent, count: row.spent_count }))
    .sort((a, b) => b.spent - a.spent)

  const total = summary.reduce((sum, row) => sum + row.count, 0)
  const spent = summary.reduce((sum, row) => sum + row.spent, 0)
  const income = summary.reduce((sum, row) => sum + row.income, 0)
  const net = income - spent
  const hasActiveFilters = Boolean(filters.category || filters.dateFrom || filters.dateTo || search)
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const status =
    notice ||
    (!loaded
      ? 'Import a bank CSV to populate the ledger.'
      : total === 0
        ? 'No transactions match the current filters.'
        : `${total} transaction${total === 1 ? '' : 's'} loaded.`)

  return (
    <div className="shell">
      <header className="topbar">
        <div>
          <p className="brand-kicker">Personal ledger</p>
          <h1>Expense Analytics</h1>
          <p>See where money goes. Import a CSV, filter the month, and scan spending by category.</p>
        </div>
        <div className="top-actions">
          <button className="btn btn-ghost" type="button" onClick={() => void onImportSample()} disabled={loading}>
            Load sample
          </button>
        </div>
      </header>

      <div className="layout">
        <section className="kpis">
          <article className="kpi income">
            <span>Income</span>
            <strong>{money(income)}</strong>
          </article>
          <article className="kpi spent">
            <span>Spending</span>
            <strong>{money(spent)}</strong>
          </article>
          <article className="kpi">
            <span>Net</span>
            <strong>{money(net)}</strong>
          </article>
          <article className="kpi">
            <span>Transactions</span>
            <strong>{total}</strong>
          </article>
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Import statement</h2>
            <p className="hint">CSV columns: date, description, amount</p>
          </div>
          <form onSubmit={onImport}>
            <div
              className={`dropzone${dragging ? ' active' : ''}`}
              onDragOver={(event) => {
                event.preventDefault()
                setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <p>
                {file
                  ? `Selected: ${file.name}`
                  : 'Drop a CSV here, or choose a file from your bank export.'}
              </p>
              <div className="drop-actions">
                <label className="btn btn-ghost">
                  Choose file
                  <input
                    type="file"
                    accept=".csv,text/csv"
                    onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                  />
                </label>
                <button className="btn btn-primary" type="submit" disabled={loading}>
                  {loading ? 'Working…' : 'Import CSV'}
                </button>
              </div>
            </div>
          </form>
          {error ? <p className="banner error">{error}</p> : <p className="banner">{status}</p>}
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Filters</h2>
            {hasActiveFilters ? (
              <button
                className="btn btn-ghost"
                type="button"
                onClick={() => {
                  changeFilters(emptyFilters)
                  setSearch('')
                  setQuery('')
                }}
              >
                Reset
              </button>
            ) : null}
          </div>
          <div className="toolbar">
            <label>
              Search
              <input
                type="search"
                placeholder="Merchant or description"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </label>
            <label>
              From
              <input
                type="date"
                value={filters.dateFrom}
                onChange={(event) => changeFilters({ dateFrom: event.target.value })}
              />
            </label>
            <label>
              To
              <input
                type="date"
                value={filters.dateTo}
                onChange={(event) => changeFilters({ dateTo: event.target.value })}
              />
            </label>
          </div>
          <div className="chips">
            <button
              type="button"
              className={`chip${filters.category === '' ? ' active' : ''}`}
              onClick={() => changeFilters({ category: '' })}
            >
              All
            </button>
            {CATEGORIES.map((category) => (
              <button
                key={category}
                type="button"
                className={`chip${filters.category === category ? ' active' : ''}`}
                onClick={() => changeFilters({ category })}
              >
                {category}
              </button>
            ))}
          </div>
        </section>

        <section className="split">
          <article className="card">
            <div className="card-head">
              <h2>Spending by category</h2>
              <p className="hint">Expenses only</p>
            </div>
            {chartData.length === 0 ? (
              <div className="empty">No expense totals to chart yet.</div>
            ) : (
              <div className="chart">
                <ResponsiveContainer width="100%" height={340}>
                  <BarChart data={chartData} layout="vertical" margin={{ left: 16, right: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#eadfce" />
                    <XAxis type="number" tickFormatter={(value) => `$${value}`} />
                    <YAxis type="category" dataKey="category" width={90} />
                    <Tooltip formatter={(value) => money(Number(value ?? 0))} />
                    <Bar dataKey="spent" radius={[0, 8, 8, 0]} barSize={22}>
                      {chartData.map((row) => (
                        <Cell key={row.category} fill={CATEGORY_COLORS[row.category] ?? '#1f6b4a'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </article>

          <article className="card">
            <div className="card-head">
              <h2>Breakdown</h2>
            </div>
            {chartData.length === 0 ? (
              <div className="empty">Nothing to break down.</div>
            ) : (
              <ul className="legend">
                {chartData.map((row) => (
                  <li key={row.category}>
                    <span
                      className="swatch"
                      style={{ background: CATEGORY_COLORS[row.category] ?? '#1f6b4a' }}
                    />
                    <span>
                      {row.category}
                      <br />
                      <small>{row.count === 1 ? '1 payment' : `${row.count} payments`}</small>
                    </span>
                    <strong>{money(row.spent)}</strong>
                  </li>
                ))}
              </ul>
            )}
          </article>
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Transactions</h2>
            <p className="hint">
              {transactions.length} of {total} shown
            </p>
            <button
              className="btn btn-ghost"
              type="button"
              onClick={() => void onDeleteData()}
              disabled={loading}
            >
              Delete my data
            </button>
          </div>
          {transactions.length === 0 ? (
            <div className="empty">
              {hasActiveFilters
                ? 'No rows match these filters.'
                : 'No transactions yet. Import a CSV to start the ledger.'}
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Description</th>
                    <th>Category</th>
                    <th className="amount">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {transactions.map((row) => (
                    <tr key={row.id}>
                      <td>{formatDate(row.booked_on)}</td>
                      <td>{row.description}</td>
                      <td>
                        <span className="badge">
                          <span
                            className="swatch"
                            style={{ background: CATEGORY_COLORS[row.category] ?? '#6b645b' }}
                          />
                          {row.category}
                        </span>
                      </td>
                      <td className={`amount ${row.amount < 0 ? 'expense' : 'income'}`}>
                        {money(row.amount)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {pageCount > 1 ? (
            <nav className="pager" aria-label="Transaction pages">
              <button
                className="btn btn-ghost"
                type="button"
                onClick={() => changePage(page - 1)}
                disabled={loading || page === 0}
              >
                Previous
              </button>
              <span>
                Page {page + 1} of {pageCount}
              </span>
              <button
                className="btn btn-ghost"
                type="button"
                onClick={() => changePage(page + 1)}
                disabled={loading || page + 1 >= pageCount}
              >
                Next
              </button>
            </nav>
          ) : null}
        </section>
      </div>
    </div>
  )
}

export default App
