// @vitest-environment node
import { createHmac } from 'node:crypto'
import { NextRequest } from 'next/server'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { POST } from './route'

// Use Stripe's real local signature verification. Only network-capable calls
// are mocked, so no Stripe API, Brain, database, or actual payment is involved.
const boundary = vi.hoisted(() => ({ retrieve: vi.fn(), relay: vi.fn() }))
vi.mock('@/lib/stripe', async () => {
  const { default: Stripe } = await import('stripe')
  const sdk = new Stripe('sk_test_fixture_only')
  return {
    stripe: { webhooks: sdk.webhooks, subscriptions: { retrieve: boundary.retrieve } },
    STRIPE_PRICES: { STUDENT_MONTHLY: 'price_student_fixture', FAMILY_MONTHLY: 'price_family_fixture' },
  }
})
vi.mock('@/lib/server/billing', () => ({ sendBillingEvent: boundary.relay }))

const SECRET = 'whsec_local_fixture_never_a_real_secret'
const CURRENT_SUB = {
  id: 'sub_current_fixture', metadata: { userId: 'parent_fixture', tier: 'STUDENT' },
  customer: 'cus_fixture', status: 'trialing', current_period_end: 1_799_539_200,
  cancel_at_period_end: false, items: { data: [{ price: { id: 'price_family_fixture' } }] },
}
const staleEvent = {
  id: CURRENT_SUB.id, status: 'past_due',
  items: { data: [{ price: { id: 'price_student_fixture' } }] },
}

function signedRequest(type: string, object: Record<string, unknown>, options: {
  signature?: string | null; timestamp?: number; tamper?: boolean
} = {}) {
  const body = JSON.stringify({ id: 'evt_fixture', object: 'event', type, data: { object } })
  const time = options.timestamp ?? Math.floor(Date.now() / 1000)
  const digest = createHmac('sha256', SECRET).update(`${time}.${body}`).digest('hex')
  const header = options.signature === undefined ? `t=${time},v1=${digest}` : options.signature
  return new NextRequest('https://dearadeline.co/api/stripe/webhook', {
    method: 'POST',
    body: options.tamper ? body.replace('evt_fixture', 'evt_forged') : body,
    headers: header === null ? {} : { 'stripe-signature': header },
  })
}

beforeEach(() => {
  vi.stubEnv('STRIPE_WEBHOOK_SECRET', SECRET)
  boundary.retrieve.mockRejectedValue(new Error('No unconfigured subscription lookup allowed'))
  boundary.relay.mockResolvedValue(undefined)
})
afterEach(() => {
  vi.resetAllMocks()
  vi.unstubAllEnvs()
})

