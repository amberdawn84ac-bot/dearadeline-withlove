'use client'

import { useState, useEffect } from 'react'
import { supabase } from './supabase'
import { getSessionStatus, clearLegacyAuthTokens } from './auth-cookies'
import { ACCOUNT_CHANGE_KEY } from './account-session'

interface AuthUser { id: string; email: string | null }

// Public pricing only displays a Supabase parent when it matches the active
// verified Brain cookie. It must never silently replace a PIN learner cookie.
export function useAuth() {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let attempt = 0
    let closed = false
    clearLegacyAuthTokens()
    async function check(session: { user: { id: string; email?: string | null } } | null) {
      const current = ++attempt
      const active = session ? await getSessionStatus() : null
      if (closed || attempt !== current) return
      setUser(session && active === session.user.id ? { id: session.user.id, email: session.user.email ?? null } : null)
      setLoading(false)
    }
    const refresh = () => { void supabase.auth.getSession().then(({ data }) => check(data.session)).catch(() => check(null)) }
    refresh()
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => { void check(session) })
    const storage = (event: StorageEvent) => { if (event.key === ACCOUNT_CHANGE_KEY) refresh() }
    window.addEventListener('storage', storage)
    return () => { closed = true; subscription.unsubscribe(); window.removeEventListener('storage', storage) }
  }, [])
  return { user, loading }
}
