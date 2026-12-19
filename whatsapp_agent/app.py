"""ShramSaathi Suraksha (S.S.S.) WhatsApp Cloud API Bot — Zero-Dependency Python 3.11+."""

from __future__ import annotations

import html
import hashlib
import hmac
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from images import ASSETS_DIR, get_or_upload_media
from menus import enforce_whatsapp_limits, handle_user_input

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SEEN_IDS_FILE = DATA_DIR / "seen_ids.json"
RATE_LIMIT_WINDOW_SEC = 600
RATE_LIMIT_MAX_MSGS = 25
STALE_MESSAGE_SEC = 300

_SEEN_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, list[float]] = {}


def load_dotenv(env_path: Path | None = None) -> dict[str, str]:
    target = env_path or (BASE_DIR / ".env")
    env = {}
    if target.exists():
        for raw_line in target.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    for k, v in env.items():
        os.environ.setdefault(k, v)
    return env


def verify_meta_signature(raw_body: bytes, sig_header: str, app_secret: str) -> bool:
    """Verify X-Hub-Signature-256 against raw request bytes using HMAC-SHA256."""
    if not app_secret:
        return True  # Local offline test mode when App Secret is not set yet
    if not sig_header or not sig_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig_header.strip())


def is_duplicate_or_stale(msg_id: str, ts_str: str | None) -> tuple[bool, str]:
    """Ignore duplicate message IDs and redelivered messages older than ~5 minutes."""
    if ts_str:
        try:
            age = time.time() - int(ts_str)
            if age > STALE_MESSAGE_SEC:
                return True, f"stale({int(age)}s)"
        except ValueError:
            pass

    if not msg_id:
        return False, ""

    with _SEEN_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        seen = []
        if SEEN_IDS_FILE.exists():
            try:
                seen = json.loads(SEEN_IDS_FILE.read_text(encoding="utf-8"))
            except Exception:
                seen = []
        if msg_id in seen:
            return True, "duplicate"
        seen.append(msg_id)
        seen = seen[-500:]
        SEEN_IDS_FILE.write_text(json.dumps(seen), encoding="utf-8")
    return False, ""


def is_rate_limited(phone: str) -> bool:
    now = time.time()
    bucket = [t for t in _RATE_BUCKETS.get(phone, []) if now - t < RATE_LIMIT_WINDOW_SEC]
    bucket.append(now)
    _RATE_BUCKETS[phone] = bucket
    return len(bucket) > RATE_LIMIT_MAX_MSGS


def _graph_post(path: str, payload: dict, token: str) -> dict | None:
    url = f"https://graph.facebook.com/v21.0/{path.lstrip('/')}"
    data = json.dumps(payload).encode("utf-8")
    for attempt in range(3):
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="ignore")[:240]
            except Exception:
                pass
            print(f"[whatsapp] HTTP {exc.code} attempt={attempt + 1} body={err_body}")
            if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            return None
        except Exception as exc:
            print(f"[error] whatsapp send failed: {exc}")
            return None
    return None


def mark_read_and_typing(msg_id: str) -> None:
    token = os.environ.get("WHATSAPP_TOKEN", "")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    if not token or not phone_id or not msg_id:
        return
    _graph_post(
        f"{phone_id}/messages",
        {
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": msg_id,
            "typing_indicator": {"type": "text"},
        },
        token,
    )


