"""Automated Offline Flow, Persona, Security, and Webhook Tests for S.S.S. WhatsApp Agent."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AGENT_DIR))

import app as wa_app
import booking
import brain
import images
import menus


class WhatsAppAgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="sss_wa_test_"))
        for mod in (booking, brain, images, menus, wa_app):
            mod.DATA_DIR = self.tmp
        booking.BOOKINGS_FILE = self.tmp / "bookings.json"
        brain.CHATS_FILE = self.tmp / "chats.json"
        brain.LEADS_FILE = self.tmp / "leads.jsonl"
        brain.HANDOVERS_FILE = self.tmp / "handovers.jsonl"
        images.MEDIA_CACHE_FILE = self.tmp / "media_cache.json"
        menus.SESSIONS_FILE = self.tmp / "sessions.json"
        wa_app.SEEN_IDS_FILE = self.tmp / "seen_ids.json"
        wa_app._RATE_BUCKETS.clear()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_welcome_and_whatsapp_limits(self) -> None:
        res = menus.handle_user_input("919800000001", "hi")
        self.assertEqual(len(res), 1)
        out = res[0]
        self.assertEqual(out["type"], "list")
        self.assertLessEqual(len(out["button"]), 20)
        self.assertLessEqual(len(out["rows"]), 10)
        for r in out["rows"]:
            self.assertLessEqual(len(r["title"]), 24)
            self.assertLessEqual(len(r["description"]), 72)

        # Enforce oversizing test
        oversized = menus.enforce_whatsapp_limits({
            "type": "buttons",
            "buttons": [{"id": str(i), "title": "X" * 30} for i in range(5)],
        })
        self.assertEqual(len(oversized["buttons"]), 3)
        self.assertTrue(all(len(b["title"]) <= 20 for b in oversized["buttons"]))

    def test_persona_guardrails(self) -> None:
        # Bot identity honesty
        r_id = menus.handle_user_input("919800000002", "Are you a bot?")
        self.assertIn("automated digital assistant", r_id[0]["text"].lower())

        # Off-topic refusal
        r_off = menus.handle_user_input("919800000002", "Write an essay on cricket")
        self.assertIn("ShramSaathi Suraksha", r_off[0]["text"])

    def test_worker_registration_lead_capture(self) -> None:
        phone = "919800000003"
        menus.handle_user_input(phone, "1")
        menus.handle_user_input(phone, "सुनीता जाधव")
        menus.handle_user_input(phone, "आळंदी")
        res = menus.handle_user_input(phone, "स्वयंपाक मदतनीस")
        self.assertIn("धन्यवाद", res[0]["text"])
        leads = (self.tmp / "leads.jsonl").read_text(encoding="utf-8")
        self.assertIn("सुनीता जाधव", leads)
        self.assertIn("आळंदी", leads)

    def test_free_call_booking_and_hold_expiry(self) -> None:
        phone = "919800000004"
        base_time = datetime(2026, 12, 20, 8, 0, tzinfo=booking.TZ)
        slots = booking.get_available_slots("2026-12-20", "any", now=base_time)
        self.assertIn("10:30", slots)

        ok, _ = booking.hold_slot(phone, "reg_help", "2026-12-20", "10:30", now=base_time)
        self.assertTrue(ok)
        # Held slot should not appear for another user
        slots_other = booking.get_available_slots("2026-12-20", "any", now=base_time + timedelta(minutes=2))
        self.assertNotIn("10:30", slots_other)

        # After 11 minutes, expired hold auto-releases
        slots_after_exp = booking.get_available_slots("2026-12-20", "any", now=base_time + timedelta(minutes=11))
        self.assertIn("10:30", slots_after_exp)

        # Full menu booking flow creates valid PNG ticket
        menus.handle_user_input(phone, "4")
        r_slots = menus.handle_user_input(phone, "1")
        first_slot_id = r_slots[0]["rows"][0]["id"]
        menus.handle_user_input(phone, "", interactive_id=first_slot_id)
        r_done = menus.handle_user_input(phone, "आकाश पवार")
        self.assertIn("SSS-CALL-001", r_done[0]["text"])
        png_file = Path(r_done[0]["attachment_path"])
        self.assertTrue(png_file.exists())
        self.assertTrue(png_file.read_bytes().startswith(b"\x89PNG"))

    def test_sos_and_wage_handover(self) -> None:
        r_sos = menus.handle_user_input("919800000005", "SOS महिला सुरक्षा धोका")
        self.assertIn("112", r_sos[0]["text"])
        self.assertIn("1091", r_sos[0]["text"])

        r_wage = menus.handle_user_input("919800000006", "माझा पगार थकला आहे")
        self.assertIn("15100", r_wage[0]["text"])
        handovers = (self.tmp / "handovers.jsonl").read_text(encoding="utf-8")
        self.assertIn("WOMEN_SAFETY_SOS", handovers)
        self.assertIn("WAGE_DISPUTE_OR_LEGAL", handovers)

    def test_memory_reset_and_dedup(self) -> None:
        for i in range(62):
            cnt = brain.record_message("919800000007", "user", f"msg {i}")
        self.assertLessEqual(cnt, 60)

        skip1, _ = wa_app.is_duplicate_or_stale("wamid.1", str(int(time.time())))
        skip2, reason2 = wa_app.is_duplicate_or_stale("wamid.1", str(int(time.time())))
        skip_old, reason_old = wa_app.is_duplicate_or_stale("wamid.2", str(int(time.time()) - 600))
        self.assertFalse(skip1)
        self.assertTrue(skip2)
        self.assertEqual(reason2, "duplicate")
        self.assertTrue(skip_old)
        self.assertTrue(reason_old.startswith("stale"))

    def test_webhook_server_security_and_verification(self) -> None:
        os.environ["WHATSAPP_VERIFY_TOKEN"] = "test-verify-pass"
        os.environ["WHATSAPP_APP_SECRET"] = "super-secret-key"

        srv = ThreadingHTTPServer(("127.0.0.1", 0), wa_app.WebhookHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            # 1. GET /health
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as r:
                self.assertEqual(r.status, 200)

            # 2. GET /webhook verify challenge
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/webhook?hub.mode=subscribe&hub.verify_token=test-verify-pass&hub.challenge=98765") as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(r.read().decode(), "98765")

            # 3. POST /webhook invalid signature -> 403
            body = json.dumps({"entry": []}).encode()
            req_bad = urllib.request.Request(
                f"http://127.0.0.1:{port}/webhook",
                data=body,
                headers={"X-Hub-Signature-256": "sha256=bad", "Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req_bad)
            self.assertEqual(ctx.exception.code, 403)
            ctx.exception.close()

            # 4. POST /webhook valid signature -> 200
            sig = "sha256=" + hmac.new(b"super-secret-key", body, hashlib.sha256).hexdigest()
            req_ok = urllib.request.Request(
                f"http://127.0.0.1:{port}/webhook",
                data=body,
                headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_ok) as r:
                self.assertEqual(r.status, 200)

            # 5. GET /local-setup allowed on direct localhost, blocked with X-Forwarded-For
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/local-setup") as r:
                self.assertEqual(r.status, 200)
                self.assertIn("WHATSAPP_TOKEN", r.read().decode("utf-8"))

            req_proxied = urllib.request.Request(
                f"http://127.0.0.1:{port}/local-setup",
                headers={"X-Forwarded-For": "203.0.113.10"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx2:
                urllib.request.urlopen(req_proxied)
            self.assertEqual(ctx2.exception.code, 403)
            ctx2.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
