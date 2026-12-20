"""Final verification before launch — production readiness tests."""
import pytest
import os
from unittest.mock import AsyncMock, patch
from typing import Dict, List, Tuple
from enum import Enum


class EnvVarTier(Enum):
    """Environment variable requirement tier."""
    ALWAYS_REQUIRED = "always"      # Must exist in dev and prod
    PRODUCTION_REQUIRED = "prod"    # Must exist in production only
    OPTIONAL = "optional"           # Nice to have


def is_production() -> bool:
    """Detect if running in production context."""
    return os.getenv("ADELINE_ENV") == "production" or os.getenv("ENVIRONMENT") == "production" or os.getenv("PROD_MODE") == "true"


def parse_bool(value: str | None) -> bool:
    """Parse boolean env var with multiple representations."""
    if not value:
        return False
    return value.lower() in ("true", "1", "yes", "on")


# Environment variable requirements by tier
ENV_VARS: Dict[str, Tuple[EnvVarTier, str]] = {
    # Always required (dev + prod)
    "POSTGRES_DSN": (EnvVarTier.ALWAYS_REQUIRED, "PostgreSQL connection for Hippocampus"),
    "OPENAI_API_KEY": (EnvVarTier.ALWAYS_REQUIRED, "OpenAI embeddings (text-embedding-3-small)"),
    "GEMINI_API_KEY": (EnvVarTier.ALWAYS_REQUIRED, "Gemini lesson generation"),

    # Production required
    "UPSTASH_REDIS_REST_URL": (EnvVarTier.PRODUCTION_REQUIRED, "Upstash Redis REST for session cache"),
    "UPSTASH_REDIS_REST_TOKEN": (EnvVarTier.PRODUCTION_REQUIRED, "Upstash authentication token"),
    "CORS_ORIGINS": (EnvVarTier.PRODUCTION_REQUIRED, "CORS allowed origins"),

    # Optional
    "REDIS_URL": (EnvVarTier.OPTIONAL, "Local Redis fallback (used if Upstash not set)"),
}


# Production safety feature flags
PRODUCTION_FLAGS: Dict[str, Tuple[str, List[str]]] = {
    "STRUCTURED_LOGGING": (
        "Enable structured JSON logging for observability",
        ["true", "1", "yes"]
    ),
    "CONTENT_FILTER_MIN_AGE_FOR_CIA_OPS": (
        "Minimum student age to view CIA operations documents",
        ["18"]  # 18+ only
    ),
    "SEED_SCHEDULER_ENABLED": (
        "Enable nightly background seeding of declassified documents",
        ["true", "1", "yes"]
    ),
    "CONTENT_FILTER_ENABLED": (
        "Enable content age-gating filters",
        ["true", "1", "yes"]
    ),
}


def test_environment_variables():
    """
    Verify all required environment variables are set.

    In development: skipped unless PRODUCTION_MODE_CHECK env var is set.
    In production: checks ALWAYS_REQUIRED + PRODUCTION_REQUIRED tiers.
    """
    is_prod = is_production()
    force_check = os.getenv("PRODUCTION_MODE_CHECK") == "true"

    # Skip in dev unless explicitly testing launch readiness
    if not is_prod and not force_check:
        pytest.skip("Skipping env var check (not in production mode). Set PRODUCTION_MODE_CHECK=true to force.")

    for var_name, (tier, description) in ENV_VARS.items():
        # Skip production-required vars in dev (unless forced)
        if tier == EnvVarTier.PRODUCTION_REQUIRED and not is_prod and not force_check:
            continue

        # Skip optional vars
        if tier == EnvVarTier.OPTIONAL:
            continue

        value = os.getenv(var_name)
        assert value, f"Missing required env var: {var_name} ({description})"
        assert len(value.strip()) > 0, f"Empty env var: {var_name}"


@pytest.mark.asyncio
async def test_database_migrations():
    """The production entrypoint uses SQL migrations, not Prisma's CLI state."""
    import asyncpg
    conn = await asyncpg.connect(os.environ["POSTGRES_DSN"])
    try:
        await conn.fetch('SELECT id, "parentId", "gradeLevel", interests FROM "User" LIMIT 0')
        await conn.fetch("SELECT student_id, lesson_id FROM student_journal LIMIT 0")
        assert await conn.fetchval("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector')")
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_all_apis_healthy(monkeypatch):
    """Fail on missing readiness routes, lost DB connectivity or premature readiness."""
    import httpx
    from app.main import app
    monkeypatch.setattr(app.state, "ready", True, raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/health")).status_code == 200
        conn = AsyncMock()
        conn.fetchval.return_value = 1
        with patch("app.config.get_db_conn", AsyncMock(return_value=conn)):
            assert (await client.get("/health/ready")).status_code == 200
        conn.close.assert_awaited_once()
        with patch("app.config.get_db_conn", AsyncMock(side_effect=ConnectionError())):
            assert (await client.get("/health/ready")).status_code == 503
        monkeypatch.setattr(app.state, "ready", False)
        assert (await client.get("/health/ready")).status_code == 503


def test_launch_check_is_bounded(monkeypatch):
    from app.jobs import launch_probe
    monkeypatch.setattr(launch_probe.time, "time", lambda: 100)
    for value in ("0", "bad", "99", "3701"):
        monkeypatch.setenv("LAUNCH_PROBE_UNTIL", value)
        assert not launch_probe.enabled()
    monkeypatch.setenv("LAUNCH_PROBE_UNTIL", "300")
    assert launch_probe.enabled()


def test_required_settings_are_enforced(monkeypatch):
    for name in (*ENV_VARS, *PRODUCTION_FLAGS):
        monkeypatch.setenv(name, "true")
    monkeypatch.setenv("CONTENT_FILTER_MIN_AGE_FOR_CIA_OPS", "18")
    monkeypatch.setenv("ADELINE_ENV", "production")
    test_environment_variables()
    test_production_mode_enabled()
    monkeypatch.delenv("OPENAI_API_KEY")
    with pytest.raises(AssertionError, match="OPENAI_API_KEY"):
        test_environment_variables()
    monkeypatch.setenv("CONTENT_FILTER_ENABLED", "false")
    with pytest.raises(AssertionError, match="CONTENT_FILTER_ENABLED"):
        test_production_mode_enabled()


def test_production_mode_enabled():
    """
    Verify production safety features are enabled.

    These flags must be set in production to ensure:
    - Structured logging for monitoring
    - Content age-gating for sensitive documents
    - Automated background seeding
    - Input filtering and validation
    """
    if not is_production():
        pytest.skip("Skipping production-only checks (not in production mode)")

    for flag_name, (description, valid_values) in PRODUCTION_FLAGS.items():
        value = os.getenv(flag_name)
        assert value is not None, (
            f"Missing production flag: {flag_name}\n"
            f"Description: {description}\n"
            f"Valid values: {valid_values}"
        )

        # Normalize for comparison
        normalized_value = value.lower().strip()
        assert normalized_value in valid_values, (
            f"Invalid value for {flag_name}: {value}\n"
            f"Must be one of: {valid_values}"
        )