def send_whatsapp_payload(to_phone: str, msg: dict) -> None:
    """Send text, interactive list/buttons, and optional media via Meta Cloud API."""
    token = os.environ.get("WHATSAPP_TOKEN", "")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    msg = enforce_whatsapp_limits(msg)

    if not token or not phone_id:
        print(f"[out] (offline) to={to_phone} type={msg.get('type')} body={msg.get('body', msg.get('text', ''))[:90]}")
        return

    # Optional image attachment (poster or ticket PNG)
    attach_path = None
    if msg.get("attachment_path"):
        attach_path = Path(msg["attachment_path"])
    elif msg.get("attachment"):
        attach_path = ASSETS_DIR / msg["attachment"]

    if attach_path and attach_path.exists():
        try:
            media_id = get_or_upload_media(attach_path, phone_id, token)
            if media_id:
                _graph_post(
                    f"{phone_id}/messages",
                    {
                        "messaging_product": "whatsapp",
                        "to": to_phone,
                        "type": "image",
                        "image": {"id": media_id},
                    },
                    token,
                )
        except Exception as exc:
            print(f"[error] media upload skipped: {exc}")

    mtype = msg.get("type", "text")
    if mtype == "list":
        payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": msg["body"][:1024]},
                "action": {
                    "button": msg["button"],
                    "sections": [{"title": "पर्याय", "rows": msg["rows"]}],
                },
            },
        }
    elif mtype == "buttons":
        payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": msg["body"][:1024]},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": b["id"], "title": b["title"]}}
                        for b in msg["buttons"]
                    ]
                },
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "text",
            "text": {"preview_url": True, "body": msg.get("text", "")[:4096]},
        }

    _graph_post(f"{phone_id}/messages", payload, token)
    print(f"[out] sent to={to_phone} type={mtype}")


def process_webhook_payload(data: dict) -> None:
    """Process Meta webhook JSON inside background thread."""
    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for message in value.get("messages", []):
                    phone = message.get("from", "")
                    msg_id = message.get("id", "")
                    ts_str = message.get("timestamp")
                    skip, reason = is_duplicate_or_stale(msg_id, ts_str)
                    if skip:
                        print(f"[in] skipped id={msg_id} reason={reason}")
                        continue

                    if is_rate_limited(phone):
                        send_whatsapp_payload(phone, {"type": "text", "text": "कृपया थोड्या वेळाने प्रयत्न करा (Rate limit). तातडीच्या मदतीसाठी 112/1091 वर कॉल करा."})
                        continue

                    mark_read_and_typing(msg_id)
                    mtype = message.get("type")
                    if mtype == "text":
                        body = message.get("text", {}).get("body", "")
                        print(f"[in] from={phone} text={body[:80]}")
                        replies = handle_user_input(phone, body)
                    elif mtype == "interactive":
                        inter = message.get("interactive", {})
                        itype = inter.get("type")
                        sel = inter.get(itype, {}) if itype else {}
                        inter_id = sel.get("id", "")
                        inter_title = sel.get("title", "")
                        print(f"[tap] from={phone} id={inter_id} title={inter_title}")
                        replies = handle_user_input(phone, inter_title, interactive_id=inter_id)
                    else:
                        print(f"[in] unsupported type={mtype} from={phone}")
                        replies = [{"type": "text", "text": "कृपया टेक्स्ट मेसेज लिहा किंवा दिलेल्या बटणांमधून पर्याय निवडा (Audio/Sticker समर्थित नाही). मुख्य मेन्यूसाठी *MENU* लिहा."}]

                    for r in replies:
                        send_whatsapp_payload(phone, r)
    except Exception as exc:
        print(f"[error] webhook processing failed: {exc}")


