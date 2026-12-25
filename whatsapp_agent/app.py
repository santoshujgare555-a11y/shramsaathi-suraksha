"""ShramSaathi Suraksha (S.S.S.) WhatsApp Cloud API Bot — Zero-Dependency Python 3.11+."""

from __future__ import annotations

import csv
import hashlib
import hmac
import html
import io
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

from booking import get_all_bookings, update_booking_status
from brain import (
    atomic_write_text,
    get_chats_summary,
    get_handovers,
    get_leads,
    get_web_app_url,
    update_handover_status,
)
from images import ASSETS_DIR, get_or_upload_media, invalidate_media_cache
from menus import (
    SECTION_TITLES,
    enforce_whatsapp_limits,
    get_session_lang,
    handle_location_message,
    handle_unsupported_media,
    handle_user_input,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SEEN_IDS_FILE = DATA_DIR / "seen_ids.json"
RATE_LIMIT_WINDOW_SEC = 600
RATE_LIMIT_MAX_MSGS = 25
STALE_MESSAGE_SEC = 300
MAX_WEBHOOK_BYTES = 2 * 1024 * 1024
MAX_FORM_BYTES = 64 * 1024

_SEEN_LOCK = threading.RLock()
_RATE_LOCK = threading.RLock()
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


def _require_signature() -> bool:
    if os.environ.get("REQUIRE_SIGNATURE", "").strip().lower() in ("1", "true", "yes"):
        return True
    return os.environ.get("APP_ENV", "").strip().lower() in ("prod", "production")


def verify_meta_signature(raw_body: bytes, sig_header: str, app_secret: str) -> bool:
    """Verify X-Hub-Signature-256 against raw request bytes using HMAC-SHA256."""
    if not app_secret:
        # Fail closed in production / REQUIRE_SIGNATURE=1; allow offline test mode otherwise
        return not _require_signature()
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
                if not isinstance(seen, list):
                    seen = []
            except Exception:
                seen = []
        if msg_id in seen:
            return True, "duplicate"
        seen.append(msg_id)
        seen = seen[-500:]
        atomic_write_text(SEEN_IDS_FILE, json.dumps(seen))
    return False, ""


def is_rate_limited(phone: str) -> bool:
    now = time.time()
    with _RATE_LOCK:
        # Periodically prune completely stale phone buckets to cap memory
        if len(_RATE_BUCKETS) > 500:
            stale_keys = [
                k for k, ts_list in _RATE_BUCKETS.items()
                if not ts_list or (now - ts_list[-1]) >= RATE_LIMIT_WINDOW_SEC
            ]
            for k in stale_keys:
                _RATE_BUCKETS.pop(k, None)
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


def send_handover_alert(handover: dict) -> bool:
    """Notify HANDOVER_ALERT_PHONE on WhatsApp when SOS, complaint, or human handover is logged."""
    alert_phone = os.environ.get("HANDOVER_ALERT_PHONE", "").strip().lstrip("+")
    token = os.environ.get("WHATSAPP_TOKEN", "")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    if not alert_phone or not handover:
        return False
    urgency = "🚨 URGENT" if handover.get("urgent") else "📩 NEW"
    text = (
        f"{urgency} S.S.S. HANDOVER\n"
        f"• Ref: {handover.get('handover_id')}\n"
        f"• Category: {handover.get('category')}\n"
        f"• From: {handover.get('phone')}\n"
        f"• Time: {handover.get('ts')}\n"
        f"• Details: {handover.get('summary', '')[:250]}"
    )
    if not token or not phone_id:
        print(f"[alert] (offline) to={alert_phone} ref={handover.get('handover_id')}")
        return False
    res = _graph_post(
        f"{phone_id}/messages",
        {
            "messaging_product": "whatsapp",
            "to": alert_phone,
            "type": "text",
            "text": {"preview_url": True, "body": text[:4096]},
        },
        token,
    )
    ok = bool(res)
    print(f"[alert] to={alert_phone} ref={handover.get('handover_id')} ok={ok}")
    return ok


def send_whatsapp_payload(to_phone: str, msg: dict) -> None:
    """Send text, interactive list/buttons, and optional media via Meta Cloud API."""
    token = os.environ.get("WHATSAPP_TOKEN", "")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    msg = enforce_whatsapp_limits(msg)

    if not token or not phone_id:
        print(f"[out] (offline) to={to_phone} type={msg.get('type')} body={msg.get('body', msg.get('text', ''))[:90]}")
        return

    # Optional image attachment (poster or ticket PNG) with expired-media-ID retry
    attach_path = None
    if msg.get("attachment_path"):
        attach_path = Path(msg["attachment_path"])
    elif msg.get("attachment"):
        attach_path = ASSETS_DIR / msg["attachment"]

    if attach_path and attach_path.exists():
        try:
            media_id = get_or_upload_media(attach_path, phone_id, token)
            if media_id:
                img_res = _graph_post(
                    f"{phone_id}/messages",
                    {
                        "messaging_product": "whatsapp",
                        "to": to_phone,
                        "type": "image",
                        "image": {"id": media_id},
                    },
                    token,
                )
                if img_res is None:
                    invalidate_media_cache(attach_path, phone_id)
                    fresh_id = get_or_upload_media(attach_path, phone_id, token, force_refresh=True)
                    if fresh_id:
                        _graph_post(
                            f"{phone_id}/messages",
                            {
                                "messaging_product": "whatsapp",
                                "to": to_phone,
                                "type": "image",
                                "image": {"id": fresh_id},
                            },
                            token,
                        )
        except Exception as exc:
            print(f"[error] media upload skipped: {exc}")

    mtype = msg.get("type", "text")
    if mtype == "list":
        sec_title = msg.get("section_title") or SECTION_TITLES.get(get_session_lang(to_phone), "Options")
        payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": msg["body"][:1024]},
                "action": {
                    "button": msg["button"],
                    "sections": [{"title": sec_title[:24], "rows": msg["rows"]}],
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
    """Process Meta webhook JSON (messages + delivery statuses) inside background thread."""
    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})

                # 1. Log delivery statuses (especially failures like 131030/131047)
                for st in value.get("statuses", []):
                    status = st.get("status", "")
                    if status == "failed":
                        errs = st.get("errors", [])
                        err_summary = "; ".join(
                            f"{e.get('code')}:{e.get('title', '')}" for e in errs
                        ) or "unknown"
                        print(f"[status] FAILED to={st.get('recipient_id')} id={st.get('id')} err={err_summary}")
                    elif status:
                        print(f"[status] {status} to={st.get('recipient_id')} id={st.get('id')}")

                # 2. Handle inbound messages
                for message in value.get("messages", []):
                    phone = message.get("from", "")
                    msg_id = message.get("id", "")
                    ts_str = message.get("timestamp")
                    skip, reason = is_duplicate_or_stale(msg_id, ts_str)
                    if skip:
                        print(f"[in] skipped id={msg_id} reason={reason}")
                        continue

                    if is_rate_limited(phone):
                        send_whatsapp_payload(
                            phone,
                            {
                                "type": "text",
                                "text": "कृपया थोड्या वेळाने प्रयत्न करा (Rate limit). तातडीच्या मदतीसाठी 112/1091 वर कॉल करा.",
                            },
                        )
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
                    elif mtype == "button":
                        btn = message.get("button", {})
                        btn_payload = btn.get("payload", "") or btn.get("text", "")
                        print(f"[btn] from={phone} payload={btn_payload}")
                        replies = handle_user_input(phone, btn.get("text", ""), interactive_id=btn_payload)
                    elif mtype == "location":
                        loc = message.get("location", {})
                        lat = loc.get("latitude", "")
                        lng = loc.get("longitude", "")
                        print(f"[loc] from={phone} lat={lat} lng={lng}")
                        replies = handle_location_message(
                            phone,
                            lat,
                            lng,
                            name=loc.get("name", ""),
                            address=loc.get("address", ""),
                        )
                    elif mtype in ("image", "document"):
                        media_obj = message.get(mtype, {})
                        media_id = media_obj.get("id", "")
                        caption = media_obj.get("caption", "") or media_obj.get("filename", "")
                        print(f"[media] from={phone} type={mtype} id={media_id}")
                        replies = handle_unsupported_media(phone, mtype, media_id=media_id, caption=caption)
                    else:
                        print(f"[in] unsupported type={mtype} from={phone}")
                        replies = handle_unsupported_media(phone, str(mtype or "unknown"))

                    for r in replies:
                        send_whatsapp_payload(phone, r)
                        if r.get("handover"):
                            send_handover_alert(r["handover"])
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
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass


