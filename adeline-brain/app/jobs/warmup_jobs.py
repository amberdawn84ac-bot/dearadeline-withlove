"""Reviewed canonical publication reads use PostgreSQL, not cached bodies.
The cron entry remains compatible but cannot publish or warm stale teaching.
"""


async def warmup_canonical_cache(ctx: dict) -> dict:
    return {"loaded": 0, "failed": 0, "total": 0, "disabled": "exact-review-authority"}
