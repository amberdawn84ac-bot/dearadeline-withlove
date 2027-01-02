"""
GenUI API — Callback endpoints for dynamic stateful components.

Provides formative feedback and records interactions when students use GENUI_ASSEMBLY components.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Cookie
from pydantic import BaseModel

from app.algorithms.zpd_engine import bkt_update, BKTParams
from app.api.middleware import verify_learner_author, verify_student_access
from app.models.student import load_student_state
from fastapi import Header, HTTPException

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/genui", tags=["genui"])


class GenuiCallbackRequest(BaseModel):
    """Request payload for GENUI component callbacks."""
    student_id: str
    lesson_id: str
    component_type: str
    event: str  # "onAnswer", "onComplete", "onHint", etc.
    state: dict  # Component state (e.g., isCorrect, currentStep, hintsUsed)
    block_id: Optional[str] = None
    concept_id: Optional[str] = None  # Exact curriculum target; block IDs are not concepts
    track: Optional[str] = None  # Track for BKT lookup on onAnswer events


class GenuiCallbackResponse(BaseModel):
    """Response from GENUI callback."""
    success: bool
    updated_mastery: Optional[float] = None
    message: str
    should_re_render: bool = False  # New: trigger component re-render
    new_state: Optional[dict] = None  # New: updated component state
    new_props: Optional[dict] = None  # New: updated component props
    scaffold_component: Optional[str] = None  # Component type to stream as remediation
    scaffold_props: Optional[dict] = None  # Props for the scaffold component


@router.post("/callback", response_model=GenuiCallbackResponse)
async def genui_callback(
    request: GenuiCallbackRequest,
    authorization: Optional[str] = Header(default=None),
    auth_token: Optional[str] = Cookie(default=None),
):
    """
    Handle GENUI component callbacks and update BKT/ZPD in real time.

    Events:
    - onAnswer: Return a formative BKT estimate; never store client claims as mastery
    - onComplete: Preserve a completion event; never award mastery or credit
    - onHint: Log hint usage (may affect mastery decay)
    - onStruggle: Detect struggle and trigger scaffolding

    All callbacks require the signed learner identity and durable learner role.
    Browser-supplied correctness is a formative estimate, not mastery evidence.
    """
    from app.curriculum.teaching_hold import require_unreviewed_teaching_open as require_teaching_open

    require_teaching_open()
    # Browser callbacks are learner-authored, not trusted evaluations.
    await verify_learner_author(request.student_id, authorization, auth_token)
    logger.info(
        "[GENUI_AUDIT] student=%s lesson=%s component=%s event=%s block=%s",
        request.student_id, request.lesson_id, request.component_type,
        request.event, request.block_id,
    )

    updated_mastery = None

    # Handle specific events
    should_re_render = False
    new_state = None
    new_props = None
    scaffold_component = None
    scaffold_props = None

    if request.event == "onAnswer":
        is_correct = request.state.get("isCorrect") is True
        # Fetch real BKT params from student state; fall back to defaults
        try:
            student_state = await load_student_state(request.student_id)
            track_mastery = student_state.tracks.get(request.track or "TRUTH_HISTORY")
            pL = track_mastery.mastery_score if track_mastery else 0.5
        except Exception as e:
            logger.warning(f"[GENUI] load_student_state failed for {request.student_id}: {e}")
            pL = 0.5
        params = BKTParams(pL=pL, pT=0.15, pS=0.05, pG=0.25)
        updated_mastery = bkt_update(params, is_correct)
        logger.info(f"[GENUI] BKT update: correct={is_correct}, pL={pL:.3f}, new_mastery={updated_mastery:.3f}")

        # Retain the legacy feedback field, but do not treat client-reported
        # correctness (or a client-supplied concept ID) as independent evidence.
        await _record_widget_observation(
            student_id=request.student_id, lesson_id=request.lesson_id,
            track=request.track or "TRUTH_HISTORY",
            component_type=request.component_type, block_id=request.block_id,
            concept_id=request.concept_id, event="onAnswer",
        )

    elif request.event == "onComplete":
        await _record_widget_completion(
            student_id=request.student_id, lesson_id=request.lesson_id,
            track=request.track or "TRUTH_HISTORY",
            component_type=request.component_type, block_id=request.block_id,
        )

    elif request.event == "onHint":
        # Log hint usage
        hints_used = request.state.get("hintsUsed", 0)
        logger.info(f"[GENUI] Hint used: total={hints_used}")
        # Trigger re-render if hint threshold reached
        if hints_used >= 3:
            should_re_render = True
            new_state = request.state
            scaffold_component = "TaskScaffold"
            scaffold_props = {
                "title": "Need a hand?",
                "description": "Let's break this down into smaller steps.",
                "tasks": [
                    {"id": "1", "label": "Re-read the source material", "done": False},
                    {"id": "2", "label": "Write down what you DO know", "done": False},
                    {"id": "3", "label": "Answer in your own words", "done": False},
                ],
            }
            logger.info("[GENUI] Hint threshold reached - triggering TaskScaffold re-render")

    elif request.event == "onWrongAnswer":
        wrong_answer = request.state.get("wrongAnswer", "")
        correct_answer = request.state.get("correctAnswer", "")
        question = request.state.get("question", "")
        logger.info(
            "[GENUI] Wrong answer: component=%s", request.component_type
        )
        overlay_props = await _synthesize_corrective_overlay(
            question=question,
            wrong_answer=wrong_answer,
            correct_answer=correct_answer,
            track=request.track or "TRUTH_HISTORY",
        )
        should_re_render = True
        scaffold_component = "CorrectiveOverlay"
        scaffold_props = overlay_props
        logger.info("[GENUI] CorrectiveOverlay triggered for wrong answer")

    elif request.event == "onStruggle":
        # Detect struggle and trigger scaffolding
        wrong_attempts = request.state.get("wrongAttempts", 0)
        logger.info(f"[GENUI] Struggle detected: wrong_attempts={wrong_attempts}")
        # Trigger re-render with scaffolding after 2+ wrong attempts
        if wrong_attempts >= 2:
            should_re_render = True
            new_state = {
                **request.state,
                "scaffolding_level": request.state.get("scaffolding_level", 0) + 1
            }
            scaffold_component = "TaskScaffold"
            scaffold_props = {
                "title": "Let's slow down",
                "description": "You've made a few attempts — here's a scaffold to help you think through it.",
                "tasks": [
                    {"id": "1", "label": "State the question in your own words", "done": False},
                    {"id": "2", "label": "What do you already know about this?", "done": False},
                    {"id": "3", "label": "What evidence from the source applies?", "done": False},
                    {"id": "4", "label": "Now try the answer again", "done": False},
                ],
            }
            logger.info("[GENUI] Struggle threshold reached - triggering scaffolding re-render")

    return GenuiCallbackResponse(
        success=True,
        updated_mastery=updated_mastery,
        message=f"Processed formative {request.event} event for {request.component_type}",
        should_re_render=should_re_render,
        new_state=new_state,
        new_props=new_props,
        scaffold_component=scaffold_component,
        scaffold_props=scaffold_props,
    )


# ── Telemetry Endpoint (fire-and-forget) ─────────────────────────────────────


class TelemetryEvent(BaseModel):
    """Fire-and-forget telemetry payload from GenUI components."""
    student_id: str
    lesson_id: str
    component_type: str
    event: str  # "completion", "struggle", "interaction", "hint", "timeout"
    state: dict = {}
    duration_ms: Optional[int] = None
    block_id: Optional[str] = None
    track: Optional[str] = None


@router.post("/telemetry", status_code=202)
async def genui_telemetry(
    request: TelemetryEvent,
    background_tasks: BackgroundTasks,
    authorization: Optional[str] = Header(default=None),
    auth_token: Optional[str] = Cookie(default=None),
):
    """
    Fire-and-forget telemetry sink for GenUI component interactions.

    Accepts completion, struggle, interaction, hint, and timeout events.
    Persists formative observations without changing durable mastery.
    Returns 202 Accepted immediately.
    """
    from app.curriculum.teaching_hold import require_unreviewed_teaching_open as require_teaching_open

    require_teaching_open()
    await verify_learner_author(request.student_id, authorization, auth_token)
    logger.info(
        f"[GENUI_TELEMETRY] event={request.event} component={request.component_type} "
        f"student={request.student_id} lesson={request.lesson_id} "
        f"duration_ms={request.duration_ms} block_id={request.block_id}"
    )

    # For temporal_friction events, build the scaffold recommendation eagerly
    # so we can return it in the 202 response body — the client uses it to
    # inject the pre-authored scaffold locally with zero additional latency.
    scaffold_recommendation: Optional[dict] = None
    if request.event == "temporal_friction":
        duration_ms = request.duration_ms or 0
        threshold_secs = request.state.get("threshold_secs", 45)
        scaffold_component = request.state.get("scaffold_component", "FocusReset")
        scaffold_props = request.state.get("scaffold_props", {})
        logger.info(
            f"[GENUI_TELEMETRY] temporal_friction detected: "
            f"student={request.student_id} block={request.block_id} "
            f"duration_ms={duration_ms} threshold_secs={threshold_secs} "
            f"scaffold={scaffold_component}"
        )
        scaffold_recommendation = {
            "component": scaffold_component,
            "props": scaffold_props if scaffold_props else _default_focus_reset_props(),
        }

    async def _persist_telemetry():
        # Framework-owned background work: no orphaned task on request-loop
        # teardown. Accepted is not a record of success or earned credit.
        try:
            await _log_component_interaction(request)
            if request.event == "completion":
                await _record_widget_completion(
                    student_id=request.student_id, lesson_id=request.lesson_id,
                    track=request.track or "TRUTH_HISTORY",
                    component_type=request.component_type, block_id=request.block_id,
                )
            else:
                await _record_widget_observation(
                    student_id=request.student_id, lesson_id=request.lesson_id,
                    track=request.track or "TRUTH_HISTORY",
                    component_type=request.component_type, block_id=request.block_id,
                    event=request.event,
                )
        except Exception:
            logger.exception("[GENUI_TELEMETRY] Background persistence failed")

    background_tasks.add_task(_persist_telemetry)

    response_body: dict = {"status": "accepted"}
    if scaffold_recommendation:
        response_body["scaffold"] = scaffold_recommendation
    return response_body


def _default_focus_reset_props() -> dict:
    """
    Return default FocusReset props for temporal friction pivots when the ALU
    has not specified custom scaffold props.
    """
    return {
        "mode": "breathe",
        "message": (
            "Take a breath — we'll come back to this together in a moment."
        ),
    }


# ── Internal helpers ─────────────────────────────────────────────────────────


async def _log_component_interaction(request: TelemetryEvent) -> None:
    """
    Log component interaction to ComponentInteractionLog for ML training.

    Extracts component features from the registry and logs the interaction
    with student context, mastery before/after, and performance metrics.
    """
    from app.algorithms.component_selector import COMPONENT_REGISTRY
    from app.algorithms.ml_component_selector import get_ml_selector
    from app.config import get_db_conn

    component_id = request.component_type
    component_config = COMPONENT_REGISTRY.get(component_id)

    if not component_config:
        logger.warning(f"[GENUI_TELEMETRY] Unknown component: {component_id}")
        return

    # Extract features
    component_modalities = component_config.get("modalities", [])
    component_category = component_config.get("category", "unknown")
    component_difficulty = component_config.get("difficulties", ["DEVELOPING"])[0] if component_config.get("difficulties") else "DEVELOPING"

    # Get student's current mastery (before interaction)
    mastery_before = None
    try:
        student_state = await load_student_state(request.student_id)
        track_mastery = student_state.tracks.get(request.track or "TRUTH_HISTORY")
        mastery_before = track_mastery.mastery_score if track_mastery else None
    except Exception:
        pass

    # Determine interaction type
    interaction_type = request.event
    if request.event == "completion":
        interaction_type = "completed"
    elif request.event == "struggle":
        interaction_type = "struggled"
    elif request.event == "hint":
        interaction_type = "hint_used"
    elif request.event == "temporal_friction":
        interaction_type = "scaffold_triggered"

    # Extract performance metrics from state
    def nonnegative_count(value):
        return min(value, 10000) if type(value) is int and value >= 0 else 0

    struggle_count = nonnegative_count(request.state.get("wrongAttempts")) if request.event == "struggle" else 0
    hints_used = nonnegative_count(request.state.get("hintsUsed")) if request.event == "hint" else 0
    completed = request.event == "completion"

    # Get student's preferred modality from state or profile
    student_modality = request.state.get("preferredModality")
    if student_modality not in ("visual", "auditory", "kinesthetic", "text", "reading"):
        student_modality = None
    duration = max(0, min(request.duration_ms, 86400000)) / 1000.0 if request.duration_ms is not None else None

    # Store only bounded interaction metadata, not arbitrary learner text.
    # The former Prisma client no longer exists in the asyncpg application.
    conn = await get_db_conn()
    try:
        await conn.execute(
            """
            INSERT INTO "ComponentInteractionLog" (
                id,"studentId","componentId","componentType","lessonId",
                track,"interactionType","studentModality","componentModalities",
                difficulty,"durationSecs",completed,"struggleCount","hintsUsed",
                "masteryBefore"
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)
            """,
            str(uuid.uuid4()), request.student_id, component_id, component_category,
            request.lesson_id, request.track or "TRUTH_HISTORY", interaction_type,
            student_modality, component_modalities, component_difficulty, duration,
            completed, struggle_count, hints_used, mastery_before,
        )
    finally:
        await conn.close()

    # Also log to in-memory ML selector for immediate collaborative filtering
    try:
        from app.algorithms.ml_component_selector import StudentInteraction
        ml_selector = get_ml_selector()
        interaction = StudentInteraction(
            component_id=component_id,
            component_type=component_category,
            interaction_type=interaction_type,
            student_modality=student_modality,
            component_modalities=component_modalities,
            difficulty=component_difficulty,
            duration_secs=duration,
            completed=completed,
            struggle_count=struggle_count,
            hints_used=hints_used,
            mastery_before=mastery_before,
            mastery_after=None,
            timestamp=datetime.now().timestamp(),
        )
        ml_selector.log_interaction(request.student_id, interaction)
    except Exception as e:
        logger.warning(f"[GENUI_TELEMETRY] Failed to log to ML selector: {e}")


async def _record_widget_observation(
    student_id: str, lesson_id: str, track: str, component_type: str,
    block_id: Optional[str] = None, concept_id: Optional[str] = None,
    event: str = "interaction",
) -> None:
    """Preserve an untrusted formative observation without a score or mastery."""
    from app.api.learning_records import RecordLearningRequest, XAPIStatementIn, record_learning

    statement = XAPIStatementIn(
        id=str(uuid.uuid4()), student_id=student_id, lesson_id=lesson_id,
        block_id=block_id, verb="interacted", track=track,
        object_id=f"https://adeline.app/genui/{component_type}",
        object_name=f"Interactive {component_type}", block_type=component_type,
        statement_json={
            "actor": {"objectType": "Agent", "account": {"homePage": "https://adeline.app", "name": student_id}},
            "verb": {"id": "http://adlnet.gov/expapi/verbs/interacted"},
            "object": {"id": f"https://adeline.app/genui/{component_type}"},
            "context": {"extensions": {
                "https://adeline.app/evidence/formative-only": True,
                "https://adeline.app/evidence/client-event": event,
                "https://adeline.app/evidence/client-concept-id": concept_id,
            }},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    result = await record_learning(RecordLearningRequest(statements=[statement]))
    if result.recorded != 1:
        raise HTTPException(status_code=503, detail="Interaction could not be saved. Please retry.")


async def _record_widget_completion(
    student_id: str, lesson_id: str, track: str, component_type: str,
    block_id: Optional[str] = None,
) -> None:
    """Preserve completion, never independently award mastery or credit."""
    from app.api.learning_records import RecordLearningRequest, XAPIStatementIn, record_learning

    statement = XAPIStatementIn(
        id=str(uuid.uuid4()), student_id=student_id, lesson_id=lesson_id,
        block_id=block_id, verb="completed", track=track,
        object_id=f"https://adeline.app/genui/{component_type}",
        object_name=f"Interactive {component_type}", block_type=component_type,
        completion=True, statement_json={
            "actor": {"objectType": "Agent", "account": {"homePage": "https://adeline.app", "name": student_id}},
            "verb": {"id": "http://adlnet.gov/expapi/verbs/completed"},
            "object": {"id": f"https://adeline.app/genui/{component_type}"},
            "result": {"completion": True},
            "context": {"extensions": {"https://adeline.app/evidence/formative-only": True}},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    result = await record_learning(RecordLearningRequest(statements=[statement]))
    if result.recorded != 1:
        raise HTTPException(status_code=503, detail="Completion could not be saved. Please retry.")


# ── Bidirectional Remediation SSE Endpoint ────────────────────────────────────


class RemediationRequest(BaseModel):
    """Request payload for the SSE remediation stream."""
    student_id: str
    lesson_id: str
    source_component_id: str
    component_type: str
    event: str  # "student_needs_remediation", "onStruggle", "onWrongAnswer"
    student_state: dict = {}
    track: Optional[str] = None


@router.post("/remediate")
async def genui_remediate(
    request: RemediationRequest,
    authorization: Optional[str] = Header(default=None),
    auth_token: Optional[str] = Cookie(default=None),
):
    """
    Bidirectional remediation loop — SSE endpoint.

    When a student struggles with a GenUI component, the frontend's
    onToolCall handler POSTs the struggle event here.  This endpoint
    streams back a remediation response as SSE using the Data Stream
    Protocol (2: annotations), so the frontend can inject a remedial
    component into the existing lesson without a page reload.

    The response is an SSE stream with:
      - 2: genui_skeleton (placeholder for the remedial component)
      - 2: genui_complete (full remedial component props)
      - d: finish

    This keeps the connection conversational — the student sees the
    remediation component appear smoothly in the same stream context.
    """
    from app.curriculum.teaching_hold import require_unreviewed_teaching_open as require_teaching_open

    require_teaching_open()
    await verify_student_access(request.student_id, authorization, auth_token)
    from app.api.stream_protocol import DataStreamWriter
    from fastapi.responses import StreamingResponse

    logger.info(
        f"[GENUI_REMEDIATE] student={request.student_id} "
        f"source={request.source_component_id} type={request.component_type} "
        f"event={request.event}"
    )

    async def _remediation_stream():
        writer = DataStreamWriter()

        # Determine remediation strategy based on struggle signals
        wrong_attempts = request.student_state.get("wrongAttempts", 0)
        hints_used = request.student_state.get("hintsUsed", 0)
        is_wrong_answer = request.event == "onWrongAnswer"

        remedial_type, remedial_props = await _select_remediation(
            request=request,
            wrong_attempts=wrong_attempts,
            hints_used=hints_used,
            is_wrong_answer=is_wrong_answer,
        )

        remedial_id = f"remedial-{request.source_component_id}"

        # Phase 1: Emit skeleton so the UI shows a placeholder immediately
        yield writer.genui_skeleton(
            remedial_id,
            remedial_type,
            initial_hints={"title": "Let me help you with this..."},
        )

        # Phase 2: Emit full props
        yield writer.genui_complete(
            component_id=remedial_id,
            component_type=remedial_type,
            props=remedial_props,
            callbacks=["onAnswer", "onComplete"],
        )

        # Phase 3: Also emit as an annotation the frontend can act on
        yield writer.annotation("remediation", {
            "remedialId": remedial_id,
            "sourceComponentId": request.source_component_id,
            "componentType": remedial_type,
            "props": remedial_props,
            "reason": request.event,
        })

        yield writer.finish("stop")

    return StreamingResponse(
        _remediation_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "x-vercel-ai-data-stream": "v1",
        },
    )


async def _select_remediation(
    request: RemediationRequest,
    wrong_attempts: int,
    hints_used: int,
    is_wrong_answer: bool,
) -> tuple[str, dict]:
    """
    Select the appropriate remediation component and build its props.

    Strategy:
      - Wrong answer → CorrectiveOverlay (with LLM-synthesized explanation)
      - 2+ wrong attempts → TaskScaffold (step-by-step breakdown)
      - 3+ hints → InteractiveConceptMap (visual knowledge map)
      - Default → Flashcard (quick review of the concept)
    """
    track = request.track or "TRUTH_HISTORY"

    if is_wrong_answer:
        question = request.student_state.get("question", "")
        wrong_answer = request.student_state.get("wrongAnswer", "")
        correct_answer = request.student_state.get("correctAnswer", "")
        overlay_props = await _synthesize_corrective_overlay(
            question=question,
            wrong_answer=wrong_answer,
            correct_answer=correct_answer,
            track=track,
        )
        return ("CorrectiveOverlay", overlay_props)

    if wrong_attempts >= 2:
        return ("TaskScaffold", {
            "title": "Let's slow down",
            "context": "You've made a few attempts. Let's break this down.",
            "tasks": [
                {"id": "1", "text": "State the question in your own words", "priority": "now"},
                {"id": "2", "text": "What do you already know about this?", "priority": "now"},
                {"id": "3", "text": "What evidence from the source applies?", "priority": "today"},
                {"id": "4", "text": "Now try the answer again", "priority": "today"},
            ],
        })

    if hints_used >= 3:
        concept = request.student_state.get("concept", "this topic")
        return ("InteractiveConceptMap", {
            "title": f"Concept Map: {concept}",
            "nodes": [
                {"id": "root", "label": concept, "x": 300, "y": 50, "type": "concept"},
                {"id": "n1", "label": "Key Idea 1", "x": 150, "y": 200, "type": "concept"},
                {"id": "n2", "label": "Key Idea 2", "x": 450, "y": 200, "type": "concept"},
            ],
            "edges": [
                {"source": "root", "target": "n1", "label": "relates to"},
                {"source": "root", "target": "n2", "label": "leads to"},
            ],
        })

    # Default: flash review
    content = request.student_state.get("content", "Review this concept")
    return ("Flashcard", {
        "front": request.student_state.get("question", "Key Concept"),
        "back": content,
        "category": track.replace("_", " ").title(),
    })


async def _synthesize_corrective_overlay(
    question: str,
    wrong_answer: str,
    correct_answer: str,
    track: str,
) -> dict:
    """
    Generate CorrectiveOverlay props via a small LLM synthesis call.
    Returns a dict matching CorrectiveOverlayProps in the frontend.
    Falls back to a generic overlay if the LLM call fails.
    """
    fallback = {
        "studentAnswer": wrong_answer,
        "correctAnswer": correct_answer,
        "mistakeType": "Incorrect response",
        "explanation": f"The correct answer is: {correct_answer}",
        "correctApproach": "Review the source material and try again.",
        "relatedConcepts": [],
    }
    try:
        import json as _json
        import openai
        from app.config import GEMINI_API_KEY, GOOGLE_API_KEY, GEMINI_MODEL, GEMINI_BASE_URL

        api_key = GEMINI_API_KEY or GOOGLE_API_KEY
        if not api_key:
            return fallback
        client = openai.AsyncOpenAI(api_key=api_key, base_url=GEMINI_BASE_URL)
        prompt = (
            f"A student answered a {track} question incorrectly.\n"
            f"Question: {question}\n"
            f"Student answered: {wrong_answer}\n"
            f"Correct answer: {correct_answer}\n\n"
            "Respond with a JSON object with these fields:\n"
            "- mistakeType (string): a short label for the type of mistake (e.g. 'Factual error', 'Misread the source')\n"
            "- explanation (string): 1–2 sentences explaining why the student's answer is wrong\n"
            "- correctApproach (string): 1–2 sentences on how to find/derive the right answer\n"
            "- relatedConcepts (array of strings): 2–3 related concepts the student should review\n"
            "Keep it concise and educational. No markdown — pure JSON only."
        )
        message = await client.chat.completions.create(
            model=GEMINI_MODEL,
            max_tokens=256,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = (message.choices[0].message.content or "").strip()
        parsed = _json.loads(raw)
        return {
            "studentAnswer": wrong_answer,
            "correctAnswer": correct_answer,
            "mistakeType": parsed.get("mistakeType", fallback["mistakeType"]),
            "explanation": parsed.get("explanation", fallback["explanation"]),
            "correctApproach": parsed.get("correctApproach", fallback["correctApproach"]),
            "relatedConcepts": parsed.get("relatedConcepts", []),
        }
    except Exception as exc:
        logger.warning(f"[GENUI] CorrectiveOverlay synthesis failed (using fallback): {exc}")
        return fallback