def subscribe_app_to_waba() -> str:
    """Verify token validity and link Meta App to WABA via POST/GET subscribed_apps."""
    token = os.environ.get("WHATSAPP_TOKEN", "")
    waba_id = os.environ.get("WHATSAPP_BUSINESS_ACCOUNT_ID", "")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    if not token or not waba_id:
        return "WHATSAPP_TOKEN किंवा WABA ID रिकामा आहे."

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


def _build_csv(rows: list[dict], fields: list[str]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r.get(k, "") for k in fields})
    return buf.getvalue().encode("utf-8-sig")


def _render_local_setup_html(notice: str = "") -> bytes:
    tok_len = len(os.environ.get("WHATSAPP_TOKEN", ""))
    sec_len = len(os.environ.get("WHATSAPP_APP_SECRET", ""))
    pid = html.escape(os.environ.get("WHATSAPP_PHONE_NUMBER_ID", ""))
    wid = html.escape(os.environ.get("WHATSAPP_BUSINESS_ACCOUNT_ID", ""))
    vtok = html.escape(os.environ.get("WHATSAPP_VERIFY_TOKEN", "sss_verify_2026"))
    alert_p = html.escape(os.environ.get("HANDOVER_ALERT_PHONE", ""))
    web_url = html.escape(get_web_app_url())
    sec_warn = (
        "<div style='background:#FEF3C7;border:1px solid #D97706;padding:8px 10px;border-radius:8px;margin-bottom:10px;font-size:.82rem;'>"
        "⚠️ <strong>WHATSAPP_APP_SECRET</strong> रिकामा आहे — लाईव्ह जाण्यापूर्वी तो भरा.</div>"
        if sec_len == 0
        else ""
    )
    note_html = (
        f"<div style='background:#DCFCE7;border:1px solid #16A34A;padding:10px;border-radius:8px;margin-bottom:12px;'>{html.escape(notice)}</div>"
        if notice
        else ""
    )
    body = f"""<!DOCTYPE html><html lang="mr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>S.S.S. WhatsApp Local Setup</title>
<style>body{{font-family:system-ui,sans-serif;max-width:560px;margin:18px auto;padding:14px;background:#FFFBF5;color:#0F2942;}}
.card{{background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:16px;box-shadow:0 4px 12px rgba(0,0,0,.06);}}
.nav{{display:flex;gap:8px;margin-bottom:12px;}}
.nav a{{padding:6px 12px;border-radius:8px;text-decoration:none;background:#0F2942;color:#fff;font-size:.84rem;font-weight:700;}}
label{{display:block;font-weight:700;font-size:.86rem;margin:10px 0 4px;}}
input{{width:100%;padding:10px;border:1.5px solid #CBD5E1;border-radius:8px;box-sizing:border-box;}}
button{{margin-top:14px;width:100%;padding:12px;border:none;border-radius:10px;background:#F97316;color:#fff;font-weight:800;font-size:1rem;cursor:pointer;}}</style></head>
<body><div class="card">
<div class="nav"><a href="/admin">📊 Admin डॅशबोर्ड</a><a href="/health">Health JSON</a></div>
<h2>🔐 S.S.S. WhatsApp सुरक्षित सेटअप</h2>
<p style="font-size:.84rem;color:#4B5563;">हे पेज फक्त तुमच्या फोनवर (<code>127.0.0.1</code>) उघडते; इंटरनेटवरून बंद आहे.</p>
{sec_warn}{note_html}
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
<label>HANDOVER_ALERT_PHONE (SOS/तक्रार अलर्टसाठी WhatsApp नंबर, उदा. 9198XXXXXXXX)</label>
<input type="text" name="HANDOVER_ALERT_PHONE" value="{alert_p}" placeholder="9198XXXXXXXX" />
<label>WEB_APP_URL (PWA लिंक)</label>
<input type="text" name="WEB_APP_URL" value="{web_url}" />
<button type="submit">सेव्ह करा आणि WABA लिंक तपासा ✓</button>
</form></div></body></html>"""
    return body.encode("utf-8")


