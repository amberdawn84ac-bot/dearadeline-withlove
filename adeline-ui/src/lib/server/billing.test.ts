// @vitest-environment node
import { afterEach, describe, expect, it, vi } from 'vitest'
import { NextRequest } from 'next/server'
import { billingOwner, sendBillingEvent, billingSyncSecret } from './billing'

afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs() })
const signedRequest = (account = 'parent') => new NextRequest('https://dearadeline.co/api/stripe/portal', {
  headers: { cookie: 'auth_token=local-test-bearer', 'x-test-account': account },
})

describe('billing access boundary', () => {
  it('rejects an unauthenticated billing request without contacting Brain', async () => {
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    await expect(billingOwner(new NextRequest('https://dearadeline.co/api/stripe/portal'), 'other'))
      .rejects.toMatchObject({ status: 401 })
    expect(fetch).not.toHaveBeenCalled()
  })
  it('requires verified parent identity and exact account ownership', async () => {
    const fetch = vi.fn().mockImplementation(() => Promise.resolve(Response.json({ user_id: 'parent', role: 'PARENT' })))
    vi.stubGlobal('fetch', fetch)
    await expect(billingOwner(signedRequest(), 'other')).rejects.toMatchObject({ status: 403 })
    await expect(billingOwner(signedRequest(), 'parent')).resolves.toMatchObject({ id: 'parent' })
    fetch.mockImplementation(() => Promise.resolve(Response.json({ user_id: 'parent', role: 'STUDENT' })))
    await expect(billingOwner(signedRequest(), 'parent')).rejects.toMatchObject({ status: 403 })
  })
  it('does not acknowledge a failed Stripe relay or send without configuration', async () => {
    vi.stubEnv('STRIPE_BRAIN_SYNC_SECRET', '')
    const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 503 }))
    vi.stubGlobal('fetch', fetch)
    expect(() => billingSyncSecret()).toThrow()
    await expect(sendBillingEvent('cancel', { stripe_subscription_id: 'sub_test' })).rejects.toMatchObject({ status: 503 })
    expect(fetch).not.toHaveBeenCalled()
    vi.stubEnv('STRIPE_BRAIN_SYNC_SECRET', 'disposable-billing-test-secret-123456789')
    await expect(sendBillingEvent('cancel', { stripe_subscription_id: 'sub_test' })).rejects.toMatchObject({ status: 503 })
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/subscriptions/cancel'), expect.objectContaining({
      method: 'POST', headers: expect.objectContaining({ 'X-Adeline-Billing-Sync': 'disposable-billing-test-secret-123456789' }),
    }))
    fetch.mockResolvedValueOnce(new Response(null, { status: 200 }))
    await expect(sendBillingEvent('cancel', { stripe_subscription_id: 'sub_test' })).resolves.toBeUndefined()
  })
})
