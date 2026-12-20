"""Shared OpenAI embedding boundary for all live retrieval and indexing.

Never substitute a different embedding model for the existing 1536-dimensional
corpus. Fail closed, use safe diagnostic codes, and bound provider requests.
"""
from __future__ import annotations

import asyncio
import logging
import math
import os
import time

import openai

logger = logging.getLogger(__name__)
EMBED_MODEL = "text-embedding-3-small"
EMBED_DIM = 1536


class ResearchUnavailable(RuntimeError):
    """Dependency outage, distinct from a valid search with no matches."""

    def __init__(self, message: str, *, reason: str = "unavailable"):
        super().__init__(message)
        self.reason = reason


_embedding_retry_at = 0.0
_embedding_reason = "unavailable"
_embedding_lock = asyncio.Lock()
_health_ok_until = 0.0


def _pause(reason: str, message: str, seconds: int) -> ResearchUnavailable:
    global _embedding_retry_at, _embedding_reason, _health_ok_until
    _embedding_retry_at = time.monotonic() + seconds
    _embedding_reason = reason
    _health_ok_until = 0.0
    # Never emit the upstream error body; authentication failures can echo keys.
    logger.warning("embedding_provider_unavailable reason=%s retry_in=%ss", reason, seconds)
    return ResearchUnavailable(message, reason=reason)


def _check_circuit() -> None:
    if time.monotonic() < _embedding_retry_at:
        raise ResearchUnavailable(
            "Research embeddings are paused after a provider error.",
            reason=_embedding_reason,
        )


def _normalized_key() -> str:
    key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in ("'", '"'):
        key = key[1:-1].strip()
    if key.lower().startswith("bearer "):
        key = key[7:].strip()
    return key


async def embed_text(text: str) -> list[float]:
    """Embed using the existing corpus model, without retrying provider errors."""
    global _health_ok_until
    _check_circuit()
    # Hold the lock across the request so concurrent failures open one circuit.
    async with _embedding_lock:
        _check_circuit()
        key = _normalized_key()
        if not key:
            raise _pause("missing_key", "Research needs OPENAI_API_KEY in the backend environment.", 300)
        try:
            async with openai.AsyncOpenAI(api_key=key, max_retries=0, timeout=10.0) as client:
                response = await asyncio.wait_for(
                    client.embeddings.create(model=EMBED_MODEL, input=text[:8000]),
                    timeout=12.0,
                )
            vector = response.data[0].embedding
            if len(vector) != EMBED_DIM or not all(math.isfinite(value) for value in vector):
                raise _pause("invalid_embedding", "Embedding provider returned an invalid vector.", 60)
            _health_ok_until = time.monotonic() + 60
            return vector
        except openai.AuthenticationError:
            raise _pause("invalid_key", "OpenAI rejected the backend API key (401). Check OPENAI_API_KEY.", 300) from None
        except openai.PermissionDeniedError:
            raise _pause("permission_denied", "OpenAI denied access to the embedding model.", 300) from None
        except openai.RateLimitError as exc:
            body = exc.body if isinstance(exc.body, dict) else {}
            error = body.get("error", body)
            error = error if isinstance(error, dict) else {}
            exhausted = (
                error.get("code") in {"credit_balance_exhausted", "insufficient_quota"}
                or error.get("type") == "insufficient_quota"
            )
            if exhausted:
                raise _pause("quota_exhausted", "Research embeddings need API credits.", 3600) from None
            raise _pause("rate_limited", "Research embeddings are temporarily rate limited.", 60) from None
        except (openai.APIConnectionError, TimeoutError):
            raise _pause("network_unavailable", "Research embedding provider is temporarily unreachable.", 60) from None
        except openai.InternalServerError:
            raise _pause("provider_unavailable", "Research embedding provider is temporarily unavailable.", 60) from None
        except openai.APIStatusError:
            # A request-specific rejection should not disable all valid queries.
            raise ResearchUnavailable("Embedding request was rejected.", reason="request_rejected") from None
        except (IndexError, AttributeError, TypeError, ValueError):
            raise _pause("invalid_embedding", "Embedding provider returned an invalid vector.", 60) from None


async def check_embedding_health() -> dict[str, str]:
    """Probe using a fixed, non-student input; reuse recent success."""
    try:
        _check_circuit()
        if time.monotonic() >= _health_ok_until:
            await embed_text("Dear Adeline embedding health check")
    except ResearchUnavailable as exc:
        return {"status": "error", "reason": exc.reason}
    return {"status": "ok", "reason": "available"}
