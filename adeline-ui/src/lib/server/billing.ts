import 'server-only'
import { NextRequest } from 'next/server'
import { AUTH_COOKIE_NAME, expectedAccountMismatch, EXPECTED_ACCOUNT_HEADER } from '@/lib/server/session-cookie'
import { resolveBrainBaseUrl } from '@/lib/server/brain-url'

export class BillingError extends Error {
  constructor(message: string, public status: number) { super(message) }
}

/** Verify the cookie with Brain; never trust a client-supplied account or email. */
export async function billingOwner(req: NextRequest, claimed: unknown) {
  const token = req.cookies.get(AUTH_COOKIE_NAME)?.value
  if (!token) throw new BillingError('Sign in as a parent to manage billing.', 401)
  if (expectedAccountMismatch(req.headers.get(EXPECTED_ACCOUNT_HEADER), token)) {
    throw new BillingError('Your active account changed. Please sign in again.', 409)
  }
  const response = await fetch(resolveBrainBaseUrl() + '/brain/auth/dashboard', {
    headers: { Authorization: 'Bearer ' + token }, cache: 'no-store',
  })
  if (!response.ok) throw new BillingError('Could not verify your billing account.',
    response.status === 401 || response.status === 403 ? response.status : 503)
  const identity = await response.json()
  if (identity.role !== 'PARENT' || typeof identity.user_id !== 'string') {
    throw new BillingError('Only a parent account can manage subscriptions.', 403)
  }
  if (claimed !== identity.user_id) throw new BillingError('Billing account does not match your session.', 403)
  return { id: identity.user_id as string, token }
}

export function billingSyncSecret() {
  const secret = process.env.STRIPE_BRAIN_SYNC_SECRET || ''
  if (secret.length < 32) throw new BillingError('Billing synchronization is not configured.', 503)
  return secret
}

export async function sendBillingEvent(path: 'upsert' | 'cancel', data: object) {
  const response = await fetch(resolveBrainBaseUrl() + '/subscriptions/' + path, {
    method: 'POST', cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-Adeline-Billing-Sync': billingSyncSecret() },
    body: JSON.stringify(data),
  })
  // Stripe must retry failed synchronization. Never acknowledge a failed write.
  if (!response.ok) throw new BillingError('Billing synchronization failed.', 503)
}

export async function billingSubscription(owner: {id: string; token: string}) {
  const response = await fetch(resolveBrainBaseUrl() + '/subscriptions/' + encodeURIComponent(owner.id), {
    headers: { Authorization: 'Bearer ' + owner.token }, cache: 'no-store',
  })
  if (!response.ok) throw new BillingError('Could not verify your current subscription.', 503)
  return await response.json()
}
