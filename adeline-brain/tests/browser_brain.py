"""Start the real Brain for one isolated browser CI run, without scheduled external jobs."""
import os
from urllib.parse import urlparse

import uvicorn

def main():
    database = urlparse(os.environ.get("POSTGRES_DSN", ""))
    redis = urlparse(os.environ.get("REDIS_URL", ""))
    if (
        os.environ.get("ADELINE_ENV") != "test"
        or database.hostname not in {"localhost", "127.0.0.1"}
        or database.path != "/adeline_test"
        or redis.hostname not in {"localhost", "127.0.0.1"}
    ):
        raise RuntimeError("Browser acceptance requires disposable local Postgres and Redis")
    for key in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY",
                "DATABASE_URL", "DIRECT_DATABASE_URL", "RESEND_API_KEY", "LAUNCH_PROBE_UNTIL"):
        if os.environ.get(key):
            raise RuntimeError(f"Unexpected external credential/configuration: {key}")
    from app import main as brain

    async def no_scheduled_jobs():
        pass

    # This harness does not modify auth, routes, database, Redis or authoring.
    # Disable only periodic external seeding while the synthetic browser runs.
    brain.startup_seed_scheduler = no_scheduled_jobs
    brain.shutdown_seed_scheduler = no_scheduled_jobs
    uvicorn.run(brain.app, host="127.0.0.1", port=8000, log_level="info")

if __name__ == "__main__":
    main()
