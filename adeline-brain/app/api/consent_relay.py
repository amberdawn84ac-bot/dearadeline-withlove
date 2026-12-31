"""Narrow credential for the server that creates and delivers consent links."""
import hmac
import os

from fastapi import HTTPException


def require_consent_relay(secret: str | None) -> None:
    configured = os.getenv("COPPA_BRAIN_RELAY_SECRET", "")
    if len(configured) < 32:
        raise HTTPException(status_code=503, detail="Parental verification is temporarily unavailable.")
    if not secret or not hmac.compare_digest(secret.encode(), configured.encode()):
        raise HTTPException(status_code=403, detail="Parental verification must use the consent delivery service.")
