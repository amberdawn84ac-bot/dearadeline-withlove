import { NextRequest, NextResponse } from 'next/server'
import { stripe } from '@/lib/stripe'
import { BillingError, billingOwner, billingSubscription } from '@/lib/server/billing'

export async function POST(req: NextRequest) {
  try {
    const { userId } = await req.json()
    const owner = await billingOwner(req, userId)
    const sub = await billingSubscription(owner)
    if (!sub.stripe_customer_id) throw new BillingError('No billing account found.', 404)
    const session = await stripe.billingPortal.sessions.create({
      customer: sub.stripe_customer_id,
      return_url: (process.env.NEXT_PUBLIC_APP_URL || 'https://dearadeline.co') + '/dashboard/settings',
    })
    return NextResponse.json({ url: session.url })
  } catch (err) {
    if (err instanceof BillingError) return NextResponse.json({ error: err.message }, { status: err.status })
    console.error('[Billing portal] Request failed')
    return NextResponse.json({ error: 'Unable to open billing portal.' }, { status: 503 })
  }
}
