# Isolated live classroom journey (Phase 2)

The default CI suite continues to test the same mounted classroom endpoints with fixed provider responses. This explicitly invoked test uses the real OpenAI generation and assessment implementation. It creates an empty, loopback-only pgvector/PostgreSQL database and Redis inside the container; it must never be attached to production databases or volumes.

1. Build from the `adeline-brain` directory using `docker build -f tests/Dockerfile.live-journey -t adeline-live-journey .`.
2. Set the secret `OPENAI_API_KEY` in the invoking environment without printing it. Run `docker run --rm -e OPENAI_API_KEY -e LIVE_TEST_CONFIRMED=1 adeline-live-journey`. No ports or volumes are required.
3. For Railway use a **new disposable service**, root directory `adeline-brain`, Dockerfile `tests/Dockerfile.live-journey`, restart NEVER, no domain or volumes. Reference only the existing OpenAI key, set `LIVE_TEST_CONFIRMED=1`, and remove the service after the single run. Never change the production service's config or copy its DB credentials.
4. The runner reports `LIVE_FAMILY_JOURNEY_OK` only after pytest exits successfully. A failing validation, provider refusal, inadequate evidence assessment, timeout, or credit/transcript mismatch fails the run. No relaxation or retry of the learner scores.

The mounted app uses its actual planner, scene author, independent quality review, portfolio submission, saved evidence recovery, assessment, parent credit approval and transcript sealing. A controlled source and curated second transfer classroom are fixtures; learner work is scripted synthetic text, not genuine learning measurements. The intentional assessment outage is injected once, then the actual provider handles both evidence assessments. The test protects production data; it does not certify all possible topics, all user interfaces, real student achievement or provider behavior under load.

Before launching the generated journey the live runner evaluates two fixed teacher-written controls: a complete lesson and the same lesson missing its core conceptual explanation. It stops if the reviewer cannot accept the good control and reject the deficient one. Passing is narrow calibration, not evidence of universal grading accuracy. The generated journey still must pass every instructional and evidence gate independently.

The OpenAI quality-review route now preferentially uses a separate bounded GPT-5.4 mini call (low reasoning effort, 3000 completion tokens) rather than the scene-author model. Authors and learner-assessment calls keep their previous routes. Logs report the actual provider/model and token counts; the reviewer calibration must still pass, and no provider outage or failed review grants access to unreviewed lessons.