def _update_env_file(updates: dict[str, str], env_path: Path | None = None) -> None:
    target = env_path or (BASE_DIR / ".env")
    existing_lines = target.read_text(encoding="utf-8").splitlines() if target.exists() else []
    seen_keys = set()
    out_lines = []
    for raw in existing_lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "=" not in raw:
            out_lines.append(raw)
            continue
        k, _ = raw.split("=", 1)
        key = k.strip()
        seen_keys.add(key)
        if key in updates and updates[key] != "":
            out_lines.append(f"{key}={updates[key]}")
            os.environ[key] = updates[key]
        else:
            out_lines.append(raw)
    for key, val in updates.items():
        if key not in seen_keys and val != "":
            out_lines.append(f"{key}={val}")
            os.environ[key] = val
    target.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def subscribe_app_to_waba() -> str:
    """Verify token validity and link Meta App to WABA via POST/GET subscribed_apps."""
    token = os.environ.get("WHATSAPP_TOKEN", "")
    waba_id = os.environ.get("WHATSAPP_BUSINESS_ACCOUNT_ID", "")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    if not token or not waba_id:
        return "WHATSAPP_TOKEN किंवा WABA ID रिकामा आहे."

    # Quick token sanity check against Phone Number ID
    if phone_id:
        chk_req = urllib.request.Request(
            f"https://graph.facebook.com/v21.0/{phone_id}?fields=display_phone_number,verified_name",
            headers={"Authorization": f"Bearer {token}"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(chk_req, timeout=15) as r:
                info = json.loads(r.read().decode("utf-8"))
                num_label = info.get("display_phone_number", "ok")
        except urllib.error.HTTPError as exc:
            return f"❌ Token अवैध किंवा एक्सपायर झाला आहे (HTTP {exc.code}). कृपया Meta मध्ये 'Generate token' वर टॅप करून ताजा Token घ्या."
        except Exception as exc:
            return f"Token तपासणी त्रुटी: {exc}"
    else:
        num_label = "ok"

    post_res = _graph_post(f"{waba_id}/subscribed_apps", {}, token)
    url = f"https://graph.facebook.com/v21.0/{waba_id}/subscribed_apps"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            get_res = json.loads(resp.read().decode("utf-8"))
        linked = len(get_res.get("data", [])) > 0
        return f"Token वैध ({num_label}) ✓ | WABA लिंक: {'सक्रिय (Subscribed) ✓' if linked else 'प्रलंबित'} (POST ok={bool(post_res)})"
    except Exception as exc:
        return f"WABA तपासणी त्रुटी: {exc}"


def _render_local_setup_html(notice: str = "") -> bytes:
    tok_len = len(os.environ.get("WHATSAPP_TOKEN", ""))
    sec_len = len(os.environ.get("WHATSAPP_APP_SECRET", ""))
    pid = html.escape(os.environ.get("WHATSAPP_PHONE_NUMBER_ID", ""))
    wid = html.escape(os.environ.get("WHATSAPP_BUSINESS_ACCOUNT_ID", ""))
    vtok = html.escape(os.environ.get("WHATSAPP_VERIFY_TOKEN", "sss_verify_2026"))
    note_html = f"<div style='background:#DCFCE7;border:1px solid #16A34A;padding:10px;border-radius:8px;margin-bottom:12px;'>{html.escape(notice)}</div>" if notice else ""
    body = f"""<!DOCTYPE html><html lang="mr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>S.S.S. WhatsApp Local Setup</title>
<style>body{{font-family:system-ui,sans-serif;max-width:520px;margin:18px auto;padding:14px;background:#FFFBF5;color:#0F2942;}}
.card{{background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:16px;box-shadow:0 4px 12px rgba(0,0,0,.06);}}
label{{display:block;font-weight:700;font-size:.88rem;margin:10px 0 4px;}}
input{{width:100%;padding:10px;border:1.5px solid #CBD5E1;border-radius:8px;box-sizing:border-box;}}
button{{margin-top:14px;width:100%;padding:12px;border:none;border-radius:10px;background:#F97316;color:#fff;font-weight:800;font-size:1rem;cursor:pointer;}}</style></head>
<body><div class="card"><h2>🔐 S.S.S. WhatsApp सुरक्षित सेटअप</h2>
<p style="font-size:.84rem;color:#4B5563;">हे पेज फक्त तुमच्या फोनवर (<code>127.0.0.1</code>) उघडते; इंटरनेटवरून बंद आहे.</p>
{note_html}
<form method="POST" action="/local-setup">
<label>WHATSAPP_TOKEN (सध्याची लांबी: {tok_len})</label>
<input type="password" name="WHATSAPP_TOKEN" placeholder="नवीन Token पेस्ट करा (आधीचाच ठेवायचा असल्यास रिकामे सोडा)" />
<label>WHATSAPP_APP_SECRET (सध्याची लांबी: {sec_len})</label>
<input type="password" name="WHATSAPP_APP_SECRET" placeholder="App Secret पेस्ट करा (आधीचाच ठेवायचा असल्यास रिकामे सोडा)" />
<label>WHATSAPP_PHONE_NUMBER_ID</label>
<input type="text" name="WHATSAPP_PHONE_NUMBER_ID" value="{pid}" required />
<label>WHATSAPP_BUSINESS_ACCOUNT_ID</label>
<input type="text" name="WHATSAPP_BUSINESS_ACCOUNT_ID" value="{wid}" required />
<label>WHATSAPP_VERIFY_TOKEN (Meta Webhook मध्ये हाच पासवर्ड टाका)</label>
<input type="text" name="WHATSAPP_VERIFY_TOKEN" value="{vtok}" required />
<button type="submit">सेव्ह करा आणि WABA लिंक तपासा ✓</button>
</form></div></body></html>"""
    return body.encode("utf-8")


class WebhookHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return  # Keep stdout clean with our structured tags

    def _is_direct_localhost(self) -> bool:
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            return False
        for hdr in ("X-Forwarded-For", "CF-Connecting-IP", "Forwarded"):
            if self.headers.get(hdr):
                return False
        return True

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True, "brand": "ShramSaathi Suraksha S.S.S."}).encode())
            return

        if parsed.path == "/local-setup":
            if not self._is_direct_localhost():
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Forbidden: localhost only")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(_render_local_setup_html())
            return

        if parsed.path == "/webhook":
            qs = urllib.parse.parse_qs(parsed.query)
            mode = qs.get("hub.mode", [""])[0]
            token = qs.get("hub.verify_token", [""])[0]
            challenge = qs.get("hub.challenge", [""])[0]
            expected = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
            if mode == "subscribe" and expected and hmac.compare_digest(token, expected):
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(challenge.encode("utf-8"))
                print("[whatsapp] webhook verified")
                return
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b"Forbidden")
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/local-setup":
            if not self._is_direct_localhost():
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Forbidden: localhost only")
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw_form = self.rfile.read(length).decode("utf-8", errors="ignore")
            form = urllib.parse.parse_qs(raw_form)
            updates = {}
            for key in ("WHATSAPP_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_BUSINESS_ACCOUNT_ID", "WHATSAPP_VERIFY_TOKEN"):
                val = form.get(key, [""])[0].strip()
                if val:
                    updates[key] = val
            _update_env_file(updates)
            waba_status = subscribe_app_to_waba()
            print(f"[whatsapp] local-setup saved keys={list(updates.keys())} {waba_status}")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(_render_local_setup_html(f".env सेव्ह झाले! {waba_status}"))
            return

        if parsed.path != "/webhook":
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length)
        sig = self.headers.get("X-Hub-Signature-256", "")
        app_secret = os.environ.get("WHATSAPP_APP_SECRET", "")

        if not verify_meta_signature(raw_body, sig, app_secret):
            print("[error] invalid X-Hub-Signature-256")
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b"Invalid signature")
            return

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            self.send_response(400)
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status":"accepted"}')

        threading.Thread(target=process_webhook_payload, args=(payload,), daemon=True).start()


