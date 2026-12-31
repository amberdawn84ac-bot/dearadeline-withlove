import { NextRequest, NextResponse } from 'next/server'
import { stripe, STRIPE_PRICES } from '@/lib/stripe'
import { BillingError, billingOwner, billingSubscription, billingSyncSecret } from '@/lib/server/billing'

export async function POST(req: NextRequest) {
  try {
    const { userId, tier, billing } = await req.json()
    const owner = await billingOwner(req, userId)
    // Existing subscribers can still use the portal. New financial commitments
    // are enabled only after the release owner verifies sandbox checkout.
    if (process.env.BILLING_CHECKOUT_ENABLED !== 'true' || !process.env.STRIPE_WEBHOOK_SECRET) {
      throw new BillingError('New paid subscriptions are not open yet.', 503)
    }
    billingSyncSecret()
    if (!['STUDENT', 'FAMILY', 'COOP'].includes(tier) ||
        (billing !== undefined && !['monthly', 'yearly', 'MONTHLY', 'YEARLY'].includes(billing))) {
      throw new BillingError('Invalid plan or billing interval.', 400)
    }
    const priceKey = `${tier}_${(billing ?? 'MONTHLY').toUpperCase()}` as keyof typeof STRIPE_PRICES
    const priceId = STRIPE_PRICES[priceKey]
    if (!priceId) throw new BillingError('This plan is not configured.', 503)
    const existing = await billingSubscription(owner)
    if (existing.stripe_subscription_id && !['CANCELED', 'INACTIVE'].includes(existing.status)) {
      throw new BillingError('Manage your existing subscription in the billing portal.', 409)
    }
    const customerId = existing.stripe_customer_id || (await stripe.customers.create({
      metadata: { userId: owner.id },
    }, { idempotencyKey: 'adeline-customer-' + owner.id })).id
    const app = process.env.NEXT_PUBLIC_APP_URL || 'https://dearadeline.co'
    const session = await stripe.checkout.sessions.create({
      customer: customerId, mode: 'subscription', payment_method_types: ['card'],
      line_items: [{ price: priceId, quantity: 1 }],
      subscription_data: { trial_period_days: 7, metadata: { userId: owner.id, tier } },
      success_url: app + '/dashboard?session_id={CHECKOUT_SESSION_ID}',
      cancel_url: app + '/pricing', metadata: { userId: owner.id, tier },
      allow_promotion_codes: true,
    }, { idempotencyKey: `adeline-checkout-${owner.id}-${priceId}-${Math.floor(Date.now()/1800000)}` })
    return NextResponse.json({ sessionId: session.id, url: session.url })
  } catch (err) {
    if (err instanceof BillingError) return NextResponse.json({ error: err.message }, { status: err.status })
    console.error('[Stripe Checkout] Request failed')
    return NextResponse.json({ error: 'Unable to prepare checkout. Try again later.' }, { status: 503 })
  }
}
