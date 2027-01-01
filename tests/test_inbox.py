"""Storage and claim semantics only. No transport, network recipient, or real message."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from nodera import inbox, postgres

TEST_URL = os.getenv("NODERA_TEST_DATABASE_URL")
FIRST = ("alpha", inbox.digest(["first"]))
SECOND = ("beta", inbox.digest(["second"]))
DATA = {"kind": "world", "language": "ko", "text": "관측 결과"}
NOW = 1_800_000_000


class InboxContract:
    """Exercise independent connections to the same durable inbox on either backend."""

    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.namespace = "test-" + uuid4().hex
        if self.backend == "postgres":
            self.addCleanup(self.remove_test_rows)
        self.box = self.connection()

    def connection(self, suffix=""):
        return self.enterContext(
            inbox.Inbox(self.path, backend=self.backend, namespace=self.namespace + suffix)
        )

    def remove_test_rows(self):
        # Both connections are closed before cleanup. Never touch another test's namespace.
        names = [self.namespace, self.namespace + "-other"]
        with postgres.connect() as db, db.transaction():
            for table in ("deliveries", "briefs"):
                db.execute(f"DELETE FROM nodera.{table} WHERE namespace=ANY(%s)", (names,))

    def queue(self):
        return self.box.publish(DATA, [FIRST])["id"]

    def take(self, key, *, manual=False, allow_duplicate=False):
        token, status = self.box.claim(key, *FIRST, manual=manual, allow_duplicate=allow_duplicate)
        self.assertEqual(status, "sending")
        self.assertTrue(token)
        return token

    def test_same_content_reuses_original_event_and_adds_only_new_destinations(self):
        event = self.box.publish(DATA)
        key = event["id"]
        self.assertEqual(key, inbox.digest(DATA))
        self.assertEqual(event["specversion"], "1.0")
        self.assertEqual(event["type"], "org.nodera.world.brief")
        self.assertEqual(event["source"], inbox.SOURCE)
        self.assertEqual(event["datacontenttype"], "application/json")
        self.assertEqual(self.box.receipts(), [])
        reordered = dict(reversed(list(DATA.items())))
        self.assertEqual(self.box.publish(reordered, [FIRST, FIRST]), event)
        token = self.take(key)
        self.box.finish(key, FIRST[0], token, "sent", "accepted")
        other = self.connection()
        self.assertEqual(other.publish(DATA, [FIRST, SECOND]), event)
        self.assertEqual(other.list_events(), [event])
        self.assertEqual(other.due(["alpha", "beta"]), [(key, "beta")])
        self.assertEqual(other.claim(key, *FIRST, manual=True, allow_duplicate=True), (None, "sent"))
        self.assertNotEqual(other.publish(dict(DATA, language="en"))["id"], key)
        self.assertEqual(len(self.box.list_events()), 2)

    def test_invalid_second_destination_rolls_back_the_whole_publish(self):
        observer = self.connection()
        for invalid in (("../outside", FIRST[1]), ("other", "not-a-binding")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.box.publish(DATA, [FIRST, invalid])
            self.assertIsNone(observer.get_event(inbox.digest(DATA)))
            self.assertEqual(observer.receipts(), [])
        key = self.queue()
        with self.assertRaises(ValueError):
            self.box.publish(DATA, [SECOND, ("", FIRST[1])])
        self.assertEqual(observer.due(["alpha", "beta"]), [(key, "alpha")])
        self.assertEqual(len(observer.list_events()), 1)

    def test_namespace_isolation_includes_cursors_claims_and_receipts(self):
        key = self.queue()
        other = self.connection("-other")
        self.assertIsNone(other.get_event(key))
        self.assertEqual(other.receipts(key), [])
        with self.assertRaises(ValueError):
            other.list_events(before=key)
        with self.assertRaises(ValueError):
            other.claim(key, *FIRST)
        self.assertEqual(other.publish(DATA, [FIRST])["id"], key)
        self.take(key)
        self.assertEqual(other.due(["alpha"]), [(key, "alpha")])
        self.assertEqual(self.box.due(["alpha"]), [])

    def test_event_cursor_stays_stable_when_newer_events_arrive(self):
        events = [self.box.publish(dict(DATA, text=str(i))) for i in range(6)]
        first = self.box.list_events(limit=2)
        self.assertEqual(first, events[::-1][:2])
        self.connection().publish(dict(DATA, text="new"))
        rest = self.box.list_events(before=first[-1]["id"])
        self.assertEqual(first + rest, events[::-1])
        self.assertEqual(self.box.list_events(before=rest[-1]["id"]), [])
        with self.assertRaises(ValueError):
            self.box.list_events(before="0" * 64)
        for bad in (True, 0, -1, 101, 1.5):
            with self.subTest(limit=bad), self.assertRaises(ValueError):
                self.box.list_events(limit=bad)

    @patch("nodera.inbox.time")
    def test_due_cursor_pages_past_unclaimable_jobs_and_consumed_rows(self, clock):
        clock.time.return_value = NOW
        names = ["alpha", "beta"]
        events = [self.box.publish(dict(DATA, text=str(i)), [FIRST, SECOND]) for i in range(5)]
        expected = {(e["id"], channel) for e in events for channel in names}
        # A past-due retry must share the same cursor order as newly queued deliveries.
        key, channel = min(expected)
        self.box.finish(key, channel, self.take(key), "retry", "rate_limited")
        clock.time.return_value += 10
        self.assertEqual(self.box.due([]), [])
        self.assertEqual(self.box.due(["excluded"]), [])
        first = self.box.due(names, limit=3)
        self.assertEqual(len(first), 3)
        # A changed binding leaves the first job queued. Another worker takes the cursor row.
        self.assertEqual(self.box.claim(*first[0], "0" * 64), (None, "destination_changed"))
        token, _ = self.connection().claim(*first[-1], dict((FIRST, SECOND))[first[-1][1]])
        self.assertTrue(token)
        seen = list(first)
        for _ in range(len(expected)):
            page = self.box.due(names, limit=3, after=seen[-1])
            if not page:
                break
            self.assertLessEqual(len(page), 3)
            seen.extend(page)
        self.assertCountEqual(seen, expected)
        self.assertEqual(self.box.due(names, after=seen[-1]), [])
        self.assertIn(first[0], self.box.due(names))

    def race(self, operation):
        # DB locks and compare-and-swap guard these workers, not the per-instance RLock.
        workers = [self.connection() for _ in range(4)]
        ready = Barrier(len(workers), timeout=10)

        def compete(index):
            ready.wait()
            return operation(workers[index], index)

        with ThreadPoolExecutor(max_workers=len(workers)) as pool:
            return list(pool.map(compete, range(len(workers))))

    def test_concurrent_publications_share_one_event_and_one_job_per_recipient(self):
        events = self.race(lambda worker, i: worker.publish(DATA, [FIRST if i % 2 else SECOND]))
        self.assertTrue(all(event == events[0] for event in events))
        self.assertEqual(self.box.list_events(), [events[0]])
        self.assertCountEqual(
            self.box.due(["alpha", "beta"]), [(events[0]["id"], name) for name in ("alpha", "beta")]
        )

    def test_concurrent_workers_cannot_claim_the_same_delivery(self):
        key = self.box.publish(DATA, [FIRST, SECOND])["id"]
        results = self.race(lambda worker, i: worker.claim(key, *FIRST))
        self.assertTrue(all(status in ("busy", "sending") for _, status in results))
        winners = [token for token, _ in results if token is not None]
        self.assertEqual(len(winners), 1)
        token = winners[0]
        self.assertEqual(self.box.due(["alpha", "beta"]), [(key, "beta")])
        other_token, _ = self.box.claim(key, *SECOND)
        self.assertTrue(other_token)
        with self.assertRaises(ValueError):
            self.box.finish(key, "alpha", other_token, "sent", "accepted")
        self.box.finish(key, "alpha", token, "sent", "accepted")
        self.box.finish(key, "beta", other_token, "failed", "refused")
        with self.assertRaises(ValueError):
            self.box.finish(key, "alpha", token, "failed", "stale")
        receipts = self.box.receipts(key)
        self.assertEqual(
            {r["channel"]: (r["status"], r["attempts"]) for r in receipts},
            {"alpha": ("sent", 1), "beta": ("failed", 1)},
        )
        for secret in (token, other_token, FIRST[1], SECOND[1]):
            self.assertNotIn(secret, json.dumps(receipts))

    def test_recipient_is_pinned_even_on_republish_after_success(self):
        key = self.queue()
        changed = ("alpha", SECOND[1])
        for status in ("queued", "sent"):
            with self.subTest(status=status):
                self.box.publish(DATA, [changed])
                self.assertEqual(
                    self.box.claim(key, *changed, manual=True, allow_duplicate=True),
                    (None, "destination_changed"),
                )
                self.assertEqual(self.box.receipts(key)[0]["status"], status)
            if status == "queued":
                self.box.finish(key, "alpha", self.take(key), "sent", "ok")
        self.assertEqual(self.box.claim(key, *FIRST), (None, "sent"))
        self.assertEqual(self.box.receipts(key)[0]["attempts"], 1)

    def assert_uncertain(self, key, old_token):
        self.assertEqual(self.box.due(["alpha"]), [])
        for manual, duplicate in ((False, False), (True, False), (False, True)):
            result = self.box.claim(key, *FIRST, manual=manual, allow_duplicate=duplicate)
            self.assertEqual(result, (None, "unknown"))
        token = self.take(key, manual=True, allow_duplicate=True)
        self.assertNotEqual(token, old_token)
        with self.assertRaises(ValueError):
            self.box.finish(key, "alpha", old_token, "sent", "late")
        self.box.finish(key, "alpha", token, "sent", "ok")
        (receipt,) = self.box.receipts(key)
        self.assertEqual((receipt["status"], receipt["attempts"]), ("sent", 2))

    @patch("nodera.inbox.time")
    def test_late_confirmation_before_first_expiry_scan_uses_the_original_lease(self, clock):
        clock.time.return_value = NOW
        key = self.queue()
        token = self.take(key)
        clock.time.return_value = NOW + inbox.LEASE_SECONDS + 1
        self.assertEqual(self.box.finish(key, "alpha", token, "sent", "confirmed"), "sent")
        other = self.connection()
        self.assertEqual(other.due(["alpha"]), [])
        self.assertEqual(other.receipts(key)[0]["status"], "sent")

    @patch("nodera.inbox.time")
    def test_expired_lease_is_unknown_not_an_automatic_retry(self, clock):
        clock.time.return_value = NOW
        key = self.queue()
        token = self.take(key)
        observer = self.connection()
        clock.time.return_value = NOW + inbox.LEASE_SECONDS - 1
        self.assertEqual(observer.claim(key, *FIRST, manual=True, allow_duplicate=True), (None, "sending"))
        clock.time.return_value += 1
        self.assertEqual(observer.due(["alpha"]), [])
        (receipt,) = observer.receipts(key)
        self.assertEqual((receipt["status"], receipt["code"]), ("unknown", "lease_expired"))
        self.assert_uncertain(key, token)

    def test_unconfirmed_delivery_also_requires_explicit_duplicate_consent(self):
        key = self.queue()
        token = self.take(key)
        self.box.finish(key, "alpha", token, "unknown", "delivery_unconfirmed")
        self.box.publish(DATA, [FIRST])
        self.assert_uncertain(key, token)

    @patch("nodera.inbox.time")
    def test_rate_limit_honours_server_delay_backoff_and_attempt_cap(self, clock):
        clock.time.return_value = NOW
        key = self.queue()
        # A long server delay wins, a short one cannot bypass backoff, delays cap at one week.
        cases = [(37, 37), (0, 20), (10**9, 604800), (1, 80), (0, None)]
        self.assertEqual(inbox.ATTEMPT_LIMIT, len(cases))
        for attempt, (delay, expected_wait) in enumerate(cases, 1):
            token = self.take(key)
            result = self.box.finish(key, "alpha", token, "retry", "rate_limited", retry_after=delay)
            (receipt,) = self.box.receipts(key)
            self.assertEqual(receipt["attempts"], attempt)
            if expected_wait is None:
                self.assertEqual((result, receipt["code"]), ("failed", "retry_limit"))
                break
            self.assertEqual(result, "retry")
            due = clock.time.return_value + expected_wait
            self.assertEqual(receipt["due"], due)
            clock.time.return_value = due - 1
            self.assertEqual(self.box.due(["alpha"]), [])
            self.assertEqual(self.box.claim(key, *FIRST, manual=True), (None, "retry"))
            clock.time.return_value = due
            self.assertEqual(self.box.due(["alpha"]), [(key, "alpha")])
        self.assertEqual(self.box.due(["alpha"]), [])
        self.assertEqual(self.box.claim(key, *FIRST), (None, "failed"))
        self.box.finish(key, "alpha", self.take(key, manual=True), "sent", "ok")
        self.assertEqual(self.box.receipts(key)[0]["status"], "sent")

    def test_invalid_result_never_overwrites_a_live_claim(self):
        key = self.queue()
        token = self.take(key)
        for status, code in (("queued", "ok"), ("failed", "bad\nvalue"), ("sent", "x" * 65)):
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.box.finish(key, "alpha", token, status, code)
        self.assertEqual(self.box.receipts(key)[0]["status"], "sending")
        self.box.finish(key, "alpha", token, "sent", "ok")


class SQLiteInboxTests(InboxContract, unittest.TestCase):
    backend = "sqlite"

    def test_changed_body_is_not_returned_as_the_original_event(self):
        key = self.queue()
        event = self.box.get_event(key)
        event["data"]["text"] = "changed"
        self.box.db.execute("UPDATE briefs SET body=? WHERE id=?", (json.dumps(event), key))
        with self.assertRaises(ValueError):
            self.box.get_event(key)
        with self.assertRaises(ValueError):
            self.box.list_events()

    def test_invalid_namespace_and_linked_storage_are_refused(self):
        for name in ("", "..", "other/name", "a" * 65):
            with self.subTest(name=name), self.assertRaises(ValueError):
                inbox.Inbox(self.path, namespace=name)
        target = self.path / "fixture"
        target.touch()
        for suffix in ("", "-wal", "-shm", "-journal"):
            link = self.path / ("inbox.sqlite" + suffix)
            link.symlink_to(target)
            with self.subTest(path=link.name), self.assertRaises(ValueError):
                inbox.Inbox(self.path)
            link.unlink()
        self.assertEqual(target.stat().st_size, 0)


@unittest.skipUnless(TEST_URL, "set NODERA_TEST_DATABASE_URL to an isolated PostgreSQL test database")
class PostgresInboxTests(InboxContract, unittest.TestCase):
    backend = "postgres"

    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.dict(os.environ, NODERA_DATABASE_URL=TEST_URL))
        postgres.initialize()
