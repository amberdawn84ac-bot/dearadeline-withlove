"""Operator-triggered launch checks. No public route, secrets, or learner prompts."""
import asyncio
import logging
import os
import time

import openai

logger = logging.getLogger(__name__)


def enabled():
    try:
        left = int(os.getenv("LAUNCH_PROBE_UNTIL", "0")) - time.time()
        return 0 < left <= 3600
    except ValueError:
        return False


async def _chat(key, url, model):
    if not key:
        return "missing_key"
    try:
        async with openai.AsyncOpenAI(api_key=key, base_url=url, max_retries=0, timeout=25) as client:
            response = await client.chat.completions.create(
                model=model, max_tokens=1024, response_format={"type": "json_object"},
                messages=[{"role": "user", "content":
                           'For a math lesson return only JSON with integer field answer for 6 times 7.'}],
            )
            import json
            data = json.loads(response.choices[0].message.content)
            return "ok" if data == {"answer": 42} else "invalid_answer"
    except openai.APIStatusError as exc:
        return f"http_{exc.status_code}"
    except Exception:
        return "unavailable"


async def _classroom(*, full=False):
    """Validate a real plan, optionally all scenes and their quality review.

    This uses fixed synthetic subject matter only, with no learner records.
    """
    from app.api import classrooms as api

    body = api.ClassroomRequest(
        topic="Investigate why saltwater can form a layer beneath freshwater",
        track="CREATION_SCIENCE",
        level="Age 12, grade 6",
        materials="Clear cups, water, salt, spoon, and food coloring",
    )
    request = body.model_dump(mode="json")
    learners = api.resolve_context(body.level, body.learner_context)
    context = {
        "learner_context": learners.authoring_context(),
        "supplied_resources": list(api.available_sources(
            [api.ESTUARY_SOURCE], include_catalog=False, topic=body.topic
        ).values()),
        "curriculum_targets": [],
        "runtime_capabilities": api.authoring_capabilities(),
        "authoring_revision": api.CLASSROOM_AUTHORING_REVISION,
        "rubric_contract": api.RUBRIC_CONTRACT_REVISION,
    }
    blueprint = await api.generate_json(api.PLAN_POLICY, api.Blueprint, {
        **request, **context,
    })
    if not (blueprint.teaching_design and blueprint.class_quality_rubric
            and blueprint.mastery_rubric and blueprint.scenes):
        return "invalid_plan"
    scenes = []

    def scene_context(brief, preceding, diagnostic=None):
        return {
            "blueprint": blueprint.model_dump(),
            "requested_scene": brief.model_dump(),
            "previous_scenes": [scene.model_dump() for scene in preceding],
            "request": request,
            **context,
            **({"quality_review_feedback": diagnostic} if diagnostic else {}),
        }

    for brief in blueprint.scenes if full else blueprint.scenes[:1]:
        scene = await api.generate_json(api.SCENE_POLICY, api.Scene, scene_context(brief, scenes))
        if (scene.id, scene.type) != (brief.id, brief.type):
            return "invalid_scene"
        if any(action.role_id not in {r.id for r in blueprint.roster} for action in scene.actions):
            return "invalid_speaker"
        scenes.append(scene)
        if full:
            logger.info("[LaunchCheck] synthetic_classroom_scene=%d/%d",
                        len(scenes), len(blueprint.scenes))
    if not full:
        return "ok"

    async def no_persistence(_scenes):
        return None

    scenes, review = await api.review_and_repair(
        blueprint, scenes, generate=api.generate_json,
        make_scene_context=scene_context, on_repair=no_persistence,
        review_context={"request": request, **context},
    )
    classroom = api.Classroom(blueprint=blueprint, scenes=scenes)
    if not review or len(classroom.scenes) != len(blueprint.scenes):
        return "invalid_complete_class"
    logger.info("[LaunchCheck] synthetic_classroom_quality=ok criteria=%d scenes=%d",
                len(review["findings"]), len(classroom.scenes))
    return "ok"

async def _scout():
    from app.api.opportunities import daily_scout, _connection
    await daily_scout()
    async with _connection() as conn:
        n = await conn.fetchval("""SELECT COALESCE(SUM(jsonb_array_length(hits)),0)
            FROM opportunity_digest WHERE checked > now() - interval '24 hours'""")
    return "ok" if n else "no_recent_leads"


async def _nightly():
    from app.jobs.seed_thin_tracks import seed_thin_tracks
    count = await seed_thin_tracks()
    return "ok" if count else "no_matches"


async def _check(name, fn, timeout=40):
    try:
        status = await asyncio.wait_for(fn(), timeout)
    except asyncio.TimeoutError:
        status = "timeout"
    except Exception:
        status = "failed"
    logger.info("[LaunchCheck] %s=%s", name, status)
    return status


async def run_launch_probe():
    if not enabled():
        return
    # Run only the authoring gate on demand. Do not repeat paid nightly,
    # retrieval or opportunity jobs when verifying multi-scene authoring.
    if os.getenv("LAUNCH_PROBE_MODE") == "full_classroom":
        await _check("classroom_full_generation_and_review", lambda: _classroom(full=True), 900)
        logger.info("[LaunchCheck] finished")
        return
    from app.api import classrooms as api
    from app.config import get_db_conn
    from app.main import health_truth
    from app.services.embeddings import check_embedding_health

    async def embeddings():
        return (await check_embedding_health())["reason"]

    async def truth():
        return (await health_truth())["status"]

    async def schema():
        conn = await get_db_conn()
        try:
            await conn.fetch('SELECT id, "parentId", "gradeLevel", interests FROM "User" LIMIT 0')
            await conn.fetch("SELECT student_id, lesson_id FROM student_journal LIMIT 0")
            return "ok"
        finally:
            await conn.close()

    async def research():
        if await _check("embedding", embeddings) != "available":
            logger.warning("[LaunchCheck] retrieval_and_nightly=blocked_by_embedding")
            return
        await _check("retrieval", truth)
        await _check("nightly_replay", _nightly, 480)

    needed = ("POSTGRES_DSN", "OPENAI_API_KEY", "GEMINI_API_KEY", "UPSTASH_REDIS_REST_URL",
              "UPSTASH_REDIS_REST_TOKEN", "CORS_ORIGINS")
    flags = ("CONTENT_FILTER_ENABLED", "SEED_SCHEDULER_ENABLED")
    missing = [key for key in needed if not os.getenv(key, "").strip()]
    missing += [key for key in flags if os.getenv(key, "").lower() not in {"1", "true", "yes"}]
    from app.protocols.content_filter import should_return_document
    from pythonjsonlogger.json import JsonFormatter
    if not any(isinstance(h.formatter, JsonFormatter) for h in logging.getLogger().handlers):
        missing.append("STRUCTURED_LOGGING")
    if any(should_return_document({"source_title": "CIA operations"}, age) for age in (None, 17)):
        missing.append("CONTENT_FILTER_MIN_AGE_FOR_CIA_OPS")
    logger.info("[LaunchCheck] settings_missing_or_unconfirmed=%s", ",".join(missing) or "none")
    await asyncio.gather(
        _check("schema", schema),
        research(),
        _check("gemini", lambda: _chat(api.GEMINI_API_KEY or api.GOOGLE_API_KEY,
                                      api.GEMINI_BASE_URL, api.GEMINI_MODEL)),
        _check("openai", lambda: _chat(api.OPENAI_API_KEY, "https://api.openai.com/v1", "gpt-4o-mini")),
        _check("classroom_plan_and_scene", _classroom, 300),
        _check("daily_scout", _scout, 480),
    )
    logger.info("[LaunchCheck] finished")
