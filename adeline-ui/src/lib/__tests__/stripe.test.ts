// @vitest-environment node
import { afterEach, describe, expect, it, vi } from 'vitest';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe('Stripe configuration', () => {
  it('uses configured price IDs and preserves tier limits without contacting Stripe', async () => {
    vi.stubEnv('STRIPE_SECRET_KEY', 'sk_test_local_fixture');
    vi.stubEnv('NEXT_PUBLIC_STRIPE_PRICE_FAMILY_MONTHLY', 'price_family_fixture');
    vi.stubEnv('NEXT_PUBLIC_STRIPE_PRICE_COOP_YEARLY', '');
    const { STRIPE_PRICES, TIER_LIMITS, stripe } = await import('../stripe');
    expect(stripe).toBeDefined();
    expect(STRIPE_PRICES.FAMILY_MONTHLY).toBe('price_family_fixture');
    expect(STRIPE_PRICES.COOP_YEARLY).toBe('');
    expect(TIER_LIMITS.FREE.hasTranscripts).toBe(false);
    expect(TIER_LIMITS.FAMILY.hasTranscripts).toBe(true);
    expect(TIER_LIMITS.FAMILY.students).toBe(5);
    expect(TIER_LIMITS.COOP.students).toBe(40);
  });
});
