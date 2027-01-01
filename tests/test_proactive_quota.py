#!/usr/bin/env python3
"""Proactive quota count + auto-resend queue.

iLink allows ~4 proactive bubbles per context_token; beyond that it
answers ret=-2 'prepare failed' until the owner messages again.
cmd_proactive counts successes per owner and queues prepare-failed
texts (deduped by key); cmd_poll resets the count on an inbound owner
message and flushes the queue FIFO up to the quota limit.
All sends are mocked — nothing leaves the machine.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DATA_DIR = tempfile.mkdtemp(prefix="ilink-test-quota-")
os.environ["ILINK_DATA_DIR"] = DATA_DIR
import ilink  # noqa: E402

OK = {"code": 0, "message_id": "m-1"}
PREPARE_FAILED = {"code": 0, "ret": -2, "errmsg": "prepare failed"}


def _pin():
    ilink.BRIDGE = DATA_DIR
    for name, fn in [("SESSION_FILE", "session.json"),
                     ("CONTACTS_FILE", "contacts.json"),
                     ("SEEN_FILE", "seen_ids.json"),
                     ("SEND_AUDIT_FILE", "send_audit.jsonl"),
                     ("SEND_LEDGER_FILE", "send_ledger.json"),
                     ("SEND_LEDGER_LOCK_FILE", "send_ledger.lock"),
                     ("PROACTIVE_QUOTA_FILE", "proactive_quota.json"),
                     ("PROACTIVE_QUOTA_LOCK_FILE", "proactive_quota.lock"),
                     ("DELIVERY_PENDING_FILE", "delivery_pending.json"),
                     ("QUOTE_CACHE_FILE", "quote_cache.json"),
                     ("QUOTE_CACHE_LOCK_FILE", "quote_cache.lock")]:
        setattr(ilink, name, os.path.join(DATA_DIR, fn))
    with open(ilink.SESSION_FILE, "w") as f:
        json.dump({"bot_token": "tok", "cursor": ""}, f)
    with open(ilink.CONTACTS_FILE, "w") as f:
        json.dump({"u1": {"context_token": "ctx-1"}}, f)
    for p in (ilink.SEND_AUDIT_FILE, ilink.SEND_LEDGER_FILE,
              ilink.PROACTIVE_QUOTA_FILE, ilink.SEEN_FILE,
              ilink.DELIVERY_PENDING_FILE, ilink.QUOTE_CACHE_FILE):
        try:
            os.remove(p)
        except FileNotFoundError:
            pass


def _run(func, *args, **kwargs):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = func(*args, **kwargs)
    return code, buf.getvalue()


def _state():
    with open(ilink.PROACTIVE_QUOTA_FILE) as f:
        return json.load(f)


class ProactiveQuotaTest(unittest.TestCase):
    def setUp(self):
        _pin()

    def test_success_increments_count(self):
        with mock.patch.object(ilink, "_send_raw", return_value=dict(OK)):
            code, out = _run(ilink.cmd_proactive, "u1", "hi", key="k1")
            code2, _ = _run(ilink.cmd_proactive, "u1", "hi2", key="k2")
        self.assertEqual((code, code2), (0, 0))
        self.assertIn("PROACTIVE_OK", out)
        self.assertEqual(_state()["u1"]["count"], 2)
        self.assertEqual(_state()["u1"]["queue"], [])

    def test_prepare_failed_queues_and_dedupes_by_key(self):
        with mock.patch.object(ilink, "_send_raw",
                               return_value=dict(PREPARE_FAILED)):
            code, out = _run(ilink.cmd_proactive, "u1", "lost", key="k9")
            code2, _ = _run(ilink.cmd_proactive, "u1", "lost", key="k9")
        self.assertEqual((code, code2), (1, 1))
        self.assertIn("PROACTIVE_QUEUED:k9", out)
        q = _state()["u1"]["queue"]
        self.assertEqual(len(q), 1)  # same key: no second copy
        self.assertEqual(q[0]["text"], "lost")
        self.assertEqual(_state()["u1"].get("count", 0), 0)

    def test_other_failure_not_queued(self):
        with mock.patch.object(ilink, "_send_raw",
                               return_value={"code": 5, "errmsg": "boom"}):
            code, out = _run(ilink.cmd_proactive, "u1", "x", key="k5")
        self.assertEqual(code, 1)
        self.assertNotIn("PROACTIVE_QUEUED", out)
        self.assertFalse(os.path.exists(ilink.PROACTIVE_QUOTA_FILE))

    def test_poll_resets_and_flushes_fifo_capped(self):
        # Preload: count=4 (quota spent), 6 queued texts.
        state = {"u1": {"count": 4, "queue": [
            {"key": f"q{i}", "text": f"t{i}", "at": int(time.time())} for i in range(6)]}}
        with open(ilink.PROACTIVE_QUOTA_FILE, "w") as f:
            json.dump(state, f)
        sent = []

        def fake_send(to, ctx, text, token, client_id=None):
            sent.append(text)
            return {"code": 0, "message_id": f"m-{text}"}

        inbound = {"code": 0, "get_updates_buf": "c2", "msgs": [{
            "message_type": 1, "from_user_id": "u1",
            "context_token": "ctx-2", "message_id": "in-1",
            "item_list": [{"type": 1, "text_item": {"text": "在"}}]}]}
        with mock.patch.object(ilink, "api", return_value=inbound), \
                mock.patch.object(ilink, "load_owner_ids",
                                  return_value=["u1"]), \
                mock.patch.object(ilink, "_send_raw", side_effect=fake_send):
            code, out = _run(ilink.cmd_poll)
        self.assertEqual(code, 0)
        payload = json.loads(out)  # stdout stays pure JSON
        self.assertEqual(len(payload["msgs"]), 1)
        self.assertEqual(sent, ["t0", "t1", "t2", "t3"])  # FIFO, capped at 4
        st = _state()["u1"]
        self.assertEqual(st["count"], 4)
        self.assertEqual([q["text"] for q in st["queue"]], ["t4", "t5"])

    def test_flush_failure_restores_head_and_stops(self):
        state = {"u1": {"count": 4, "queue": [
            {"key": "q0", "text": "t0", "at": int(time.time())},
            {"key": "q1", "text": "t1", "at": int(time.time())}]}}
        with open(ilink.PROACTIVE_QUOTA_FILE, "w") as f:
            json.dump(state, f)
        with mock.patch.object(ilink, "_send_raw",
                               return_value=dict(PREPARE_FAILED)):
            ilink._proactive_reset_and_flush("u1")
        st = _state()["u1"]
        self.assertEqual(st["count"], 0)  # reset happened
        self.assertEqual([q["text"] for q in st["queue"]],
                         ["t0", "t1"])  # order preserved, nothing lost

    def test_network_exception_queues(self):
        # a: _send_raw raises ConnectionError -> queued, rc 1.
        with mock.patch.object(ilink, "_send_raw",
                               side_effect=ConnectionError("remote closed")):
            code, out = _run(ilink.cmd_proactive, "u1", "news", key="kn1")
        self.assertEqual(code, 1)
        self.assertIn("PROACTIVE_QUEUED:kn1", out)
        self.assertIn("SEND_ERROR", out)
        q = _state()["u1"]["queue"]
        self.assertEqual(len(q), 1)
        self.assertEqual((q[0]["key"], q[0]["text"]), ("kn1", "news"))
        self.assertEqual(
            _state()["u1"]["enqueue_reasons"].get("ConnectionError"), 1)

    def test_network_exception_same_key_dedupes(self):
        # b: same key failing again -> still one queued copy.
        with mock.patch.object(ilink, "_send_raw",
                               side_effect=ConnectionError("remote closed")):
            _run(ilink.cmd_proactive, "u1", "news", key="kn2")
            code, out = _run(ilink.cmd_proactive, "u1", "news", key="kn2")
        self.assertEqual(code, 1)
        self.assertIn("PROACTIVE_QUEUED:kn2", out)
        self.assertEqual(len(_state()["u1"]["queue"]), 1)

    def test_queued_exception_flushes_on_poll(self):
        # c: queued by exception, owner messages -> auto-resend, count ok.
        with mock.patch.object(ilink, "_send_raw",
                               side_effect=ConnectionError("remote closed")):
            _run(ilink.cmd_proactive, "u1", "news", key="kn3")
        inbound = {"code": 0, "get_updates_buf": "c2", "msgs": [{
            "message_type": 1, "from_user_id": "u1",
            "context_token": "ctx-2", "message_id": "in-9",
            "item_list": [{"type": 1, "text_item": {"text": "在"}}]}]}
        with mock.patch.object(ilink, "api", return_value=inbound), \
                mock.patch.object(ilink, "load_owner_ids",
                                  return_value=["u1"]), \
                mock.patch.object(ilink, "_send_raw",
                                  return_value=dict(OK)):
            code, out = _run(ilink.cmd_poll)
        self.assertEqual(code, 0)
        json.loads(out)
        st = _state()["u1"]
        self.assertEqual(st["queue"], [])
        self.assertEqual(st["count"], 1)

    def test_expired_queue_item_dropped_not_sent(self):
        # TTL: item older than PROACTIVE_QUEUE_TTL is dropped at flush,
        # fresh item behind it still sends, quota only counts the fresh.
        now = int(time.time())
        state = {"u1": {"count": 4, "queue": [
            {"key": "old", "text": "stale",
             "at": now - ilink.PROACTIVE_QUEUE_TTL - 60},
            {"key": "new", "text": "fresh", "at": now}]}}
        with open(ilink.PROACTIVE_QUOTA_FILE, "w") as f:
            json.dump(state, f)
        sent = []

        def fake_send(to, ctx, text, token, client_id=None):
            sent.append(text)
            return {"code": 0, "message_id": f"m-{text}"}

        with mock.patch.object(ilink, "_send_raw", side_effect=fake_send):
            ilink._proactive_reset_and_flush("u1")
        self.assertEqual(sent, ["fresh"])
        st = _state()["u1"]
        self.assertEqual(st["queue"], [])
        self.assertEqual(st["count"], 1)


if __name__ == "__main__":
    unittest.main()
