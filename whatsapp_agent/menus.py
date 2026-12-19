"""Scripted State-Machine Menus & WhatsApp Cloud API Limits Enforcer (Zero AI Cost)."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from booking import CALL_TYPES, confirm_free_booking, get_available_slots, hold_slot, _now_ist
from brain import WEB_APP_URL, check_guardrails_or_intent, detect_lang, is_first_contact, log_handover, record_message, save_lead
from images import generate_ticket_png

DATA_DIR = Path(__file__).resolve().parent / "data"
SESSIONS_FILE = DATA_DIR / "sessions.json"


def _load_sessions() -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not SESSIONS_FILE.exists():
        return {}
    try:
        return json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_sessions(sessions: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SESSIONS_FILE.write_text(json.dumps(sessions, ensure_ascii=False, indent=2), encoding="utf-8")


def enforce_whatsapp_limits(payload: dict) -> dict:
    """Enforce Meta WhatsApp interactive limits (<=10 list rows, <=24 row title, <=72 desc, <=3 buttons <=20 chars)."""
    if payload.get("type") == "list":
        payload["button"] = str(payload.get("button", "पर्याय निवडा"))[:20]
        rows = payload.get("rows", [])[:10]
        clean_rows = []
        for r in rows:
            clean_rows.append({
                "id": str(r["id"])[:200],
                "title": str(r["title"])[:24],
                "description": str(r.get("description", ""))[:72],
            })
        payload["rows"] = clean_rows
    elif payload.get("type") == "buttons":
        btns = payload.get("buttons", [])[:3]
        payload["buttons"] = [
            {"id": str(b["id"])[:256], "title": str(b["title"])[:20]}
            for b in btns
        ]
    return payload


def _welcome_menu(lang: str, include_bot_intro: bool = True) -> dict:
    intro = {
        "mr": "नमस्कार! मी *श्रमसाथी सुरक्षा (S.S.S.)* चा स्वयंचलित मदत बोट आहे.\n_कामाचा सन्मान, सुरक्षिततेची हमी, हक्काचा न्याय!_\n\nकृपया खालीलपैकी एक पर्याय निवडा (किंवा नंबर पाठवा):",
        "hi": "नमस्ते! मैं *श्रमसाथी सुरक्षा (S.S.S.)* का स्वचालित सहायक बोट हूँ।\nकृपया नीचे से एक विकल्प चुनें (या नंबर भेजें):",
        "en": "Hello! I am the automated assistant bot for *ShramSaathi Suraksha (S.S.S.)*.\nPlease choose an option below (or reply with its number):",
    }[lang] if include_bot_intro else {
        "mr": "*श्रमसाथी सुरक्षा (S.S.S.) — मुख्य मेन्यू:*",
        "hi": "*श्रमसाथी सुरक्षा (S.S.S.) — मुख्य मेन्यू:*",
        "en": "*ShramSaathi Suraksha (S.S.S.) — Main Menu:*",
    }[lang]

    rows = [
        {"id": "menu_1", "title": "1. कामगार नोंदणी (मोफत)", "description": "नाव नोंदवा व डिजिटल व्हिजिटिंग ID कार्ड मिळवा"},
        {"id": "menu_2", "title": "2. मालक / करार नोंदणी", "description": "कर्मचारी शोध व १७-मुद्दे डिजिटल करार"},
        {"id": "menu_3", "title": "3. अ‍ॅप लिंक व पोस्टर", "description": "वेब अ‍ॅप, योजना व सर्व ८ कार्यक्षेत्रे पहा"},
        {"id": "menu_4", "title": "4. मोफत मदत कॉल (₹0)", "description": "सकाळी ९ ते रात्री ९ स्लॉट बुक करा"},
        {"id": "menu_5", "title": "5. सुरक्षा व तक्रार", "description": "24/7 SOS (112/1091) व थकबाकी तक्रार"},
        {"id": "menu_6", "title": "6. मानवी मदत (Agent)", "description": "थेट मानवी टीमकडे संपर्क हस्तांतरित करा"},
        {"id": "lang_hi", "title": "7. भाषा बदलें: हिन्दी", "description": "हिन्दी भाषा में जारी रखें"},
        {"id": "lang_en", "title": "8. Language: English", "description": "Switch assistant to English"},
    ]
    return enforce_whatsapp_limits({
        "type": "list",
        "body": intro,
        "button": "पर्याय निवडा",
        "rows": rows,
        "attachment": "poster.jpg" if include_bot_intro else None,
    })


def handle_user_input(phone: str, raw_text: str, interactive_id: str | None = None) -> list[dict]:
    """Process one user message/tap and return list of outbound WhatsApp payload dicts."""
    sessions = _load_sessions()
    sess = sessions.get(phone, {"lang": "mr", "step": "idle", "data": {}})
    first_ever = is_first_contact(phone)
    text = (interactive_id or raw_text or "").strip()
    record_message(phone, "user", text)

    # Language switch shortcuts
    if text in ("lang_hi", "7") and sess.get("step") == "idle":
        sess["lang"] = "hi"
        sessions[phone] = sess
        _save_sessions(sessions)
        out = _welcome_menu("hi", include_bot_intro=True)
        record_message(phone, "bot", out["body"])
        return [out]
    if text in ("lang_en", "8") and sess.get("step") == "idle":
        sess["lang"] = "en"
        sessions[phone] = sess
        _save_sessions(sessions)
        out = _welcome_menu("en", include_bot_intro=True)
        record_message(phone, "bot", out["body"])
        return [out]

    sess["lang"] = detect_lang(text, sess.get("lang", "mr"))
    lang = sess["lang"]

    # Reset to main menu anytime
    if text.lower() in ("hi", "hello", "hey", "menu", "start", "0", "नमस्कार", "नमस्ते", "मेन्यू"):
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        out = _welcome_menu(lang, include_bot_intro=True)
        record_message(phone, "bot", out["body"])
        return [out]

    # Always check urgent SOS / bot identity / off-topic / human handover guardrails first
    guard = check_guardrails_or_intent(phone, text, lang)
    if guard and sess.get("step") == "idle":
        record_message(phone, "bot", guard["text"])
        return [guard]
    if guard and guard["tag"] in ("sos_handover", "identity", "off_topic_refusal"):
        if guard["tag"] == "sos_handover":
            sess["step"] = "idle"
            sessions[phone] = sess
            _save_sessions(sessions)
        record_message(phone, "bot", guard["text"])
        return [guard]

    step = sess.get("step", "idle")

    # ---- STATE MACHINE: WORKER REGISTRATION LEAD ----
    if step == "reg_name":
        sess["data"]["name"] = text
        sess["step"] = "reg_area"
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": "तुमचे *गाव / शहर / परिसर* लिहा (उदा. आळंदी, पुणे, नाशिक, मुंबई):"}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if step == "reg_area":
        sess["data"]["area"] = text
        sess["step"] = "reg_skill"
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": "तुम्हाला *कोणते काम येते* ते लिहा (उदा. आचारी मदतनीस, सेल्स, पॅकिंग, वॉर्ड मदतनीस, सुरक्षा रक्षक):"}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if step == "reg_skill":
        sess["data"]["skill"] = text
        save_lead({"phone": phone, "type": "worker_registration", **sess["data"]})
        name = sess["data"].get("name", "")
        area = sess["data"].get("area", "")
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {
            "type": "text",
            "text": f"✅ धन्यवाद *{name}*! तुमची प्राथमिक नोंदणी विनंती जतन झाली आहे ({area} — {text}).\n\nफोटोसह *डिजिटल व्हिजिटिंग ID कार्ड* लगेच तयार करण्यासाठी अ‍ॅप उघडा:\n{WEB_APP_URL}\n\nमुख्य मेन्यूसाठी *MENU* लिहा.",
        }
        record_message(phone, "bot", msg["text"])
        return [msg]

    # ---- STATE MACHINE: FREE HELP-CALL BOOKING (₹0) ----
    if step == "book_type":
        mapping = {"1": "reg_help", "2": "wage_help", "3": "employer_help"}
        call_type = mapping.get(text, text if text in CALL_TYPES else None)
        if not call_type:
            return [{"type": "text", "text": "कृपया 1, 2 किंवा 3 निवडा (किंवा रद्द करण्यासाठी MENU लिहा)."}]
        now_dt = _now_ist()
        target_date = now_dt.strftime("%Y-%m-%d")
        slots = get_available_slots(target_date, "any", now=now_dt)
        day_label = "आजचे"
        if not slots:
            target_date = (now_dt + timedelta(days=1)).strftime("%Y-%m-%d")
            slots = get_available_slots(target_date, "any", now=now_dt)
            day_label = "उद्याचे"
        if not slots:
            sess["step"] = "idle"
            sessions[phone] = sess
            _save_sessions(sessions)
            return [{"type": "text", "text": "सध्या उपलब्ध कॉल स्लॉट भरले आहेत (वेळ: सकाळी ९ ते रात्री ९). कृपया 6 पाठवून मानवी टीमकडे संदेश सोडा."}]

        sess["data"]["call_type"] = call_type
        sess["data"]["date"] = target_date
        sess["step"] = "book_slot"
        sessions[phone] = sess
        _save_sessions(sessions)

        rows = [
            {"id": f"slot_{s}", "title": f"{s} IST (30 min)", "description": f"{target_date} • शुल्क: ₹0 (मोफत)"}
            for s in slots[:10]
        ]
        out = enforce_whatsapp_limits({
            "type": "list",
            "body": f"📅 {day_label} उपलब्ध मोफत मदत कॉल स्लॉट ({target_date}):\nतुमचा स्लॉट निवडताच १० मिनिटांसाठी आरक्षित केला जाईल.",
            "button": "वेळ निवडा",
            "rows": rows,
        })
        record_message(phone, "bot", out["body"])
        return [out]

    if step == "book_slot":
        chosen = text.replace("slot_", "").strip()
        ok, res = hold_slot(phone, sess["data"].get("call_type", "reg_help"), sess["data"].get("date", ""), chosen)
        if not ok:
            return [{"type": "text", "text": str(res)}]
        sess["data"]["slot"] = chosen
        sess["step"] = "book_name"
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": f"⏳ तुमचा *{chosen} IST* स्लॉट १० मिनिटांसाठी राखून ठेवला आहे (शुल्क: ₹0).\nकन्फर्म करण्यासाठी तुमचे *पूर्ण नाव* लिहा:"}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if step == "book_name":
        ok, ticket = confirm_free_booking(phone, text, CALL_TYPES.get(sess["data"].get("call_type", "reg_help"), {}).get("title", "मदत कॉल"))
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        if not ok:
            return [{"type": "text", "text": str(ticket)}]
        print(f"[booking] confirmed {ticket['ticket_id']} slot={ticket['date']} {ticket['slot']}")
        png_path = generate_ticket_png(ticket["ticket_id"], ticket["date"], ticket["slot"])
        msg = {
            "type": "text",
            "text": f"🎟️ *मोफत मदत कॉल कन्फर्म झाला!*\n• तिकीट क्रमांक: *{ticket['ticket_id']}*\n• नाव: {ticket['name']}\n• विषय: {ticket['call_type']}\n• तारीख व वेळ: *{ticket['date']} — {ticket['slot']} IST*\n• शुल्क: *₹0 (मोफत)*\n\nमुख्य मेन्यूसाठी *MENU* लिहा.",
            "attachment_path": str(png_path),
        }
        record_message(phone, "bot", msg["text"])
        return [msg]

    # ---- STATE MACHINE: COMPLAINT / HANDOVER DETAILS ----
    if step == "complaint_details":
        ho = log_handover(phone, "WHATSAPP_COMPLAINT", text, urgent=("sos" in text.lower() or "छळ" in text))
        sess["step"] = "idle"
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {
            "type": "text",
            "text": f"✅ तुमची तक्रार आमच्या *मानवी निवारण टीमकडे* नोंदवली आहे (संदर्भ: *{ho['handover_id']}*).\nतातडीच्या सुरक्षिततेसाठी *112 / 1091* वर कॉल करा. कामगार विभाग तक्रार मसुदा तयार करण्यासाठी: {WEB_APP_URL}",
        }
        record_message(phone, "bot", msg["text"])
        return [msg]

    # ---- MAIN MENU DISPATCH ----
    if text in ("menu_1", "1"):
        sess["step"] = "reg_name"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": "👷 *मोफत कामगार नोंदणी (₹0)*\nसुरुवातीला तुमचे *पूर्ण नाव* लिहा:"}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_2", "2"):
        msg = {
            "type": "text",
            "text": f"🏢 *मालक / संस्था नोंदणी व १७-मुद्दे डिजिटल करार*\nतुम्ही खालील वेब पोर्टलवर मोफत संस्था नोंदणी करून कामाची जाहिरात प्रसिद्ध करू शकता आणि प्रत्येक कामगारासोबत स्वतंत्र डिजिटल करार तयार करू शकता:\n{WEB_APP_URL}\n\nमदत कॉलसाठी *4* पाठवा.",
        }
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_3", "3"):
        msg = {
            "type": "text",
            "text": f"📱 *श्रमसाथी सुरक्षा (S.S.S.) अ‍ॅप लिंक व माहिती*\nसर्व ८ क्षेत्रे (केटरिंग, मॉल, हॉस्पिटल, कॉल सेंटर, कारखाने, बांधकाम, शेती, घरकाम) व डिजिटल व्हिजिटिंग ID कार्डसाठी लिंक:\n{WEB_APP_URL}",
            "attachment": "poster.jpg",
        }
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_4", "4"):
        sess["step"] = "book_type"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        out = enforce_whatsapp_limits({
            "type": "buttons",
            "body": "📞 *मोफत मदत कॉल बुक करा (₹0 शुल्क — सकाळी ९ ते रात्री ९)*\nतुम्हाला कोणत्या विषयावर मदत हवी आहे?",
            "buttons": [
                {"id": "1", "title": "1. नोंदणी मदत"},
                {"id": "2", "title": "2. पगार तक्रार"},
                {"id": "3", "title": "3. मालक मदत"},
            ],
        })
        record_message(phone, "bot", out["body"])
        return [out]

    if text in ("menu_5", "5"):
        sess["step"] = "complaint_details"
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {
            "type": "text",
            "text": "🛡️ *महिला सुरक्षा व तक्रार केंद्र*\nजर तात्काळ धोका असेल तर आत्ताच *112 (पोलिस)* किंवा *1091 / 181 (महिला हेल्पलाइन)* वर कॉल करा.\n\nतक्रार नोंदवण्यासाठी कृपया *संबंधित मालक/संस्थेचे नाव, थकीत रक्कम व घटना* एका मेसेजमध्ये लिहून पाठवा (हे थेट मानवी टीमकडे जाईल):",
        }
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_6", "6"):
        ho = log_handover(phone, "MANUAL_HANDOVER", "User selected option 6 (Talk to human)", urgent=False)
        msg = {
            "type": "text",
            "text": f"🤝 तुमचा संदेश *मानवी प्रतिनिधीकडे* पाठवला आहे (संदर्भ: *{ho['handover_id']}*).\nआमची टीम सकाळी ९ ते रात्री ९ दरम्यान संपर्क करेल. मोफत कॉल वेळ निश्चित करण्यासाठी *4* पाठवा.",
        }
        record_message(phone, "bot", msg["text"])
        return [msg]

    # Default first contact or fallback menu prompt
    if first_ever:
        out = _welcome_menu(lang, include_bot_intro=True)
        record_message(phone, "bot", out["body"])
        return [out]

    fallback = {
        "type": "text",
        "text": "मला तुमचा निरोप समजण्यासाठी कृपया मुख्य मेन्यूमधून नंबर निवडा (*1* ते *6*) किंवा *MENU* लिहा.\nमानवी प्रतिनिधीशी बोलण्यासाठी *6* पाठवा.",
    }
    record_message(phone, "bot", fallback["text"])
    return [fallback]