def _render_admin_html(notice: str = "") -> bytes:
    handovers = get_handovers()
    bookings = get_all_bookings()
    leads = get_leads()
    chat_sum = get_chats_summary()
    urgent_open = sum(1 for h in handovers if h.get("urgent") and h.get("status") == "open")
    open_ho = sum(1 for h in handovers if h.get("status") == "open")
    active_bookings = sum(1 for b in bookings if b.get("status") == "confirmed")

    sec_ok = bool(os.environ.get("WHATSAPP_APP_SECRET"))
    tok_set = bool(os.environ.get("WHATSAPP_TOKEN"))
    alert_set = bool(os.environ.get("HANDOVER_ALERT_PHONE"))

    note_html = (
        f"<div class='note'>{html.escape(notice)}</div>" if notice else ""
    )

    ho_rows = []
    for h in handovers[:50]:
        badge = "🔴 URGENT" if h.get("urgent") else "🟡 Normal"
        hid = html.escape(str(h.get("handover_id", "")))
        st = html.escape(str(h.get("status", "open")))
        action = (
            f"<form method='POST' action='/admin/handover' style='display:inline'>"
            f"<input type='hidden' name='handover_id' value='{hid}'/>"
            f"<input type='hidden' name='status' value='resolved'/>"
            f"<button class='sm ok' type='submit'>पूर्ण ✓</button></form>"
            if h.get("status") != "resolved"
            else "✓"
        )
        ho_rows.append(
            f"<tr><td>{badge}</td><td><code>{hid}</code><br><small>{html.escape(str(h.get('ts','')))}</small></td>"
            f"<td>{html.escape(str(h.get('phone','')))}</td><td>{html.escape(str(h.get('category','')))}</td>"
            f"<td>{html.escape(str(h.get('summary',''))[:180])}</td><td>{st}</td><td>{action}</td></tr>"
        )

    bk_rows = []
    for b in bookings[:50]:
        tid = html.escape(str(b.get("ticket_id", "")))
        st = html.escape(str(b.get("status", "confirmed")))
        actions = ""
        if b.get("status") == "confirmed":
            actions = (
                f"<form method='POST' action='/admin/booking' style='display:inline'>"
                f"<input type='hidden' name='ticket_id' value='{tid}'/>"
                f"<input type='hidden' name='status' value='completed'/>"
                f"<button class='sm ok' type='submit'>पूर्ण</button></form> "
                f"<form method='POST' action='/admin/booking' style='display:inline'>"
                f"<input type='hidden' name='ticket_id' value='{tid}'/>"
                f"<input type='hidden' name='status' value='cancelled'/>"
                f"<button class='sm bad' type='submit'>रद्द</button></form>"
            )
        bk_rows.append(
            f"<tr><td><code>{tid}</code></td><td>{html.escape(str(b.get('date','')))} {html.escape(str(b.get('slot','')))}</td>"
            f"<td>{html.escape(str(b.get('name','')))}</td><td>{html.escape(str(b.get('phone','')))}</td>"
            f"<td>{html.escape(str(b.get('call_type','')))}</td><td>{st}</td><td>{actions}</td></tr>"
        )

    ld_rows = []
    for l in leads[:50]:
        ld_rows.append(
            f"<tr><td><code>{html.escape(str(l.get('lead_id','')))}</code></td>"
            f"<td>{html.escape(str(l.get('ts','')))}</td>"
            f"<td>{html.escape(str(l.get('name','')))}</td>"
            f"<td>{html.escape(str(l.get('phone','')))}</td>"
            f"<td>{html.escape(str(l.get('area','')))}</td>"
            f"<td>{html.escape(str(l.get('skill','')))}</td></tr>"
        )

    empty_ho = "<tr><td colspan='7'>कोणत्याही तक्रारी / हँडओव्हर नोंदी नाहीत.</td></tr>"
    empty_bk = "<tr><td colspan='7'>कोणतीही मदत कॉल बुकिंग नाही.</td></tr>"
    empty_ld = "<tr><td colspan='6'>कोणतीही कामगार नोंदणी लीड नाही.</td></tr>"

    page = f"""<!DOCTYPE html><html lang="mr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>S.S.S. WhatsApp Admin Dashboard</title>
<style>
body{{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#FFFBF5;color:#0F2942;}}
h1,h2{{margin:8px 0;}}
.bar{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:14px;}}
.bar a{{padding:7px 12px;border-radius:8px;background:#0F2942;color:#fff;text-decoration:none;font-size:.84rem;font-weight:700;}}
.bar a.alt{{background:#F97316;}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin-bottom:16px;}}
.kpi{{background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:12px;box-shadow:0 2px 8px rgba(0,0,0,.04);}}
.kpi .n{{font-size:1.5rem;font-weight:800;color:#0F2942;}}
.kpi .l{{font-size:.8rem;color:#4B5563;}}
.kpi.urgent .n{{color:#DC2626;}}
.note{{background:#DCFCE7;border:1px solid #16A34A;padding:10px;border-radius:8px;margin-bottom:12px;}}
.card{{background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:14px;margin-bottom:16px;overflow-x:auto;}}
table{{width:100%;border-collapse:collapse;font-size:.82rem;}}
th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid #E5E7EB;vertical-align:top;}}
th{{background:#F8FAFC;}}
.sm{{border:none;border-radius:6px;padding:4px 8px;color:#fff;cursor:pointer;font-size:.76rem;font-weight:700;}}
.ok{{background:#16A34A;}} .bad{{background:#DC2626;}}
</style></head><body>
<h1>📊 श्रमसाथी सुरक्षा (S.S.S.) — WhatsApp Admin डॅशबोर्ड</h1>
<div class="bar">
<a href="/local-setup">🔐 Local Setup</a>
<a class="alt" href="/admin/export/handovers.csv">⬇ Handovers CSV</a>
<a class="alt" href="/admin/export/bookings.csv">⬇ Bookings CSV</a>
<a class="alt" href="/admin/export/leads.csv">⬇ Leads CSV</a>
</div>
{note_html}
<div class="grid">
<div class="kpi urgent"><div class="n">{urgent_open}</div><div class="l">तातडीचे SOS (Open)</div></div>
<div class="kpi"><div class="n">{open_ho}</div><div class="l">एकूण Open Handovers</div></div>
<div class="kpi"><div class="n">{active_bookings}</div><div class="l">सक्रिय कॉल बुकिंग</div></div>
<div class="kpi"><div class="n">{len(leads)}</div><div class="l">कामगार नोंदणी Leads</div></div>
<div class="kpi"><div class="n">{chat_sum['users']} / {chat_sum['messages']}</div><div class="l">युजर्स / मेसेज</div></div>
<div class="kpi"><div class="n">{'✓' if tok_set else '✗'} / {'✓' if sec_ok else '⚠'} / {'✓' if alert_set else '—'}</div><div class="l">Token / Secret / Alert</div></div>
</div>

<div class="card"><h2>🚨 Handovers व तक्रारी ({len(handovers)})</h2>
<table><tr><th>तीव्रता</th><th>संदर्भ / वेळ</th><th>नंबर</th><th>प्रकार</th><th>तपशील</th><th>स्थिती</th><th>कृती</th></tr>
{''.join(ho_rows) or empty_ho}</table></div>

<div class="card"><h2>📞 मोफत मदत कॉल बुकिंग ({len(bookings)})</h2>
<table><tr><th>तिकीट</th><th>तारीख / वेळ</th><th>नाव</th><th>नंबर</th><th>विषय</th><th>स्थिती</th><th>कृती</th></tr>
{''.join(bk_rows) or empty_bk}</table></div>

<div class="card"><h2>👷 कामगार नोंदणी Leads ({len(leads)})</h2>
<table><tr><th>ID</th><th>वेळ</th><th>नाव</th><th>नंबर</th><th>गाव / परिसर</th><th>कौशल्य</th></tr>
{''.join(ld_rows) or empty_ld}</table></div>
</body></html>"""
    return page.encode("utf-8")


class WebhookHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return  # Keep stdout clean with structured tags

    def _is_direct_localhost(self) -> bool:
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            return False
        for hdr in ("X-Forwarded-For", "CF-Connecting-IP", "Forwarded"):
            if self.headers.get(hdr):
                return False
        return True

    def _is_admin_authorized(self) -> bool:
        if self._is_direct_localhost():
            return True
        admin_tok = os.environ.get("ADMIN_TOKEN", "").strip()
        if not admin_tok:
            return False
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer ") and hmac.compare_digest(auth[7:].strip(), admin_tok):
            return True
        return False

    def _read_body(self, max_bytes: int) -> bytes | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_response(400)
            self.end_headers()
            return None
        if length < 0 or length > max_bytes:
            self.send_response(413)
            self.end_headers()
            self.wfile.write(b"Payload too large")
            return None
        return self.rfile.read(length) if length else b""

    def _send_html(self, data: bytes, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(data)

    def _send_csv(self, filename: str, data: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            web_url = html.escape(get_web_app_url())
            landing = f"""<!doctype html>
<html lang="mr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ShramSaathi Suraksha — WhatsApp Cloud API Agent</title>
<style>body{{font-family:system-ui,sans-serif;max-width:680px;margin:2rem auto;padding:1rem;background:#f8fafc;color:#0f172a;}}
.card{{background:#fff;border:1px solid #cbd5e1;border-radius:12px;padding:20px;box-shadow:0 4px 12px rgba(0,0,0,.04);}}
.btn{{display:inline-block;padding:10px 16px;border-radius:8px;text-decoration:none;font-weight:700;margin-right:8px;margin-top:8px;}}
.primary{{background:#0f2942;color:#fff;}}.green{{background:#16a34a;color:#fff;}}</style></head>
<body><div class="card">
<h2>🛡️ श्रमसाथी सुरक्षा (S.S.S.) — WhatsApp AI Agent Live</h2>
<p>हा WhatsApp Cloud API सर्व्हर २४/७ कार्यान्वित आहे.</p>
<p><a class="btn primary" href="{web_url}">🌐 मुख्य वेब अ‍ॅप उघडा</a>
<a class="btn green" href="/health">✅ सर्व्हर स्टेटस (/health)</a></p>
</div></body></html>"""
            self._send_html(landing)
            return

        if parsed.path == "/health":
            info = {
                "ok": True,
                "brand": "ShramSaathi Suraksha S.S.S.",
                "signature_enforced": bool(os.environ.get("WHATSAPP_APP_SECRET")) or _require_signature(),
                "token_configured": bool(os.environ.get("WHATSAPP_TOKEN")),
                "alert_phone_configured": bool(os.environ.get("HANDOVER_ALERT_PHONE")),
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(info).encode("utf-8"))
            return

        if parsed.path == "/local-setup":
            if not self._is_direct_localhost():
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Forbidden: localhost only")
                return
            self._send_html(_render_local_setup_html())
            return

        if parsed.path == "/admin":
            if not self._is_admin_authorized():
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Forbidden: localhost or ADMIN_TOKEN required")
                return
            self._send_html(_render_admin_html())
            return

        if parsed.path.startswith("/admin/export/"):
            if not self._is_admin_authorized():
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Forbidden")
                return
            if parsed.path == "/admin/export/leads.csv":
                self._send_csv("sss_leads.csv", _build_csv(get_leads(), ["lead_id", "ts", "phone", "lang", "name", "area", "skill", "type"]))
                return
            if parsed.path == "/admin/export/bookings.csv":
                self._send_csv("sss_bookings.csv", _build_csv(get_all_bookings(), ["ticket_id", "date", "slot", "name", "phone", "call_type", "fee", "status", "created_at"]))
                return
            if parsed.path == "/admin/export/handovers.csv":
                self._send_csv("sss_handovers.csv", _build_csv(get_handovers(), ["handover_id", "ts", "urgent", "status", "category", "phone", "summary", "maps_url"]))
                return
            self.send_response(404)
            self.end_headers()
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
            raw = self._read_body(MAX_FORM_BYTES)
            if raw is None:
                return
            form = urllib.parse.parse_qs(raw.decode("utf-8", errors="ignore"))
            updates = {}
            for key in (
                "WHATSAPP_TOKEN",
                "WHATSAPP_APP_SECRET",
                "WHATSAPP_PHONE_NUMBER_ID",
                "WHATSAPP_BUSINESS_ACCOUNT_ID",
                "WHATSAPP_VERIFY_TOKEN",
                "HANDOVER_ALERT_PHONE",
                "WEB_APP_URL",
            ):
                val = form.get(key, [""])[0].strip()
                if val:
                    updates[key] = val
            _update_env_file(updates)
            waba_status = subscribe_app_to_waba()
            print(f"[whatsapp] local-setup saved keys={list(updates.keys())} {waba_status}")
            self._send_html(_render_local_setup_html(f".env सेव्ह झाले! {waba_status}"))
            return

        if parsed.path in ("/admin/handover", "/admin/booking"):
            if not self._is_admin_authorized():
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Forbidden")
                return
            raw = self._read_body(MAX_FORM_BYTES)
            if raw is None:
                return
            form = urllib.parse.parse_qs(raw.decode("utf-8", errors="ignore"))
            if parsed.path == "/admin/handover":
                hid = form.get("handover_id", [""])[0].strip()
                st = form.get("status", [""])[0].strip()
                ok = update_handover_status(hid, st)
                self._send_html(_render_admin_html(f"Handover {hid} -> {st}" if ok else "अपडेट करता आले नाही."))
                return
            tid = form.get("ticket_id", [""])[0].strip()
            st = form.get("status", [""])[0].strip()
            ok = update_booking_status(tid, st)
            self._send_html(_render_admin_html(f"Booking {tid} -> {st}" if ok else "अपडेट करता आले नाही."))
            return

        if parsed.path != "/webhook":
            self.send_response(404)
            self.end_headers()
            return

        raw_body = self._read_body(MAX_WEBHOOK_BYTES)
        if raw_body is None:
            return
        sig = self.headers.get("X-Hub-Signature-256", "")
        app_secret = os.environ.get("WHATSAPP_APP_SECRET", "")

        if not verify_meta_signature(raw_body, sig, app_secret):
            print("[error] invalid or missing X-Hub-Signature-256")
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
    has_tok = bool(os.environ.get("WHATSAPP_TOKEN"))
    has_sec = bool(os.environ.get("WHATSAPP_APP_SECRET"))
    has_alert = bool(os.environ.get("HANDOVER_ALERT_PHONE"))
    req_sig = _require_signature()

    server = ThreadingHTTPServer(("0.0.0.0", port), WebhookHandler)
    print(f"ShramSaathi Suraksha WhatsApp Webhook listening on http://0.0.0.0:{port}")
    print(
        f"[config] token={has_tok} app_secret={has_sec} require_sig={req_sig} alert_phone={has_alert} "
        f"admin=/admin setup=/local-setup"
    )
    if not has_sec:
        mode = "FAIL-CLOSED (403)" if req_sig else "OFFLINE TEST MODE (accepts unsigned webhooks!)"
        print(f"[warn] WHATSAPP_APP_SECRET is empty -> {mode}")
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