def run_terminal_chat() -> None:
    print("=== श्रमसाथी सुरक्षा (S.S.S.) WhatsApp Agent — Terminal Test Mode ===")
    print("बाहेर पडण्यासाठी 'exit' लिहा. सुरू करण्यासाठी 'hi' पाठवा.\n")
    phone = "919999999999"
    while True:
        try:
            user_msg = input("तुम्ही > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nबंद केले.")
            break
        if user_msg.lower() in ("exit", "quit"):
            break
        if not user_msg:
            continue
        replies = handle_user_input(phone, user_msg)
        for r in replies:
            print("\n🤖 बोट >")
            if r.get("attachment") or r.get("attachment_path"):
                print(f"   [चित्र संलग्नक: {r.get('attachment') or r.get('attachment_path')}]")
            print(r.get("body") or r.get("text", ""))
            for row in r.get("rows", []):
                print(f"   - {row['title']} ({row['description']})")
            for btn in r.get("buttons", []):
                print(f"   [बटण: {btn['title']}]")
        print()


def run_server() -> None:
    load_dotenv()
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), WebhookHandler)
    print(f"ShramSaathi Suraksha WhatsApp Webhook listening on http://0.0.0.0:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    load_dotenv()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if cmd == "chat":
        run_terminal_chat()
    else:
        run_server()
