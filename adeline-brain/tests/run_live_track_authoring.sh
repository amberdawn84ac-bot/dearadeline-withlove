#!/usr/bin/env bash
# A single synthetic provider test in a disposable container; no DB or user data.
set -euo pipefail

if [[ "$#" -ne 0 || "${LIVE_TEST_CONFIRMED:-}" != "1" || -z "${OPENAI_API_KEY:-}" ]]; then
    echo "Refusing: explicit LIVE_TEST_CONFIRMED=1, OPENAI_API_KEY and no arguments are required."
    exit 2
fi
case "${LIVE_TRACK:-}" in
    APPLIED_MATHEMATICS|CREATION_SCIENCE|HEALTH_NATUROPATHY|HOMESTEADING|GOVERNMENT_ECONOMICS|JUSTICE_CHANGEMAKING|DISCIPLESHIP|TRUTH_HISTORY|ENGLISH_LITERATURE|CREATIVE_ECONOMY) ;;
    *) echo "Refusing: select exactly one canonical track."; exit 2 ;;
esac
if [[ -n "${POSTGRES_DSN:-}${DATABASE_URL:-}${DIRECT_DATABASE_URL:-}${REDIS_URL:-}" ]]; then
    echo "Refusing: existing database or Redis configuration is not permitted."
    exit 2
fi
# Do not inherit production database, auth, mail, telemetry or alternative
# provider credentials. Only the selected provider key enters the test process.
# No PostgreSQL/Redis service is started. The existing provider-only test does
# not perform persistence. The test logs its synthetic plan/scenes for review.
echo "LIVE_TRACK_SMOKE_START track=$LIVE_TRACK provider=openai model=gpt-4o-mini"
env -i PATH="/venv/bin:/usr/local/bin:/usr/bin:/bin" \
    HOME=/tmp LANG=C.UTF-8 OPENAI_API_KEY="$OPENAI_API_KEY" \
    ADELINE_ENV=test RUN_LIVE_TRACK_AUTHORING=1 PYTHONUNBUFFERED=1 \
    POSTGRES_DSN=postgresql://127.0.0.1:5432/adeline_test ADELINE_MODEL=gpt-4o-mini \
    timeout --signal=TERM --kill-after=15s 600s /venv/bin/python -m pytest \
    "tests/test_live_track_authoring.py::test_live_track_plans_and_teaches[$LIVE_TRACK]" \
    --tb=short -q -s
echo "LIVE_TRACK_SMOKE_STRUCTURAL_OK track=$LIVE_TRACK; teacher artifact review still required"

