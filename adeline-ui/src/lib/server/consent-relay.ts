// Deliberately separate from billing, session and general internal credentials.
export function consentRelaySecret(): string | null {
  const secret = process.env.COPPA_BRAIN_RELAY_SECRET ?? '';
  return secret.length >= 32 ? secret : null;
}
