import { publishAccountChange, withAuthSessionLock } from './account-session';

/**
 * Cookie-based authentication utilities for production-grade security.
 *
 * These functions manage HttpOnly, Secure, SameSite cookies containing
 * JWT tokens. This eliminates localStorage-based token storage which is
 * vulnerable to XSS attacks.
 *
 * Cookie properties (set by the Next.js session route, not the Brain proxy):
 * - HttpOnly: Prevents JavaScript access (XSS protection)
 * - Secure: HTTPS only
 * - SameSite=Lax: CSRF protection while allowing top-level navigation
 * - Path=/: Sent with both UI and /brain API requests
 * - Max-Age=7 days
 */

const AUTH_COOKIE_ENDPOINT = '/api/auth-session'

/**
 * Set auth cookie after successful Supabase login/signup.
 *
 * @param token - Supabase JWT access token
 * @throws Error if cookie cannot be set
 */
export async function setAuthCookie(token: string): Promise<void> {
  const response = await withAuthSessionLock(() => fetch(AUTH_COOKIE_ENDPOINT, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ token }),
    credentials: 'include', // Important: sends/receives cookies
    cache: 'no-store',
  }))

  if (!response.ok) {
    console.error('[Auth] Failed to set auth cookie', response.status)
    throw new Error(response.status === 503
      ? 'Account service is temporarily unavailable. Please try again in a moment.'
      : 'Could not start your family session. Please try signing in again.')
  }
  publishAccountChange();
}

/**
 * Clear auth cookie on logout.
 */
export async function clearAuthCookie(): Promise<void> {
  const response = await fetch(AUTH_COOKIE_ENDPOINT, {
    method: 'DELETE', credentials: 'include', cache: 'no-store',
  });
  if (!response.ok) throw new Error('Sign-out could not be confirmed. Try again.');
}

/**
 * Check if user has valid session (via cookie).
 *
 * @returns User ID if authenticated, null otherwise
 */
export async function getSessionStatus(): Promise<string | null> {
  try {
    const response = await fetch(AUTH_COOKIE_ENDPOINT, {
      method: 'GET',
      credentials: 'include', cache: 'no-store',
    })

    if (!response.ok) {
      return null
    }

    const data = await response.json()
    return data.user_id || null
  } catch {
    return null
  }
}

/**
 * Clear any legacy localStorage auth tokens.
 * Call this once on app startup to migrate users from localStorage to cookies.
 */
export function clearLegacyAuthTokens(): void {
  if (typeof window === 'undefined') return
  
  // Remove old auth_token from localStorage
  const legacyToken = localStorage.getItem('auth_token')
  if (legacyToken) {
    localStorage.removeItem('auth_token')
    console.log('[Auth] Migrated from localStorage to cookies')
  }
}
