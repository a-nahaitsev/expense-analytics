import { useAuth0 } from '@auth0/auth0-react'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransactions } from '../api'
import AuthGate from '../AuthGate'

vi.mock('@auth0/auth0-react', () => ({ useAuth0: vi.fn() }))

const loginWithRedirect = vi.fn()

function auth(isAuthenticated: boolean, user?: { email?: string; name?: string }) {
  vi.mocked(useAuth0).mockReturnValue({
    isLoading: false,
    isAuthenticated,
    user,
    loginWithRedirect,
    logout: vi.fn(),
    getAccessTokenSilently: vi.fn().mockResolvedValue('token-123'),
  } as unknown as ReturnType<typeof useAuth0>)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('AuthGate', () => {
  it('hides the dashboard until the user logs in', async () => {
    auth(false)
    render(<AuthGate>secret ledger</AuthGate>)

    expect(screen.queryByText('secret ledger')).toBeNull()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Log in' }))
    expect(loginWithRedirect).toHaveBeenCalled()
  })

  it('opens the registration form from the Sign up button', async () => {
    auth(false)
    render(<AuthGate>secret ledger</AuthGate>)

    await userEvent.setup().click(screen.getByRole('button', { name: 'Sign up' }))
    expect(loginWithRedirect).toHaveBeenLastCalledWith({
      authorizationParams: { screen_hint: 'signup' },
    })
  })

  it('shows the signed-in email next to Log out', () => {
    auth(true, { email: 'ann@example.com', name: 'Ann' })
    render(<AuthGate>secret ledger</AuthGate>)

    const logOut = screen.getByRole('button', { name: 'Log out' })
    expect(logOut.parentElement?.textContent).toContain('ann@example.com')
  })

  it('sends the token with API requests after login', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(new Response('[]'))
    vi.stubGlobal('fetch', fetchMock)
    auth(true)
    render(<AuthGate>secret ledger</AuthGate>)

    await fetchTransactions({ category: '', dateFrom: '', dateTo: '' })

    const headers = fetchMock.mock.calls[0][1]!.headers as Headers
    expect(headers.get('Authorization')).toBe('Bearer token-123')
  })
})
