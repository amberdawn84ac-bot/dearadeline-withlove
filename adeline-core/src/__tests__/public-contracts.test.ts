import { describe, expect, it } from "vitest";
import {
  AgentName, AgentResponseSchema, ALL_TRACKS, BlockType, CreditType,
  DifficultyLevel, EdgeType, EvidenceSchema, EvidenceVerdict, GradeLevel,
  KnowledgeEdgeSchema, KnowledgeNodeSchema, LearningActivitySchema,
  LessonBlockSchema, SM2ResultSchema, SpacedRepetitionCardSchema,
  StudentProfileSchema, Track, TRACK_AGENT_MAP, TranscriptEntrySchema,
  TRUTH_THRESHOLD, UserRole, UserSchema, evaluateWitness, evaluateWitnessThreshold,
  xAPIVerb,
} from "../index";
import { EvidenceSchema as LegacyWitnessSchema, SourceType } from "../schemas/evidence";

const id = "00000000-0000-0000-0000-000000000001";
const otherId = "00000000-0000-0000-0000-000000000002";
const timestamp = "2026-12-29T00:00:00Z";
const track = Track.APPLIED_MATHEMATICS;
const user = { id, name: "Synthetic learner", email: "fixture@example.invalid",
  createdAt: timestamp, updatedAt: timestamp };
const citation = {
  sourceTitle: "Synthetic archive record", sourceUrl: "https://example.invalid/record",
  creatorOrIssuer: "Fixture archive", date: 1901, holdingInstitution: "Fixture institution",
  itemIdentifier: "fixture-1", excerptOrObservableFeature: "The entry records a count of six.",
  claimSupported: "The record reports the count; it does not independently prove accuracy.",
};
const witness = {
  sourceId: id, sourceTitle: "Synthetic retrieved passage", sourceUrl: "https://example.invalid/source",
  witnessCitation: { author: "Fixture issuer", year: 1901, archiveName: "Fixture archive" },
  chunk: "Recorded six items.", retrievedAt: timestamp,
};
const primary = {
  id, lessonId: otherId, track, blockType: BlockType.PRIMARY_SOURCE,
  difficulty: DifficultyLevel.EXPANDING, title: "Interpreting a record", content: "Compare the record.",
  order: 0, createdAt: timestamp,
};

describe("public provenance and identity contracts", () => {
  it.each([
    [TRUTH_THRESHOLD - 0.01, EvidenceVerdict.ARCHIVE_SILENT],
    [TRUTH_THRESHOLD, EvidenceVerdict.VERIFIED],
    [TRUTH_THRESHOLD + 0.01, EvidenceVerdict.VERIFIED],
  ] as const)("applies the fixed default Witness boundary to %s", (similarityScore, verdict) => {
    const record = { ...witness, similarityScore, verdict };
    expect(EvidenceSchema.safeParse(record).success).toBe(true);
    expect(LegacyWitnessSchema.parse(record).sourceType).toBe(SourceType.PRIMARY_SOURCE);
    expect(evaluateWitness(similarityScore)).toBe(verdict);
    expect(evaluateWitnessThreshold(similarityScore)).toBe(verdict);
  });

  it.each([
    [TRUTH_THRESHOLD - 0.01, EvidenceVerdict.VERIFIED],
    [TRUTH_THRESHOLD, EvidenceVerdict.ARCHIVE_SILENT],
    [-1, EvidenceVerdict.ARCHIVE_SILENT],
    [1.1, EvidenceVerdict.VERIFIED],
  ] as const)("rejects contradictory or impossible Witness values %s/%s", (similarityScore, verdict) => {
    const data = { ...witness, similarityScore, verdict };
    expect(EvidenceSchema.safeParse(data).success).toBe(false);
    expect(LegacyWitnessSchema.safeParse(data).success).toBe(false);
  });

  it("accepts item-level records without inventing Witness scores, but rejects missing provenance", () => {
    const parsed = EvidenceSchema.parse(citation);
    expect(parsed).not.toHaveProperty("similarityScore");
    expect(parsed).not.toHaveProperty("verdict");
    expect(EvidenceSchema.safeParse({ ...citation, itemIdentifier: "" }).success).toBe(false);
    expect(LessonBlockSchema.safeParse(primary).success).toBe(false);
    expect(LessonBlockSchema.parse({ ...primary, evidence: [citation] }).evidence).toHaveLength(1);
    const reading = LessonBlockSchema.parse({ ...primary, blockType: BlockType.TEXT });
    expect(reading.evidence).toEqual([]);
  });

  it("requires grade information for the student role but not for a parent", () => {
    expect(UserSchema.safeParse({ ...user, role: UserRole.STUDENT }).success).toBe(false);
    expect(UserSchema.parse({ ...user, role: UserRole.STUDENT, gradeLevel: "8" }).gradeLevel).toBe("8");
    expect(UserSchema.parse({ ...user, role: UserRole.PARENT }).isHomestead).toBe(false);
    expect(UserSchema.safeParse({ ...user, role: "UNKNOWN" }).success).toBe(false);
  });

  it("preserves the ten-track enrollment contract and default uncompleted state", () => {
    const profile = { id, name: user.name, gradeLevel: GradeLevel.EIGHTH,
      activeTracks: ALL_TRACKS, createdAt: timestamp, updatedAt: timestamp };
    const parsed = StudentProfileSchema.parse(profile);
    expect(parsed.activeTracks).toHaveLength(10);
    expect(parsed.completedLessonIds).toEqual([]);
    expect(parsed.researchMissions).toEqual([]);
    expect(StudentProfileSchema.safeParse({ ...profile, activeTracks: [] }).success).toBe(false);
    expect(StudentProfileSchema.safeParse({ ...profile, gradeLevel: "99" }).success).toBe(false);
    expect(Object.keys(TRACK_AGENT_MAP).sort()).toEqual([...ALL_TRACKS].sort());
  });
});

