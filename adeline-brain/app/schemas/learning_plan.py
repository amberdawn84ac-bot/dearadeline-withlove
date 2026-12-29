"""Serializable learning-plan response and queue contracts, with no service dependencies."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.api_models import Track


# ── Response Models ──────────────────────────────────────────────────────────────────────────────

class IndividualSkillTarget(BaseModel):
    suggestion_id: str
    # Kept under the historical API name for compatibility. This is now one
    # item from the learner's progression checklist and may come from any of
    # the ten tracks, not only math or literacy.
    domain: str
    title: str
    track: str
    concept_id: Optional[str] = None
    standard_code: Optional[str] = None
    working_level: Optional[str] = None
    sequence_state: Literal["READY", "BRIDGE_REQUIRED", "OPEN", "LOCKED"] = "OPEN"
    integration_status: Literal["PENDING_FIT_CHECK", "INTEGRATED", "SEPARATE"] = "PENDING_FIT_CHECK"
    integration_reason: Optional[str] = None
    integration_rule: str = (
        "Use this skill in the family investigation only when the evidence or real task naturally calls for it; "
        "otherwise keep practicing it in the learner's individual path."
    )
    mastery_eligible: bool = False
    map_status: Literal[
        "VERIFIED_STANDARD_MAP",
        "CURATED_CONCEPT_GRAPH",
        "PLACED_STANDARD_SEQUENCE",
    ] = "PLACED_STANDARD_SEQUENCE"
    prerequisite_ids: list[str] = Field(default_factory=list)
    needs_progression_review: bool = False
    progression_mode: Literal["SEQUENTIAL", "SCAFFOLDED", "OPEN"] = "OPEN"
    progression_ordinal: int = 0


class LessonSuggestion(BaseModel):
    id: str
    title: str
    track: str
    description: str
    emoji: str
    priority: float
    source: str  # "zpd", "cross_track", "continue", "explore", "interest"
    concept_id: Optional[str] = None
    standard_code: Optional[str] = None
    grade_band: Optional[str] = None
    agent: Optional[str] = None  # Which agent will handle this: Historian, Science, Discipleship
    canonical_ready: bool = False
    canonical_slug: Optional[str] = None
    canonical_topic: Optional[str] = None
    mission_kind: str = "learning_mission"
    # Which family-investigation slot ("science" | "history") this came from —
    # only set for delivery_mode="FAMILY_INVESTIGATION" suggestions.
    slot: Optional[str] = None
    driving_question: Optional[str] = None
    success_criteria: list[str] = Field(default_factory=list)
    portfolio_prompt: Optional[str] = None
    next_action: Optional[str] = None
    personalization_reason: Optional[str] = None
    sequence_policy: str = "OPEN"
    sequence_state: str = "OPEN"
    sequence_target_id: Optional[str] = None
    prerequisite_readiness: float = 1.0
    prerequisite_concept_ids: list[str] = Field(default_factory=list)
    prerequisite_standard_ids: list[str] = Field(default_factory=list)
    bridge_required: bool = False
    sequence_rationale: Optional[str] = None
    delivery_mode: str = "INDIVIDUAL_EXTENSION"
    shared_investigation_id: Optional[str] = None
    individual_skill_targets: list[IndividualSkillTarget] = Field(default_factory=list)
    learner_progression_targets: list[IndividualSkillTarget] = Field(default_factory=list)
    # A small rights-aware packet selected against this exact learner target.
    # It stays link-only planning metadata; it is not copied curriculum text.
    resource_packet: dict = Field(default_factory=dict)


class ProjectSuggestion(BaseModel):
    id: str
    title: str
    track: str
    tagline: str
    emoji: str
    difficulty: str
    estimated_hours: float
    portfolio_credit: bool = True  # Projects always earn portfolio credit


class BookRecommendation(BaseModel):
    id: str
    title: str
    author: str
    track: str
    lexile_level: int
    grade_band: Optional[str] = None
    cover_url: Optional[str] = None
    relevance_score: float = 0.0


class CreditGap(BaseModel):
    bucket: str
    required: float
    earned: float
    remaining: float
    priority: int  # 1=highest priority, 7=lowest

class GradeLevelStandard(BaseModel):
    standard_id: str
    subject: str
    grade: int
    description: str
    mastered: bool
    proficiency: str = "NOT_STARTED"
    priority: int
    track: Optional[str] = None
    strand: Optional[str] = None
    lesson_hook: Optional[str] = None
    difficulty: str = "EMERGING"
    prerequisite_standard_ids: list[str] = Field(default_factory=list)
    prerequisites_met: bool = True
    progression_lane: str = ""
    progression_mode: Literal["SEQUENTIAL", "SCAFFOLDED", "OPEN"] = "OPEN"
    progression_ordinal: int = 0
    progression_source_title: str = ""
    progression_source_url: str = ""
    progression_source_version: str = ""
    progression_review_status: str = "PLACED"
    progression_ready: bool = True


class PlacementProfile(BaseModel):
    declared_level: str
    working_grade: str
    placement_required: bool
    reason: Optional[str] = None
    subject_levels: dict[str, Optional[int]] = Field(default_factory=dict)

class GraduationProgress(BaseModel):
    total_required: float
    total_earned: float
    percentage_complete: float
    credits_remaining: float
    on_track: bool  # Based on grade level and expected progress
    is_high_school: bool  # True for 9-12, False for K-8


class RoadmapDay(BaseModel):
    date: str
    day: str
    lesson_id: str
    title: str
    track: str
    description: str
    emoji: str
    planning_status: str  # "ready" near-term; "forecast" farther out
    activity_kind: str
    daily_rhythm: list[str] = Field(default_factory=list)
    # Planning handoff metadata. Student views deliberately never render these codes.
    standard_codes: list[str] = Field(default_factory=list)
    # Math/literacy stay on this learner's own sequence. They are available to
    # support the shared investigation but are never silently turned into its
    # household-level content target.
    individual_skill_codes: list[str] = Field(default_factory=list)
    individual_extension_codes: list[str] = Field(default_factory=list)
    # A standards-coverage slot may begin, but it must diagnose and bridge
    # foundations until that standard has a verified prerequisite mapping.
    sequence_policy: str = "SUPPORTED"
    sequence_state: str = "BRIDGE_REQUIRED"
    bridge_required: bool = True
    prerequisite_standard_ids: list[str] = Field(default_factory=list)


class RoadmapWeek(BaseModel):
    week: int
    starts_on: str
    theme: str
    days: list[RoadmapDay]


class RoadmapMonth(BaseModel):
    month: int
    label: str
    starts_on: str
    ends_on: str
    focus: str
    weeks: list[RoadmapWeek]


class AcademicRoadmap(BaseModel):
    school_days_per_week: int = 4
    total_weeks: int = 36
    starts_on: str
    ends_on: str
    months: list[RoadmapMonth]
    adaptive: bool = True
    revision_policy: str = "Recalculate after completed evidence, mastery changes, pace changes, new interests, or changed credit gaps."

class FamilyLearningContext(BaseModel):
    household_id: str
    shared_with_siblings: bool
    sibling_count: int = 0
    shared_layer: str = "One living family investigation, paced by the question and evidence rather than a calendar week"
    individual_layer: str = "Grade-, mastery-, gap-, evidence-, and credit-specific work"

class SubjectCoverage(BaseModel):
    subject: str
    required: int
    mastered: int
    remaining: int
    scheduled: int

class CurriculumCoverage(BaseModel):
    total_required: int
    mastered: int
    remaining: int
    scheduled: int
    all_required_accounted_for: bool
    subjects: list[SubjectCoverage]


class ProgressionTrackStatus(BaseModel):
    track: str
    domain: str
    target_attached: bool
    target_id: Optional[str] = None
    target_title: Optional[str] = None
    map_status: Literal[
        "VERIFIED_STANDARD_MAP",
        "CURATED_CONCEPT_GRAPH",
        "PLACED_STANDARD_SEQUENCE",
        "NO_CURRENT_TARGET",
    ]
    sequence_state: Literal["READY", "BRIDGE_REQUIRED", "OPEN", "LOCKED"] = "OPEN"
    hard_gate_enforced: bool = False


class ProgressionMapStatus(BaseModel):
    """Honest child-level accounting of progression data, not standards coverage."""

    exact_child_checklist: bool = True
    ten_track_checklist_complete: bool
    sequential_core_ready: bool
    mapped_target_count: int
    verified_standard_target_count: int
    curated_concept_target_count: int
    placed_standard_target_count: int
    missing_track_count: int
    tracks: list[ProgressionTrackStatus]

class UpcomingInvestigation(BaseModel):
    slot: str
    canonical_topic: str
    track: str
    position: int


class LessonConnection(BaseModel):
    """Another subject folded into this lesson because the work actually uses it."""
    suggestion_id: str
    domain: str
    track: str
    title: str
    working_level: str = ""


class CoreActivity(BaseModel):
    """This child's next core skill, turned into work on the open unit.

    The skill belongs to the child. The unit does not contain it. The open unit
    only chooses where that next skill can be practiced.
    """
    suggestion_id: str
    domain: str
    track: str
    skill_title: str
    working_level: str = ""
    fit: Literal["direct", "bridged", "foundation"] = "bridged"
    lesson_id: str = ""
    lesson_title: str = ""
    activity: str


class IndividualLesson(BaseModel):
    """One lesson of the open family investigation, written as this child's work."""
    id: str
    investigation_id: str
    investigation_title: str
    slot: Optional[str] = None
    lesson_id: str
    index: int
    count: int
    title: str
    assignment: str
    track: str
    kind: Literal["investigation", "gap"] = "investigation"
    skill_target: Optional[IndividualSkillTarget] = None
    faith_talk: str = ""
    think_tank: str = ""
    connections: list[LessonConnection] = Field(default_factory=list)
    skill_opportunities: list[dict] = Field(default_factory=list)
    core_activities: list[CoreActivity] = Field(default_factory=list)


