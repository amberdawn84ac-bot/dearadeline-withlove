"""Offline service boundary unit checks; SQL WASM checks are separately runnable."""
import json
import unittest
from contextlib import asynccontextmanager

from pydantic import ValidationError
from app.services.publication_review import (
    ReviewApproval, ReviewConflict, ReviewForbidden, ReviewIncomplete, ReviewMissing,
    approve_exact, complete_shape, review_detail,
)

DIGEST = "a" * 64
NOTE = "Inspected exact independent review artifact and evidence."
SNAP = {"contract_version": 100, "blocks": [{"metadata": {"classroom": {
    "blueprint": {"scenes": [{"id": "a", "type": "explain"}]},
    "scenes": [{"id": "a", "type": "explain"}]}}}]}


def approval(**changes):
    return ReviewApproval(**{"expected_digest": DIGEST, "review_note": NOTE,
                            "independent_review": True, **changes})


class FakeConn:
    """Observe transaction ordering without claiming actual DB transaction tests."""
    def __init__(self, *, role="ADMIN", row=None, update="UPDATE 1"):
        self.role = role
        self.row = row if row is not None else {
            "id": "lesson", "pending": True, "review_id": None, "digest": DIGEST,
            "snapshot": json.dumps(SNAP),
        }
        self.events = []
        self.update = update

    @asynccontextmanager
    async def transaction(self):
        self.events.append(("begin",))
        try:
            yield
        except Exception:
            self.events.append(("rollback",))
            raise
        else:
            self.events.append(("commit",))

    async def fetchval(self, sql, *args):
        self.events.append(("role", sql, args))
        return self.role

    async def fetchrow(self, sql, *args):
        self.events.append(("snapshot", sql, args))
        return self.row

    async def execute(self, sql, *args):
        kind = "insert" if sql.startswith("INSERT") else "activate"
        self.events.append((kind, sql, args))
        return "INSERT 0 1" if kind == "insert" else self.update


class InputTests(unittest.TestCase):
    def test_requires_exact_digest_attestation_and_note(self):
        for changes in (
            {"expected_digest": "slug"},
            {"expected_digest": "A" * 64},
            {"independent_review": False},
            {"independent_review": 1},
            {"review_note": " " * 30},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(ValidationError):
                    approval(**changes)
        with self.assertRaises(ValidationError):
            approval(reviewer_id="someone-else")

    def test_partial_plan_or_mismatched_identity_not_reviewable(self):
        self.assertTrue(complete_shape(SNAP))
        for bad in (
            {"contract_version": 100, "blocks": [{"metadata": {"classroom_blueprint": {}}}]},
            {"contract_version": 1, "blocks": SNAP["blocks"]},
            {"contract_version": 100, "blocks": [{}]},
            {"contract_version": 100, "blocks": [{"metadata": {"classroom": {
                "blueprint": {"scenes": [{"id": "a", "type": "explain"}]},
                "scenes": [{"id": "different", "type": "explain"}]}}}]},
        ):
            with self.subTest(bad=bad):
                self.assertFalse(complete_shape(bad))


class ApprovalTests(unittest.IsolatedAsyncioTestCase):
    async def test_role_checked_under_lock_before_inspection_and_write(self):
        conn = FakeConn(role="STUDENT")
        with self.assertRaises(ReviewForbidden):
            await approve_exact(conn, slug="test", reviewer_id="student", approval=approval())
        self.assertEqual([x[0] for x in conn.events], ["begin", "role", "rollback"])
        self.assertIn("FOR SHARE", conn.events[1][1])

    async def test_non_admin_cannot_fetch_private_snapshot(self):
        conn = FakeConn(role="PARENT")
        with self.assertRaises(ReviewForbidden):
            await review_detail(conn, "test", "parent")
        self.assertEqual([x[0] for x in conn.events], ["begin", "role", "rollback"])

    async def test_detail_returns_same_server_digest(self):
        detail = await review_detail(FakeConn(), "test", "admin")
        self.assertEqual(detail["digest"], DIGEST)
        self.assertEqual(detail["snapshot"], SNAP)
        self.assertFalse(detail["reviewable"])  # complete shape but legacy context absent

    async def test_stale_digest_no_review_record(self):
        conn = FakeConn()
        with self.assertRaises(ReviewConflict):
            await approve_exact(conn, slug="test", reviewer_id="admin",
                                approval=approval(expected_digest="b" * 64))
        self.assertEqual([x[0] for x in conn.events], ["begin", "role", "snapshot", "rollback"])
        self.assertIn("FOR UPDATE OF c", conn.events[2][1])

    async def test_missing_canonical(self):
        conn = FakeConn()
        conn.row = None
        with self.assertRaises(ReviewMissing):
            await approve_exact(conn, slug="missing", reviewer_id="admin", approval=approval())
        self.assertEqual([x[0] for x in conn.events], ["begin", "role", "snapshot", "rollback"])

    async def test_repeated_approval_requires_refresh(self):
        conn = FakeConn()
        conn.row["pending"] = False
        conn.row["review_id"] = "prior"
        with self.assertRaises(ReviewConflict):
            await approve_exact(conn, slug="test", reviewer_id="admin", approval=approval())
        self.assertEqual([x[0] for x in conn.events], ["begin", "role", "snapshot", "rollback"])

    async def test_incomplete_never_writes(self):
        conn = FakeConn()
        conn.row["snapshot"] = {"contract_version": 100, "blocks": []}
        with self.assertRaises(ReviewIncomplete):
            await approve_exact(conn, slug="test", reviewer_id="admin", approval=approval())
        self.assertEqual([x[0] for x in conn.events], ["begin", "role", "snapshot", "rollback"])

    async def test_exact_review_atomic_insert_activation(self):
        conn = FakeConn()
        seen = []
        result = await approve_exact(conn, slug="test", reviewer_id="admin",
                                     approval=approval(), validate=seen.append)
        self.assertEqual(seen, [SNAP])
        self.assertEqual([x[0] for x in conn.events],
                         ["begin", "role", "snapshot", "insert", "activate", "commit"])
        self.assertIn("canonical_review_snapshot(c)", conn.events[3][1])
        self.assertIn("canonical_review_digest(canonical_review_snapshot(c))=$3", conn.events[4][1])
        self.assertEqual(result["review_id"], conn.events[3][2][0])
        self.assertEqual(result["digest"], DIGEST)

    async def test_update_race_rolls_back_review_insert(self):
        conn = FakeConn(update="UPDATE 0")
        with self.assertRaises(ReviewConflict):
            await approve_exact(conn, slug="test", reviewer_id="admin",
                                approval=approval(), validate=lambda snapshot: None)
        self.assertEqual([x[0] for x in conn.events],
                         ["begin", "role", "snapshot", "insert", "activate", "rollback"])


if __name__ == "__main__":
    unittest.main()