describe('Stripe webhook signature and delivery boundary (offline)', () => {
  it('rejects missing, invalid, tampered, and expired signatures without side effects', async () => {
    const type = 'customer.subscription.updated'
    const requests = [
      signedRequest(type, staleEvent, { signature: null }),
      signedRequest(type, staleEvent, { signature: 'invalid' }),
      signedRequest(type, staleEvent, { tamper: true }),
      signedRequest(type, staleEvent, { timestamp: Math.floor(Date.now() / 1000) - 600 }),
    ]
    for (const req of requests) expect((await POST(req)).status).toBe(400)
    vi.stubEnv('STRIPE_WEBHOOK_SECRET', '')
    expect((await POST(signedRequest(type, staleEvent))).status).toBe(400)
    expect(boundary.retrieve).not.toHaveBeenCalled()
    expect(boundary.relay).not.toHaveBeenCalled()
  })

  it('re-reads current subscription state rather than trusting an old event, on every duplicate delivery', async () => {
    boundary.retrieve.mockResolvedValue(CURRENT_SUB)
    const expected = {
      user_id: 'parent_fixture', stripe_customer_id: 'cus_fixture',
      stripe_subscription_id: 'sub_current_fixture', stripe_price_id: 'price_family_fixture',
      tier: 'FAMILY', status: 'TRIALING',
      current_period_end: new Date(CURRENT_SUB.current_period_end * 1000).toISOString(),
      cancel_at_period_end: false,
    }
    for (let i = 0; i < 2; i++) {
      const response = await POST(signedRequest('customer.subscription.updated', staleEvent))
      expect(response.status).toBe(200)
      expect(await response.json()).toEqual({ received: true })
    }
    expect(boundary.retrieve.mock.calls).toEqual([[CURRENT_SUB.id], [CURRENT_SUB.id]])
    // This proves identical relay payloads, NOT transactional or concurrent
    // database idempotency; the latter is a distinct integration gate.
    expect(boundary.relay.mock.calls).toEqual([['upsert', expected], ['upsert', expected]])
  })

  it('handles subscription checkout through the same current-state path, not session metadata', async () => {
    boundary.retrieve.mockResolvedValue(CURRENT_SUB)
    expect((await POST(signedRequest('checkout.session.completed', {
      mode: 'subscription', subscription: { id: CURRENT_SUB.id },
      metadata: { userId: 'different_fixture', tier: 'COOP' },
    }))).status).toBe(200)
    expect(boundary.retrieve).toHaveBeenCalledWith(CURRENT_SUB.id)
    expect(boundary.relay).toHaveBeenCalledWith('upsert', expect.objectContaining({
      user_id: 'parent_fixture', tier: 'FAMILY', stripe_subscription_id: CURRENT_SUB.id,
    }))
  })

  it('scopes deletion of an old subscription to that ID and tolerates repeat delivery', async () => {
    const deleted = { id: 'sub_replaced_fixture', metadata: { userId: 'parent_fixture' } }
    for (let i = 0; i < 2; i++) {
      expect((await POST(signedRequest('customer.subscription.deleted', deleted))).status).toBe(200)
    }
    expect(boundary.retrieve).not.toHaveBeenCalled()
    expect(boundary.relay.mock.calls).toEqual([
      ['cancel', { stripe_subscription_id: deleted.id }],
      ['cancel', { stripe_subscription_id: deleted.id }],
    ])
  })

  it('does not upsert a subscription whose current Stripe state is canceled', async () => {
    boundary.retrieve.mockResolvedValue({ ...CURRENT_SUB, status: 'canceled' })
    expect((await POST(signedRequest('customer.subscription.updated', staleEvent))).status).toBe(200)
    expect(boundary.relay.mock.calls).toEqual([['cancel', { stripe_subscription_id: CURRENT_SUB.id }]])
  })

  it('requests Stripe retry rather than acknowledging a failed relay or missing current state', async () => {
    boundary.retrieve.mockResolvedValueOnce(CURRENT_SUB)
    boundary.relay.mockRejectedValueOnce(new Error('fixture relay unavailable'))
    const failed = await POST(signedRequest('customer.subscription.updated', staleEvent))
    expect(failed.status).toBe(500)
    expect(await failed.json()).toEqual({ error: 'Handler failed; retry required' })
    boundary.relay.mockClear()
    expect((await POST(signedRequest('customer.subscription.updated', staleEvent))).status).toBe(500)
    expect(boundary.relay).not.toHaveBeenCalled()
  })

  it('does not relay an unrecognized plan or a non-subscription checkout', async () => {
    boundary.retrieve.mockResolvedValue({ ...CURRENT_SUB, items: { data: [{ price: { id: 'price_unknown' } }] } })
    expect((await POST(signedRequest('customer.subscription.updated', staleEvent))).status).toBe(500)
    expect(boundary.relay).not.toHaveBeenCalled()
    boundary.retrieve.mockClear()
    expect((await POST(signedRequest('checkout.session.completed', { mode: 'payment' }))).status).toBe(200)
    expect(boundary.retrieve).not.toHaveBeenCalled()
    expect(boundary.relay).not.toHaveBeenCalled()
  })
})
