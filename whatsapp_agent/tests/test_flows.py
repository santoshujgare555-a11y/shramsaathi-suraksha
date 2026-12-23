"""Comprehensive Automated Offline Flow, Trilingual, Security, Concurrency & Admin Tests."""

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
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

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
        with wa_app._RATE_LOCK:
            wa_app._RATE_BUCKETS.clear()
        os.environ.pop("REQUIRE_SIGNATURE", None)
        os.environ.pop("APP_ENV", None)
        os.environ.pop("ADMIN_TOKEN", None)
        os.environ.pop("WHATSAPP_APP_SECRET", None)
        os.environ.pop("WHATSAPP_TOKEN", None)
        os.environ.pop("HANDOVER_ALERT_PHONE", None)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _assert_wa_limits(self, out: dict) -> None:
        if out.get("type") == "list":
            self.assertLessEqual(len(out["button"]), 20)
            self.assertLessEqual(len(out.get("section_title", "")), 24)
            self.assertLessEqual(len(out["rows"]), 10)
            for r in out["rows"]:
                self.assertLessEqual(len(r["title"]), 24, f"Row title too long: {r['title']}")
                self.assertLessEqual(len(r["description"]), 72, f"Row desc too long: {r['description']}")
        elif out.get("type") == "buttons":
            self.assertLessEqual(len(out["buttons"]), 3)
            for b in out["buttons"]:
                self.assertLessEqual(len(b["title"]), 20, f"Button title too long: {b['title']}")

    def test_welcome_trilingual_and_whatsapp_limits(self) -> None:
        phone = "919800000001"
        r_mr = menus.handle_user_input(phone, "hi")[0]
        self.assertEqual(r_mr["type"], "list")
        self._assert_wa_limits(r_mr)
        self.assertIn("कामगार नोंदणी", r_mr["rows"][0]["title"])

        # Switch to Hindi — rows must actually be in Hindi and include Marathi switch back
        r_hi = menus.handle_user_input(phone, "", interactive_id="lang_hi")[0]
        self._assert_wa_limits(r_hi)
        self.assertIn("पंजीकरण", r_hi["rows"][0]["title"])
        self.assertTrue(any(row["id"] == "lang_mr" for row in r_hi["rows"]))

        # Switch to English — rows must actually be in English and include Marathi switch back
        r_en = menus.handle_user_input(phone, "", interactive_id="lang_en")[0]
        self._assert_wa_limits(r_en)
        self.assertIn("Worker Registration", r_en["rows"][0]["title"])
        self.assertTrue(any(row["id"] == "lang_mr" for row in r_en["rows"]))

        # Switch back to Marathi
        r_back = menus.handle_user_input(phone, "", interactive_id="lang_mr")[0]
        self._assert_wa_limits(r_back)
        self.assertIn("कामगार नोंदणी", r_back["rows"][0]["title"])

        # Oversize clamping
        oversized = menus.enforce_whatsapp_limits({
            "type": "buttons",
            "buttons": [{"id": str(i), "title": "X" * 30} for i in range(5)],
        })
        self.assertEqual(len(oversized["buttons"]), 3)
        self.assertTrue(all(len(b["title"]) <= 20 for b in oversized["buttons"]))

    def test_detect_lang_does_not_flip_on_marathi_loanword_or_mid_form(self) -> None:
        self.assertEqual(brain.detect_lang("माझा salary थकला आहे", "mr"), "mr")
        self.assertEqual(brain.detect_lang("मेरा job छूट गया", "hi"), "hi")
        self.assertEqual(brain.detect_lang("Are you a bot?", "mr"), "en")

        phone = "919800000011"
        menus.handle_user_input(phone, "1")  # Marathi reg flow
        menus.handle_user_input(phone, "Sunita Jadhav")
        menus.handle_user_input(phone, "Alandi Pune")
        res = menus.handle_user_input(phone, "Safety Guard Job")
        # Must remain Marathi even though user typed English words in skill field
        self.assertIn("धन्यवाद", res[0]["text"])

    def test_persona_guardrails_and_faqs(self) -> None:
        phone = "919800000002"
        r_id = menus.handle_user_input(phone, "Are you a bot?")
        self.assertIn("automated digital assistant", r_id[0]["text"].lower())

        r_off = menus.handle_user_input(phone, "Write an essay on cricket")
        self.assertIn("ShramSaathi Suraksha", r_off[0]["text"])

        r_card = menus.handle_user_input(phone, "How to get ID card?")
        self.assertEqual(r_card[0]["tag"], "faq_id_card")

        r_agr = menus.handle_user_input(phone, "Tell me about 17 point agreement")
        self.assertEqual(r_agr[0]["tag"], "faq_agreement")

        r_sec = menus.handle_user_input(phone, "Which sectors are covered?")
        self.assertEqual(r_sec[0]["tag"], "faq_sectors")

        r_hl = menus.handle_user_input(phone, "Emergency helpline number")
        self.assertIn("15100", r_hl[0]["text"])

    def test_worker_registration_validation_and_cancel(self) -> None:
        phone = "919800000003"
        menus.handle_user_input(phone, "1")
        r_bad = menus.handle_user_input(phone, "A")
        self.assertIn("२", r_bad[0]["text"])
        r_cancel = menus.handle_user_input(phone, "CANCEL")
        self.assertIn("रद्द", r_cancel[0]["text"])
        self.assertEqual(menus.get_session_step(phone), "idle")

        menus.handle_user_input(phone, "1")
        menus.handle_user_input(phone, "सुनीता जाधव")
        menus.handle_user_input(phone, "आळंदी")
        res = menus.handle_user_input(phone, "स्वयंपाक मदतनीस")
        self.assertIn("धन्यवाद", res[0]["text"])
        leads = brain.get_leads()
        self.assertEqual(len(leads), 1)
        self.assertEqual(leads[0]["name"], "सुनीता जाधव")

    def test_free_call_booking_day_picker_cancel_and_monotonic_ids(self) -> None:
        phone = "919800000004"
        base_time = datetime(2026, 12, 20, 8, 0, tzinfo=booking.get_tz())
        slots = booking.get_available_slots("2026-12-20", "any", now=base_time)
        self.assertIn("10:30", slots)

        ok, _ = booking.hold_slot(phone, "reg_help", "2026-12-20", "10:30", now=base_time)
        self.assertTrue(ok)
        slots_other = booking.get_available_slots("2026-12-20", "any", now=base_time + timedelta(minutes=2))
        self.assertNotIn("10:30", slots_other)
        slots_after_exp = booking.get_available_slots("2026-12-20", "any", now=base_time + timedelta(minutes=11))
        self.assertIn("10:30", slots_after_exp)

        # Full menu booking flow (handles both day-picker and auto-tomorrow rollover!)
        menus.handle_user_input(phone, "4")
        r_after_type = menus.handle_user_input(phone, "1")[0]
        self._assert_wa_limits(r_after_type)
        if r_after_type["type"] == "buttons":
            tmrw_btn = r_after_type["buttons"][-1]["id"]
            r_slots = menus.handle_user_input(phone, "", interactive_id=tmrw_btn)[0]
        else:
            r_slots = r_after_type
        self._assert_wa_limits(r_slots)
        first_slot_id = r_slots["rows"][0]["id"]
        menus.handle_user_input(phone, "", interactive_id=first_slot_id)
        r_done = menus.handle_user_input(phone, "Akash Pawar")
        self.assertIn("SSS-CALL-001", r_done[0]["text"])
        png_file = Path(r_done[0]["attachment_path"])
        self.assertTrue(png_file.exists())
        self.assertTrue(png_file.read_bytes().startswith(b"\x89PNG"))

        # View & cancel booking via menu 7
        r_list = menus.handle_user_input(phone, "7")[0]
        self.assertIn("SSS-CALL-001", r_list["text"])
        r_can = menus.handle_user_input(phone, "SSS-CALL-001")[0]
        self.assertIn("रद्द", r_can["text"])

        # Next booking must get SSS-CALL-002 (monotonic, never reuses 001)
        ok2, h2 = booking.hold_slot(phone, "wage_help", "2026-12-25", "11:15", now=base_time)
        self.assertTrue(ok2)
        ok3, bk2 = booking.confirm_free_booking(phone, "Meena", "Wage", now=base_time)
        self.assertTrue(ok3)
        self.assertEqual(bk2["ticket_id"], "SSS-CALL-002")

    def test_concurrent_double_booking_prevented(self) -> None:
        base_time = datetime(2026, 12, 26, 8, 0, tzinfo=booking.get_tz())
        results: list[bool] = []
        lock = threading.Lock()

        def try_hold(idx: int) -> None:
            ok, _ = booking.hold_slot(f"919800001{idx:03d}", "reg_help", "2026-12-26", "10:30", now=base_time)
            with lock:
                results.append(ok)

        threads = [threading.Thread(target=try_hold, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(results), 1, f"Expected exactly 1 winner, got {results}")

    def test_sos_location_evidence_and_unique_handover_ids(self) -> None:
        r_sos = menus.handle_user_input("919800000005", "SOS महिला सुरक्षा धोका")
        self.assertIn("112", r_sos[0]["text"])
        r_wage = menus.handle_user_input("919800000006", "माझा पगार थकला आहे")
        self.assertIn("15100", r_wage[0]["text"])

        r_loc = menus.handle_location_message("919800000008", 18.677, 73.898, name="Alandi")
        self.assertIn("maps.google.com/?q=18.677,73.898", r_loc[0]["text"])
        self.assertTrue(r_loc[0]["handover"]["urgent"])

        # Complaint image evidence
        menus.handle_user_input("919800000009", "5")
        r_ev = menus.handle_unsupported_media("919800000009", "image", media_id="mid_999", caption="Salary slip")
        self.assertIn("handover", r_ev[0])
        self.assertEqual(r_ev[0]["handover"]["media_id"], "mid_999")

        handovers = brain.get_handovers()
        ids = [h["handover_id"] for h in handovers]
        self.assertEqual(len(ids), len(set(ids)), "Handover IDs must be unique even in same second!")

        # Status update works
        self.assertTrue(brain.update_handover_status(ids[0], "resolved"))
        updated = next(h for h in brain.get_handovers() if h["handover_id"] == ids[0])
        self.assertEqual(updated["status"], "resolved")

    def test_images_font_complete_and_media_cache_ttl(self) -> None:
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-:./&()#":
            self.assertIn(ch, images.FONT_5X7, f"Missing glyph: {ch}")
        png_path = images.generate_ticket_png("SSS-CALL-099", "2026-12-26", "10:30", name_hint="VIJAY WAGH")
        self.assertTrue(png_path.read_bytes().startswith(b"\x89PNG"))

        # Test TTL cache hit and invalidation
        fake_resp = mock.MagicMock()
        fake_resp.read.return_value = json.dumps({"id": "media_abc"}).encode("utf-8")
        fake_resp.__enter__.return_value = fake_resp
        with mock.patch("urllib.request.urlopen", return_value=fake_resp) as m_open:
            mid1 = images.get_or_upload_media(png_path, "123", "tok")
            mid2 = images.get_or_upload_media(png_path, "123", "tok")
            self.assertEqual(mid1, "media_abc")
            self.assertEqual(mid2, "media_abc")
            self.assertEqual(m_open.call_count, 1)
            images.invalidate_media_cache(png_path, "123")
            mid3 = images.get_or_upload_media(png_path, "123", "tok")
            self.assertEqual(mid3, "media_abc")
            self.assertEqual(m_open.call_count, 2)

    def test_memory_reset_dedup_and_handover_alert(self) -> None:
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

        os.environ["WHATSAPP_TOKEN"] = "tok"
        os.environ["WHATSAPP_PHONE_NUMBER_ID"] = "pid"
        os.environ["HANDOVER_ALERT_PHONE"] = "919900000099"
        with mock.patch.object(wa_app, "_graph_post", return_value={"messages": [{"id": "1"}]}) as m_post:
            ok = wa_app.send_handover_alert({
                "handover_id": "HO-TEST-1",
                "urgent": True,
                "category": "WOMEN_SAFETY_SOS",
                "phone": "919800000005",
                "ts": "2026-12-23 10:00 IST",
                "summary": "Help needed",
            })
            self.assertTrue(ok)
            self.assertEqual(m_post.call_count, 1)
            sent_payload = m_post.call_args[0][1]
            self.assertEqual(sent_payload["to"], "919900000099")
            self.assertIn("URGENT", sent_payload["text"]["body"])

    def test_require_signature_fail_closed(self) -> None:
        os.environ["REQUIRE_SIGNATURE"] = "1"
        os.environ.pop("WHATSAPP_APP_SECRET", None)
        self.assertFalse(wa_app.verify_meta_signature(b"{}", "", ""))
        os.environ["REQUIRE_SIGNATURE"] = "0"
        os.environ["APP_ENV"] = "production"
        self.assertFalse(wa_app.verify_meta_signature(b"{}", "", ""))

    def test_webhook_server_security_admin_and_csv(self) -> None:
        os.environ["WHATSAPP_VERIFY_TOKEN"] = "test-verify-pass"
        os.environ["WHATSAPP_APP_SECRET"] = "super-secret-key"
        os.environ["ADMIN_TOKEN"] = "adm-secret"

        # Seed one handover, lead, and booking for /admin
        ho = brain.log_handover("919811111111", "WOMEN_SAFETY_SOS", "Test SOS", urgent=True)
        brain.save_lead({"phone": "919822222222", "name": "Ravi", "area": "Pune", "skill": "Catering", "type": "worker_registration"})

        srv = ThreadingHTTPServer(("127.0.0.1", 0), wa_app.WebhookHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            # 1. GET /health
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as r:
                self.assertEqual(r.status, 200)
                health = json.loads(r.read().decode())
                self.assertTrue(health["signature_enforced"])

            # 2. GET /webhook verify challenge
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/webhook?hub.mode=subscribe&hub.verify_token=test-verify-pass&hub.challenge=98765"
            ) as r:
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

            # 4. POST /webhook valid signature with failed delivery status -> 200
            status_body = json.dumps({
                "entry": [{
                    "changes": [{
                        "value": {
                            "statuses": [{
                                "id": "wamid.fail",
                                "recipient_id": "919811111111",
                                "status": "failed",
                                "errors": [{"code": 131030, "title": "Recipient phone not in allowed list"}],
                            }]
                        }
                    }]
                }]
            }).encode()
            sig = "sha256=" + hmac.new(b"super-secret-key", status_body, hashlib.sha256).hexdigest()
            req_ok = urllib.request.Request(
                f"http://127.0.0.1:{port}/webhook",
                data=status_body,
                headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_ok) as r:
                self.assertEqual(r.status, 200)

            # 5. /local-setup & /admin localhost allowed, proxied without token blocked
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/local-setup") as r:
                self.assertEqual(r.status, 200)
                page = r.read().decode("utf-8")
                self.assertIn("HANDOVER_ALERT_PHONE", page)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/admin") as r:
                self.assertEqual(r.status, 200)
                self.assertIn(ho["handover_id"], r.read().decode("utf-8"))

            req_proxied = urllib.request.Request(
                f"http://127.0.0.1:{port}/admin",
                headers={"X-Forwarded-For": "203.0.113.10"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx2:
                urllib.request.urlopen(req_proxied)
            self.assertEqual(ctx2.exception.code, 403)
            ctx2.exception.close()

            # 6. Proxied /admin with valid Bearer ADMIN_TOKEN -> 200
            req_auth = urllib.request.Request(
                f"http://127.0.0.1:{port}/admin",
                headers={"X-Forwarded-For": "203.0.113.10", "Authorization": "Bearer adm-secret"},
            )
            with urllib.request.urlopen(req_auth) as r:
                self.assertEqual(r.status, 200)

            # 7. CSV export + resolve action
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/admin/export/leads.csv") as r:
                self.assertEqual(r.status, 200)
                self.assertIn("Ravi", r.read().decode("utf-8-sig"))

            form_data = urllib.parse.urlencode({"handover_id": ho["handover_id"], "status": "resolved"}).encode()
            req_res = urllib.request.Request(f"http://127.0.0.1:{port}/admin/handover", data=form_data, method="POST")
            with urllib.request.urlopen(req_res) as r:
                self.assertEqual(r.status, 200)
            self.assertEqual(brain.get_handovers()[0]["status"], "resolved")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
