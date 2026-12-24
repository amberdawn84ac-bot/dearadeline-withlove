#!/usr/bin/env bash
# Run once in a dedicated container. No external DB, Redis, or student data.
set -euo pipefail

if [[ "${1:-}" != "--isolated" ]]; then
    if [[ "${LIVE_TEST_CONFIRMED:-}" != "1" || -z "${OPENAI_API_KEY:-}" ]]; then
        echo "Refusing: explicit LIVE_TEST_CONFIRMED=1 and OPENAI_API_KEY are required."
        exit 2
    fi
    # Strip every inherited credential, database URL, service reference, tracing
    # setting and alternate provider. Forward only the requested model key.
    exec env -i PATH="/venv/bin:/usr/lib/postgresql/16/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
        HOME=/tmp LANG=C.UTF-8 OPENAI_API_KEY="$OPENAI_API_KEY" LIVE_TEST_CONFIRMED=1 \
        /bin/bash tests/run_live_family_journey.sh --isolated
fi

[[ "${LIVE_TEST_CONFIRMED:-}" == "1" && -n "${OPENAI_API_KEY:-}" ]] || exit 2
export ADELINE_ENV=test RUN_FAMILY_JOURNEY=1 RUN_LIVE_FAMILY_JOURNEY=1
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=adeline PGDATABASE=adeline_test
export PGPASSWORD=disposable-local-only
export POSTGRES_DSN="postgresql://${PGUSER}:${PGPASSWORD}@${PGHOST}:${PGPORT}/${PGDATABASE}"
export REDIS_URL=redis://127.0.0.1:6379/0
export STUDENT_JWT_SECRET=disposable-journey-student-signing-key
export SUPABASE_JWT_SECRET=disposable-journey-supabase-signing-key
export ADELINE_MODEL=gpt-4o-mini PYTHONUNBUFFERED=1

# Random new empty database directory; never attach a volume.
pgroot=$(mktemp -d /tmp/adeline-journey-pg.XXXXXX)
chown postgres:postgres "$pgroot"
cleanup() {
    redis-cli -h 127.0.0.1 -p 6379 shutdown nosave >/dev/null 2>&1 || true
    runuser -u postgres -- pg_ctl -D "$pgroot/data" -m fast -w stop >/dev/null 2>&1 || true
    rm -rf -- "$pgroot"
}
# Refuse to use another instance, even a local one.
if pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1 ||
   redis-cli -h 127.0.0.1 -p 6379 ping >/dev/null 2>&1; then
    echo "Refusing: a pre-existing local database or Redis is already listening."
    exit 2
fi
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

runuser -u postgres -- initdb -D "$pgroot/data" --auth-local=trust --auth-host=trust >/dev/null
runuser -u postgres -- pg_ctl -D "$pgroot/data" \
    -o "-h 127.0.0.1 -p 5432 -k $pgroot" -w start >/dev/null
createuser -h "$PGHOST" -p "$PGPORT" -U postgres -s "$PGUSER"
createdb -h "$PGHOST" -p "$PGPORT" -U postgres -O "$PGUSER" "$PGDATABASE"
redis-server --bind 127.0.0.1 --port 6379 --save "" --appendonly no --daemonize yes
redis-cli -h 127.0.0.1 -p 6379 ping
bash tests/setup_postgres.sh > /tmp/adeline-journey-schema.log 2>&1 || {
    tail -n 60 /tmp/adeline-journey-schema.log
    exit 1
}
echo "LIVE_JOURNEY_DISPOSABLE_STORES_READY"
# Stop before expensive generation if either live reviewer fails a control.
timeout --signal=TERM --kill-after=15s 240s /venv/bin/python -m pytest \
    tests/test_family_journey.py::test_live_assessment_calibration --tb=short -q -s
echo "LIVE_ASSESSMENT_CALIBRATION_OK"
timeout --signal=TERM --kill-after=15s 180s /venv/bin/python -m pytest \
    tests/test_family_journey.py::test_live_quality_calibration --tb=short -q -s
echo "LIVE_QUALITY_CALIBRATION_OK"
timeout --signal=TERM --kill-after=15s 1350s /venv/bin/python -m pytest \
    tests/test_family_journey.py::test_mounted_classroom_saves_portfolio_work_and_reviews_the_mapped_skill_once \
    --tb=short -q -s
echo "LIVE_FAMILY_JOURNEY_OK"
