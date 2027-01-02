// PostgreSQL WASM (PGlite) isolated migration/fence check; no live data.
// Usage: node reviewed_publication_sql.mjs /path/to/@electric-sql/pglite/dist/index.js
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";
const { PGlite }=await import(pathToFileURL(process.argv[2]).href);
const db=new PGlite();
const draft={classroom:{blueprint:{scenes:[{id:"one",type:"explain"}]},scenes:[{id:"one",type:"explain"}]}};
await db.exec(`
CREATE TYPE "Track" AS ENUM ('CREATION_SCIENCE');
CREATE TABLE "CanonicalLesson" (
 id text primary key, "topicSlug" text unique not null, topic text not null,
 track "Track" not null, title text not null, "blocksJson" jsonb,
 "oasStandards" jsonb DEFAULT '[]', "researcherActivated" boolean DEFAULT false,
 "agentName" text DEFAULT 'author', "contentRevision" text DEFAULT '',
 "contractVersion" int DEFAULT 100, "stagesJson" jsonb DEFAULT '[]',
 "skillOpportunitiesJson" jsonb DEFAULT '[]', "sharedFactsJson" jsonb DEFAULT '[]',
 "sharedSourcesJson" jsonb DEFAULT '[]', "realWorldContractJson" jsonb,
 "pendingApproval" boolean not null default false, "needsReviewReason" text,
 "approvedBy" text, "lastApprovedAt" timestamp(3), "updatedAt" timestamp(3) default now()
);
CREATE TABLE "EvidenceAttempt" (id text PRIMARY KEY, content text NOT NULL);
INSERT INTO "EvidenceAttempt" VALUES ('prior-evidence','preserved');
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
`);
const insert=async(id,pending)=>db.query(
  'INSERT INTO "CanonicalLesson"(id,"topicSlug",topic,track,title,"blocksJson","pendingApproval") VALUES ($1,$1,$1,\'CREATION_SCIENCE\',$1,$2,$3)',
  [id,JSON.stringify([{metadata:draft}]),pending]);
await insert("legacy",false);
const migration=await readFile(new URL("../prisma/migrations/20270102_reviewed_publication/migration.sql",import.meta.url),"utf8");
await db.exec(migration);
const current=async id=>(await db.query(`SELECT c."pendingApproval" pending,c."activeReviewId" active_review,
  c."reviewEpoch" epoch,canonical_review_is_active(c) active,
  canonical_review_digest(canonical_review_snapshot(c)) digest,c."approvedBy" reviewer
  FROM "CanonicalLesson" c WHERE id=$1`,[id])).rows[0];
assert.equal((await current("legacy")).active,false);
assert.equal((await current("legacy")).pending,true);
await insert("new",false);
assert.equal((await current("new")).pending,true);
assert.equal((await current("new")).active,false);
await assert.rejects(db.query('UPDATE "CanonicalLesson" SET "pendingApproval"=false WHERE id=$1',["new"]),/Exact current publication review required/);
const issue=async(id,rid)=>db.query(`INSERT INTO "CanonicalPublicationReview"
  (id,"canonicalId",digest,snapshot,epoch,"reviewedBy","reviewNote","independentReview","reviewedAt")
  SELECT $1,c.id,canonical_review_digest(canonical_review_snapshot(c)),canonical_review_snapshot(c),
  c."reviewEpoch",'admin','I independently examined this lesson.',TRUE,clock_timestamp()
  FROM "CanonicalLesson" c WHERE id=$2`,[rid,id]);
const activate=async(id,rid)=>db.query(
  'UPDATE "CanonicalLesson" SET "activeReviewId"=$1,"pendingApproval"=false WHERE id=$2',[rid,id]);
await issue("new","r1");
await assert.rejects(activate("legacy","r1"),/Exact current publication review required/);
await activate("new","r1");
assert.equal((await current("new")).active,true);
assert.equal((await current("new")).reviewer,"admin");
const digestBeforeArchive=(await current("new")).digest;
await db.query('UPDATE "CanonicalLesson" SET "pendingApproval"=true WHERE id=$1',["new"]);
assert.equal((await current("new")).active_review,null);
assert.notEqual((await current("new")).digest,digestBeforeArchive);
await assert.rejects(activate("new","r1"),/Exact current publication review required/);
await issue("new","r2");
await activate("new","r2");
const oldDigest=(await current("new")).digest;
await db.query('UPDATE "CanonicalLesson" SET title=$1,"pendingApproval"=false WHERE id=$2',["changed","new"]);
assert.equal((await current("new")).pending,true);
assert.equal((await current("new")).active,false);
assert.notEqual((await current("new")).digest,oldDigest);
await assert.rejects(activate("new","r2"),/Exact current publication review required/);
await assert.rejects(db.query('DELETE FROM "CanonicalPublicationReview" WHERE id=$1',["r1"]),/append-only/);
await assert.rejects(db.query('UPDATE "CanonicalPublicationReview" SET "reviewNote"=$1 WHERE id=$2',["changed review note long enough","r2"]),/append-only/);
await db.exec('SET ROLE authenticated');
await assert.rejects(db.query('SELECT snapshot FROM "CanonicalPublicationReview"'),/permission denied/);
await db.exec('RESET ROLE');
assert.equal((await db.query('SELECT content FROM "EvidenceAttempt"')).rows[0].content,"preserved");
await db.close();
console.log("PASS: isolated PostgreSQL WASM migration, draft insertion, wrong-lesson review, exact activation, archive epoch, edit invalidation, immutable review history, denied browser read, evidence preservation.");