class LearningPlanResponse(BaseModel):
    # Version 10 replaces authoring-brief dumps on family cards with learner-facing
    # titles and questions (Poison Squad was showing Harvey Wiley prompt text).
    plan_version: int = 10
    student_id: str
    suggestions: list[LessonSuggestion]
    family_investigation: Optional[LessonSuggestion] = None
    # Compatibility list containing the one current family-unit experience.
    family_investigations: list[LessonSuggestion] = Field(default_factory=list)
    # Queued units are a preview only, not
    # openable as a Space until they actually become current.
    upcoming_family_investigations: list[UpcomingInvestigation] = Field(default_factory=list)
    individual_lessons: list[IndividualLesson] = Field(default_factory=list)
    individual_skills: list[LessonSuggestion] = Field(default_factory=list)
    progression_checklist: list[IndividualSkillTarget] = Field(default_factory=list)
    # This year's unmastered skills. The open unit may use one that fits,
    # even when it is not the single next item, unless the track must stay in order.
    year_skills: list[IndividualSkillTarget] = Field(default_factory=list)
    progression_map_status: ProgressionMapStatus
    projects: list[ProjectSuggestion]  # Portfolio projects ready to start
    recommended_books: list[BookRecommendation] = []
    total_tracks_active: int
    strongest_track: Optional[str] = None
    weakest_track: Optional[str] = None
    total_credits_earned: float = 0.0
    credits_this_week: float = 0.0
    graduation_progress: GraduationProgress
    credit_gaps: list[CreditGap]  # What's still needed for graduation (9-12 only)
    grade_standards: list[GradeLevelStandard]  # K-8 grade-level standards progress
    roadmap: AcademicRoadmap
    placement: PlacementProfile
    coverage: CurriculumCoverage
    family_context: FamilyLearningContext
    generated_at: str


class FamilyInvestigationQueueRequest(BaseModel):
    household_id: str
    slot: str = Field(default="family", pattern="^(family|science|history)$")
    canonical_topic: str
    track: Track


class FamilyInvestigationQueueResponse(BaseModel):
    household_id: str
    slot: str
    position: int
    canonical_topic: str
    track: Track