describe("serialized learning records and curriculum edges", () => {
  const transcript = { id, studentId: otherId, courseTitle: "Fractions", track,
    activityDescription: "Compared equal-sized wholes.", creditHours: 0.25,
    completedAt: timestamp, sealedAt: timestamp, evidence: [citation] };

  it("accepts a fractional credit record with explicit evidence and safe defaults", () => {
    const entry = TranscriptEntrySchema.parse(transcript);
    expect(entry.creditHours).toBe(0.25);
    expect(entry.creditType).toBe(CreditType.CORE);
    expect(entry.evidence).toHaveLength(1);
    expect(entry.isHomesteadCredit).toBe(false);
  });

  it.each([
    { creditHours: -0.1 }, { creditHours: 2.01 }, { percentScore: 101 },
    { percentScore: -0.1 }, { activityDescription: "" }, { evidence: [{ sourceTitle: "nofile" }] },
  ])("rejects invalid transcript fields %j", (patch) => {
    expect(TranscriptEntrySchema.safeParse({ ...transcript, ...patch }).success).toBe(false);
  });

  it("bounds normalized xAPI scores and nonnegative durations", () => {
    const result = { id, studentId: otherId, verb: xAPIVerb.OBSERVED,
      objectId: "lab", objectName: "Measure parts", context: { track }, timestamp };
    expect(LearningActivitySchema.parse({ ...result, result: { score: 1, durationMs: 0 } }).result?.score).toBe(1);
    for (const patch of [{ score: 1.01 }, { score: -0.1 }, { durationMs: -1 }, { durationMs: 0.5 }]) {
      expect(LearningActivitySchema.safeParse({ ...result, result: patch }).success).toBe(false);
    }
  });

  it("preserves SM-2 defaults and rejects impossible review state", () => {
    const card = { id, studentId: otherId, conceptId: "fractions",
      conceptName: "Equivalent fractions", track, dueAt: timestamp, createdAt: timestamp };
    expect(SpacedRepetitionCardSchema.parse(card)).toMatchObject({
      interval: 1, easeFactor: 2.5, repetitions: 0, masteryLevel: 0,
    });
    for (const patch of [{ interval: 0 }, { easeFactor: 1.29 }, { lastQuality: 6 }, { masteryLevel: 1.01 }]) {
      expect(SpacedRepetitionCardSchema.safeParse({ ...card, ...patch }).success).toBe(false);
    }
    expect(SM2ResultSchema.safeParse({ interval: 1, easeFactor: 1.3, repetitions: 0, nextDueAt: timestamp }).success).toBe(true);
    expect(SM2ResultSchema.safeParse({ interval: 0, easeFactor: 1.3, repetitions: 0, nextDueAt: timestamp }).success).toBe(false);
  });

  it("validates typed prerequisite relationships without treating their weight as mastery", () => {
    const node = KnowledgeNodeSchema.parse({ id: "fraction-concept", title: "Equal parts",
      description: "Different names for equal quantities", track, difficulty: DifficultyLevel.EXPANDING,
      createdAt: timestamp });
    expect(node.isPrimarySource).toBe(false);
    expect(node.tags).toEqual([]);
    const edge = { id, fromNodeId: "equal-parts", toNodeId: node.id,
      relationshipType: EdgeType.PREREQUISITE_OF, createdAt: timestamp };
    expect(KnowledgeEdgeSchema.parse(edge).weight).toBe(1);
    expect(KnowledgeEdgeSchema.safeParse({ ...edge, weight: 1.01 }).success).toBe(false);
    expect(KnowledgeEdgeSchema.safeParse({ ...edge, relationshipType: "MASTERY" }).success).toBe(false);
  });

  it("validates nested agent outputs against the same evidence and lesson contracts", () => {
    const response = { agentName: AgentName.HISTORIAN, lessonBlocks: [{ ...primary, evidence: [citation] }],
      truthVerdict: EvidenceVerdict.VERIFIED, metadata: { witnessPassed: true } };
    expect(AgentResponseSchema.parse(response)).toMatchObject({ citations: [], creditsAwarded: [], xapiStatements: [] });
    expect(AgentResponseSchema.safeParse({ ...response, lessonBlocks: [primary] }).success).toBe(false);
    expect(AgentResponseSchema.safeParse({ ...response, creditsAwarded: [{ ...transcript, creditHours: -1 }] }).success).toBe(false);
  });
});
