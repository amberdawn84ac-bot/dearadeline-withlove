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
  id: 'sub_current_fixture', created: 100, livemode: false, metadata: { userId: 'parent_fixture', tier: 'STUDENT' },
  customer: 'cus_fixture', status: 'trialing', current_period_end: 1_799_539_200,
  cancel_at_period_end: false, items: { data: [{ price: { id: 'price_family_fixture' } }] },
}
const staleEvent = {
  id: CURRENT_SUB.id, status: 'past_due',
  items: { data: [{ price: { id: 'price_student_fixture' } }] },
}

function signedRequest(type: string, object: Record<string, unknown>, options: {
  signature?: string | null; timestamp?: number; tamper?: boolean; livemode?: boolean; created?: number; eventId?: string
} = {}) {
  const body = JSON.stringify({ id: options.eventId ?? 'evt_fixture', object: 'event', type, created: options.created ?? 120, livemode: options.livemode ?? false, data: { object } })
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
  vi.stubEnv('STRIPE_SECRET_KEY', 'sk_test_fixture_only')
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

  it('rejects wrong-mode signed events and mismatched retrieved subscriptions', async () => {
    const type = 'customer.subscription.updated'
    expect((await POST(signedRequest(type, staleEvent, { livemode: true }))).status).toBe(400)
    expect(boundary.retrieve).not.toHaveBeenCalled()
    boundary.retrieve.mockResolvedValue({ ...CURRENT_SUB, livemode: true })
    expect((await POST(signedRequest(type, staleEvent))).status).toBe(500)
    boundary.retrieve.mockResolvedValue({ ...CURRENT_SUB, id: 'sub_other_fixture' })
    expect((await POST(signedRequest(type, staleEvent))).status).toBe(500)
    expect(boundary.relay).not.toHaveBeenCalled()
  })

  it('fences a delayed lookup using its retrieval start, not relay completion', async () => {
    let release: (sub: typeof CURRENT_SUB) => void = () => undefined
    boundary.retrieve.mockImplementationOnce(() => new Promise(resolve => { release = resolve }))
      .mockResolvedValueOnce({ ...CURRENT_SUB, status: 'past_due' })
    const now = vi.spyOn(Date, 'now').mockReturnValue(1799539000000)
    try {
      const earlier = POST(signedRequest('customer.subscription.updated', staleEvent, { eventId: 'evt_early' }))
      await vi.waitFor(() => expect(boundary.retrieve).toHaveBeenCalledTimes(1))
      now.mockReturnValue(1799539001000)
      expect((await POST(signedRequest('customer.subscription.updated', staleEvent, { eventId: 'evt_late' }))).status).toBe(200)
      now.mockReturnValue(1799539002000)
      release(CURRENT_SUB)
      expect((await earlier).status).toBe(200)
      expect(boundary.relay.mock.calls).toEqual([
        ['upsert', expect.objectContaining({ event_id: 'evt_late', observed_at_ms: 1799539001000, status: 'PAST_DUE' })],
        ['upsert', expect.objectContaining({ event_id: 'evt_early', observed_at_ms: 1799539000000, status: 'TRIALING' })],
      ])
    } finally {
      now.mockRestore()
    }
  })

  it('re-reads current subscription state rather than trusting an old event, on every duplicate delivery', async () => {
    boundary.retrieve.mockResolvedValue(CURRENT_SUB)
    const expected = {
      user_id: 'parent_fixture', stripe_customer_id: 'cus_fixture',
      stripe_subscription_id: 'sub_current_fixture', stripe_price_id: 'price_family_fixture',
      tier: 'FAMILY', status: 'TRIALING',
      current_period_end: new Date(CURRENT_SUB.current_period_end * 1000).toISOString(),
      cancel_at_period_end: false,
      stripe_generation: 100, event_created: 120, event_id: 'evt_fixture',
      observed_at_ms: expect.any(Number),

    }
    for (let i = 0; i < 2; i++) {
      const response = await POST(signedRequest('customer.subscription.updated', staleEvent))
      expect(response.status).toBe(200)
      expect(await response.json()).toEqual({ received: true })
    }
    expect(boundary.retrieve.mock.calls).toEqual([[CURRENT_SUB.id], [CURRENT_SUB.id]])
    // Duplicate deliveries retain signed event identity and observation start;
    // persistence performs transactional ordering and deduplication.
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

