import { useAuth0 } from '@auth0/auth0-react'
import { useLayoutEffect, type ReactNode } from 'react'
import { setTokenProvider } from './api'

// Shows the dashboard only to a logged-in user.
export default function AuthGate({ children }: { children: ReactNode }) {
  const { isLoading, isAuthenticated, error, loginWithRedirect, logout, getAccessTokenSilently } =
    useAuth0()

  // A layout effect runs before the dashboard's first request.
  useLayoutEffect(() => {
    setTokenProvider(async () => {
      const token = await getAccessTokenSilently()
      if (!token) throw new Error('Please log in again.')
      return token
    })
    return () => setTokenProvider(null)
  }, [getAccessTokenSilently])

  if (isLoading) return <div className="auth-screen">Loading…</div>

  if (!isAuthenticated) {
    return (
      <div className="auth-screen">
        <h1>Expense Analytics</h1>
        {error ? <p className="banner error">{error.message}</p> : null}
        <button className="btn btn-primary" type="button" onClick={() => void loginWithRedirect()}>
          Log in
        </button>
        <button
          className="btn btn-ghost"
          type="button"
          onClick={() => void loginWithRedirect({ authorizationParams: { screen_hint: 'signup' } })}
        >
          Sign up
        </button>
      </div>
    )
  }

  return (
    <>
      <div className="auth-bar">
        <button
          className="btn btn-ghost"
          type="button"
          onClick={() => void logout({ logoutParams: { returnTo: window.location.origin } })}
        >
          Log out
        </button>
      </div>
      {children}
    </>
  )
}
