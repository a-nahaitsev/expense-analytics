import { useAuth0 } from '@auth0/auth0-react'
import { useLayoutEffect, type ReactNode } from 'react'
import { setTokenProvider } from './api'
import DashboardSkeleton from './DashboardSkeleton'

// Shows the dashboard only to a logged-in user.
export default function AuthGate({ children }: { children: ReactNode }) {
  const {
    isLoading,
    isAuthenticated,
    user,
    error,
    loginWithRedirect,
    logout,
    getAccessTokenSilently,
  } = useAuth0()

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
      <div className="landing">
        <DashboardSkeleton />
        <main className="landing-overlay">
          <div className="auth-popup">
            <h1>Expense Analytics</h1>
            {error ? <p className="banner error">{error.message}</p> : null}
            <div className="auth-popup-actions">
              <button
                className="btn btn-primary"
                type="button"
                onClick={() => void loginWithRedirect()}
              >
                Log in
              </button>
              <button
                className="btn btn-ghost"
                type="button"
                onClick={() =>
                  void loginWithRedirect({ authorizationParams: { screen_hint: 'signup' } })
                }
              >
                Sign up
              </button>
            </div>
          </div>
        </main>
      </div>
    )
  }

  const userLabel = user?.email || user?.name

  return (
    <>
      <div className="auth-bar">
        {userLabel ? <span className="auth-user">{userLabel}</span> : null}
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
