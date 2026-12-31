import { NextRequest, NextResponse } from 'next/server'
import { stripe, STRIPE_PRICES } from '@/lib/stripe'
import { sendBillingEvent } from '@/lib/server/billing'
import Stripe from 'stripe'

type PeriodSubscription = Stripe.Subscription & { current_period_end?: number }
type PeriodItem = Stripe.SubscriptionItem & { current_period_end?: number }

function stringId(value: string | {id: string} | null): string {
  return typeof value === 'string' ? value : value?.id || ''
}

export async function POST(req: NextRequest) {
  const body = await req.text()
  const sig = req.headers.get('stripe-signature')
  if (!sig || !process.env.STRIPE_WEBHOOK_SECRET) {
    return NextResponse.json({ error: 'Missing signature' }, { status: 400 })
  }
  let event: Stripe.Event
  try {
    event = stripe.webhooks.constructEvent(body, sig, process.env.STRIPE_WEBHOOK_SECRET)
  } catch {
    return NextResponse.json({ error: 'Invalid signature' }, { status: 400 })
  }
  try {
    switch (event.type) {
      case 'checkout.session.completed': {
        const session = event.data.object as Stripe.Checkout.Session
        if (session.mode !== 'subscription') break
        const id = stringId(session.subscription)
        if (!id) throw Error('Missing subscription')
        await synchronize(await stripe.subscriptions.retrieve(id))
        break
      }
      case 'customer.subscription.created':
      case 'customer.subscription.updated': {
        // Read current Stripe state, not an earlier out-of-order event snapshot.
        const sub = event.data.object as Stripe.Subscription
        await synchronize(await stripe.subscriptions.retrieve(sub.id))
        break
      }
      case 'customer.subscription.deleted': {
        const sub = event.data.object as Stripe.Subscription
        // Cancel only the named subscription, never an unrelated replacement.
        await sendBillingEvent('cancel', { stripe_subscription_id: sub.id })
        break
      }
    }
    return NextResponse.json({ received: true })
  } catch {
    console.error('[Stripe webhook] Billing synchronization failed')
    return NextResponse.json({ error: 'Handler failed; retry required' }, { status: 500 })
  }
}

async function synchronize(sub: PeriodSubscription) {
  const userId = sub.metadata?.userId
  const item = sub.items.data[0] as PeriodItem | undefined
  const price = item?.price.id
  const configured = Object.entries(STRIPE_PRICES).find(([, id]) => !!id && id === price)?.[0]
  const period = sub.current_period_end ?? item?.current_period_end
  if (!userId || !configured || !price || !period) throw Error('Unrecognized Stripe subscription')
  const status = sub.status === 'active' ? 'ACTIVE' :
    sub.status === 'trialing' ? 'TRIALING' :
    sub.status === 'past_due' ? 'PAST_DUE' :
    sub.status === 'canceled' ? 'CANCELED' : 'INACTIVE'
  if (status === 'CANCELED') {
    await sendBillingEvent('cancel', { stripe_subscription_id: sub.id })
    return
  }
  await sendBillingEvent('upsert', {
    user_id: userId, stripe_customer_id: stringId(sub.customer),
    stripe_subscription_id: sub.id, stripe_price_id: price,
    tier: configured.split('_')[0], status,
    current_period_end: new Date(period * 1000).toISOString(),
    cancel_at_period_end: sub.cancel_at_period_end,
  })
}
