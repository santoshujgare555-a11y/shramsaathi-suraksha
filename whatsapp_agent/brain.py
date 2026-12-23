"""Zero-AI-Cost Trilingual Brain, Guardrails, Thread-Safe Storage, Memory & Lead/Handover Logger."""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

DATA_DIR = Path(__file__).resolve().parent / "data"
CHATS_FILE = DATA_DIR / "chats.json"
LEADS_FILE = DATA_DIR / "leads.jsonl"
HANDOVERS_FILE = DATA_DIR / "handovers.jsonl"

MAX_HISTORY = 60
DEFAULT_WEB_APP_URL = "https://santoshujgare555-a11y.github.io/shramsaathi-suraksha/"

_FILE_LOCK = threading.RLock()


def get_tz() -> ZoneInfo | timezone:
    tz_name = os.environ.get("TIMEZONE", "Asia/Kolkata").strip() or "Asia/Kolkata"
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return timezone(timedelta(hours=5, minutes=30), name="IST")


def get_web_app_url() -> str:
    return os.environ.get("WEB_APP_URL", DEFAULT_WEB_APP_URL).strip() or DEFAULT_WEB_APP_URL


# Keep backwards-compatible module attributes
TZ = get_tz()
WEB_APP_URL = get_web_app_url()

OFF_TOPIC_KEYWORDS = [
    "essay", "निबंध", "homework", "गृहपाठ", "python code", "javascript", "java code",
    "math problem", "solve equation", "poem", "कविता", "joke", "cricket score",
    "recipe", "रेसिपी", "movie", "चित्रपट", "weather", "हवामान", "translate this",
]

BOT_IDENTITY_PATTERNS = [
    r"\bbot\b", r"\bai\b", r"robot", r"human\?", r"real person",
    r"बोट", r"रोबोट", r"माणूस", r"खरा माणूस", r"कंप्यूटर",
]

SOS_KEYWORDS = [
    "sos", "emergency", "धोका", "छळ", "harassment", "posh", "unsafe", "असुरक्षित",
    "धमकी", "threat", "police", "पोलिस", "पुलिस", "112", "1091", "मदत करा वाचवा",
    "बचाओ", "खतरा", "उत्पीड़न",
]

WAGE_LEGAL_KEYWORDS = [
    "पगार", "थकबाकी", "थकीत", "मानधन", "ओव्हरटाइम", "वेतन", "बकाया",
    "salary", "wage", "unpaid", "overtime", "तक्रार", "शिकायत", "complaint",
    "वकील", "कायदा", "कानून", "legal", "court", "कामगार विभाग",
]

HUMAN_KEYWORDS = [
    "human", "agent", "person", "call me", "talk to human", "representative",
    "मानव", "प्रतिनिधी", "प्रतिनिधि", "व्यक्तीशी बोला", "माणसाशी बोला", "बात कराओ",
    "इंसान से बात",
]

ID_CARD_KEYWORDS = ["id card", "visiting card", "ओळखपत्र", "पहचान पत्र", "डिजिटल कार्ड", "आइडी कार्ड"]
AGREEMENT_KEYWORDS = ["agreement", "contract", "17", "१७", "करार", "अनुबंध"]
SECTORS_KEYWORDS = ["sector", "sectors", "क्षेत्र", "8 क्षेत्र", "८ क्षेत्र", "कोणती कामे", "कौन से काम"]
HELPLINE_KEYWORDS = ["helpline", "हेल्पलाइन", "number", "नंबर", "emergency number", "15100", "181"]
FEE_KEYWORDS = ["fee", "शुल्क", "पैसे लागतात", "किंमत", "कीमत", "price", "charge", "मोफत", "मुफ्त", "free"]


def now_ist_str() -> str:
    return datetime.now(get_tz()).strftime("%Y-%m-%d %H:%M IST")


def is_urgent_text(text: str) -> bool:
    low = (text or "").lower()
    return any(k in low for k in SOS_KEYWORDS)


def atomic_write_text(path: Path, content: str) -> None:
    """Safely write text via temp file + atomic replace in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        tmp_path.write_text(content, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _append_jsonl(path: Path, entry: dict) -> None:
    with _FILE_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _read_jsonl(path: Path) -> list[dict]:
    with _FILE_LOCK:
        if not path.exists():
            return []
        rows: list[dict] = []
        for raw in path.read_text(encoding="utf-8").splitlines():
            raw = raw.strip()
            if not raw:
                continue
            try:
                rows.append(json.loads(raw))
            except Exception:
                continue
        return rows


def _load_chats() -> dict:
    with _FILE_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not CHATS_FILE.exists():
            return {}
        try:
            data = json.loads(CHATS_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}


def _save_chats(chats: dict) -> None:
    with _FILE_LOCK:
        atomic_write_text(CHATS_FILE, json.dumps(chats, ensure_ascii=False, indent=2))


def record_message(phone: str, role: str, text: str) -> int:
    """Append a message to per-user history; resets cleanly after 60 messages."""
    with _FILE_LOCK:
        chats = _load_chats()
        history = chats.get(phone, [])
        if len(history) >= MAX_HISTORY:
            history = []
        history.append({"ts": now_ist_str(), "role": role, "text": text[:500]})
        chats[phone] = history
        _save_chats(chats)
        return len(history)


def is_first_contact(phone: str) -> bool:
    chats = _load_chats()
    return len(chats.get(phone, [])) == 0


def get_chats_summary() -> dict:
    chats = _load_chats()
    total_msgs = sum(len(v) for v in chats.values() if isinstance(v, list))
    return {"users": len(chats), "messages": total_msgs}


def save_lead(lead: dict) -> dict:
    entry = {
        "lead_id": f"LD-{int(datetime.now(get_tz()).timestamp())}-{uuid.uuid4().hex[:4].upper()}",
        "ts": now_ist_str(),
        **lead,
    }
    _append_jsonl(LEADS_FILE, entry)
    print(f"[lead] saved id={entry['lead_id']} phone={lead.get('phone')} type={lead.get('type')}")
    return entry


def get_leads() -> list[dict]:
    return list(reversed(_read_jsonl(LEADS_FILE)))


def log_handover(phone: str, category: str, summary: str, urgent: bool = False, extra: dict | None = None) -> dict:
    entry = {
        "handover_id": f"HO-{int(datetime.now(get_tz()).timestamp())}-{uuid.uuid4().hex[:4].upper()}",
        "ts": now_ist_str(),
        "phone": phone,
        "category": category,
        "summary": summary[:400],
        "urgent": bool(urgent),
        "status": "open",
    }
    if extra:
        entry.update(extra)
    _append_jsonl(HANDOVERS_FILE, entry)
    print(f"[handover] id={entry['handover_id']} urgent={urgent} cat={category}")
    return entry


def get_handovers() -> list[dict]:
    return list(reversed(_read_jsonl(HANDOVERS_FILE)))


def update_handover_status(handover_id: str, new_status: str) -> bool:
    """Update status ('open' / 'in_progress' / 'resolved') for a handover ID."""
    if new_status not in ("open", "in_progress", "resolved"):
        return False
    with _FILE_LOCK:
        rows = _read_jsonl(HANDOVERS_FILE)
        changed = False
        for r in rows:
            if r.get("handover_id") == handover_id:
                r["status"] = new_status
                r["updated_at"] = now_ist_str()
                changed = True
        if changed:
            text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + ("\n" if rows else "")
            atomic_write_text(HANDOVERS_FILE, text)
        return changed


def _has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def detect_lang(text: str, current_lang: str = "mr") -> str:
    """Switch language only on explicit requests or clear non-Devanagari English queries."""
    low = (text or "").lower().strip()
    if any(w in low for w in ["hindi", "हिन्दी", "हिंदी", "नमस्ते"]):
        return "hi"
    if any(w in low for w in ["मराठी", "marathi", "नमस्कार"]):
        return "mr"
    if re.search(r"\benglish\b", low):
        return "en"
    # Don't flip Marathi/Hindi session language on a single English loanword like "salary" or "help"
    if _has_devanagari(low):
        return current_lang
    if re.search(
        r"\b(hello|are you|bot|register|book call|complaint|essay|help|human|salary|safety|job|work|agreement|helpline|card|fee|price|cancel|menu)\b",
        low,
    ):
        return "en"
    if re.search(r"\bnamaste\b", low):
        return "hi"
    return current_lang


def check_guardrails_or_intent(phone: str, text: str, lang: str = "mr") -> dict | None:
    """Handle bot identity, SOS/POSH handover, wage dispute handover, off-topic refusal, and FAQs."""
    low = (text or "").lower().strip()
    app_url = get_web_app_url()

    # 1. Honest AI/bot disclosure
    if any(re.search(pat, low) for pat in BOT_IDENTITY_PATTERNS):
        reply = {
            "mr": (
                "हो, मी *श्रमसाथी सुरक्षा (S.S.S.)* चा स्वयंचलित डिजिटल सहाय्यक बोट आहे.\n"
                "तुम्हाला कामगार नोंदणी, डिजिटल कार्ड, मोफत मदत कॉल किंवा तक्रार यासाठी मदत करतो.\n\n"
                "मानवी प्रतिनिधीशी बोलायचे असल्यास *6* पाठवा किंवा *MENU* लिहा."
            ),
            "hi": (
                "हाँ, मैं *श्रमसाथी सुरक्षा (S.S.S.)* का स्वचालित डिजिटल सहायक बोट हूँ।\n"
                "मानवीय प्रतिनिधि से बात करने के लिए *6* भेजें या *MENU* लिखें।"
            ),
            "en": (
                "Yes, I am an automated digital assistant for *ShramSaathi Suraksha (S.S.S.)*.\n"
                "To speak with a human team member, reply *6* or type *MENU*."
            ),
        }[lang]
        return {"type": "text", "text": reply, "tag": "identity"}

    # 2. Urgent Women Safety SOS / POSH Handover
    if any(k in low for k in SOS_KEYWORDS):
        ho = log_handover(phone, "WOMEN_SAFETY_SOS", text, urgent=True)
        reply = {
            "mr": (
                "🚨 *तात्काळ सुरक्षा मदत (SOS)*\n"
                "धोका असल्यास काम थांबवून सुरक्षित ठिकाणी जा आणि थेट कॉल करा:\n"
                "• *112* — पोलिस आपत्कालीन मदत\n"
                "• *1091 / 181* — महिला हेल्पलाइन\n"
                "• *15100* — मोफत विधी सेवा\n\n"
                f"तुमचा तातडीचा संदेश आमच्या *मानवी सुरक्षा टीमकडे* पाठवला आहे (संदर्भ: *{ho['handover_id']}*).\n"
                "📍 हवे असल्यास तुम्ही WhatsApp वरून तुमचे *Location Pin* इथे शेअर करू शकता."
            ),
            "hi": (
                "🚨 *आपातकालीन महिला सुरक्षा (SOS)*\n"
                "खतरा महसूस हो तो काम रोककर तुरंत कॉल करें:\n"
                "• *112* — पुलिस मदद\n"
                "• *1091 / 181* — महिला हेल्पलाइन\n"
                "• *15100* — मुफ्त कानूनी सहायता\n\n"
                f"आपका संदेश हमारी *मानवीय सुरक्षा टीम* को भेज दिया गया है (संदर्भ: *{ho['handover_id']}*)।\n"
                "📍 आप चाहें तो यहाँ अपना *Location Pin* शेयर कर सकते हैं।"
            ),
            "en": (
                "🚨 *URGENT SAFETY HELP (SOS)*\n"
                "Please move to a safe place and call immediately:\n"
                "• *112* — Police Emergency\n"
                "• *1091 / 181* — Women Helpline\n"
                "• *15100* — Free Legal Aid\n\n"
                f"Alert logged for our *Human Safety Team* (Ref: *{ho['handover_id']}*).\n"
                "📍 You can also share your WhatsApp *Location Pin* here."
            ),
        }[lang]
        return {"type": "text", "text": reply, "tag": "sos_handover", "handover": ho}

    # 3. Wage Dispute / Legal Aid Handover
    if any(k in low for k in WAGE_LEGAL_KEYWORDS):
        ho = log_handover(phone, "WAGE_DISPUTE_OR_LEGAL", text, urgent=False)
        reply = {
            "mr": (
                "⚖️ *वेतन थकबाकी व कायदेशीर मदत*\n"
                f"मी अंतिम कायदेशीर निर्णय देऊ शकत नाही; तुमची विनंती *मानवी समन्वय टीमकडे* नोंदवली आहे (संदर्भ: *{ho['handover_id']}*).\n\n"
                f"• तक्रार व मसुदा अ‍ॅप: {app_url}\n"
                "• महाराष्ट्र कामगार विभाग: *022-22025607*\n"
                "• मोफत वकील (MSLSA): *15100*\n\n"
                "मोफत मदत कॉल बुक करण्यासाठी *4* पाठवा."
            ),
            "hi": (
                "⚖️ *बकाया वेतन एवं कानूनी सहायता*\n"
                f"मैं कानूनी निर्णय नहीं दे सकता; आपका अनुरोध *मानवीय टीम* को भेजा गया है (संदर्भ: *{ho['handover_id']}*)।\n\n"
                f"• शिकायत पोर्टल: {app_url}\n"
                "• महाराष्ट्र श्रम विभाग: *022-22025607*\n"
                "• मुफ्त वकील (MSLSA): *15100*\n\n"
                "मुफ्त कॉल बुक करने के लिए *4* भेजें।"
            ),
            "en": (
                "⚖️ *Wage Dispute & Legal Support*\n"
                f"I cannot issue legal rulings; your case has been forwarded to our *Human Team* (Ref: *{ho['handover_id']}*).\n\n"
                f"• Portal & Draft Tool: {app_url}\n"
                "• Maharashtra Labour Dept: *022-22025607*\n"
                "• Free Legal Aid (MSLSA): *15100*\n\n"
                "Reply *4* to book a free help call."
            ),
        }[lang]
        return {"type": "text", "text": reply, "tag": "wage_handover", "handover": ho}

    # 4. Explicit Human Handover request
    if any(k in low for k in HUMAN_KEYWORDS):
        ho = log_handover(phone, "HUMAN_REQUEST", text, urgent=False)
        reply = {
            "mr": (
                f"🤝 तुमची विनंती आमच्या *मानवी प्रतिनिधीकडे* पाठवली आहे (संदर्भ: *{ho['handover_id']}*).\n"
                "आमची टीम सकाळी ९ ते रात्री ९ दरम्यान संपर्क करेल.\n"
                "मोफत कॉल स्लॉट बुक करण्यासाठी *4* पाठवा."
            ),
            "hi": (
                f"🤝 आपका अनुरोध हमारे *मानवीय प्रतिनिधि* को भेज दिया गया है (संदर्भ: *{ho['handover_id']}*)।\n"
                "हमारी टीम सुबह 9 से रात 9 के बीच संपर्क करेगी। कॉल स्लॉट के लिए *4* भेजें।"
            ),
            "en": (
                f"🤝 Connected to our *Human Team* (Ref: *{ho['handover_id']}*).\n"
                "Our team responds between 9 AM – 9 PM IST. Reply *4* to book a free callback slot."
            ),
        }[lang]
        return {"type": "text", "text": reply, "tag": "human_handover", "handover": ho}

    # 5. Off-topic Guardrail
    if any(k in low for k in OFF_TOPIC_KEYWORDS):
        reply = {
            "mr": "मी फक्त *श्रमसाथी सुरक्षा (S.S.S.)* — कामगार नोंदणी, रोजगार, डिजिटल करार, वेतन सुरक्षा व महिला सुरक्षा याबाबतच मदत करू शकतो.\nमुख्य मेन्यू पाहण्यासाठी *MENU* लिहा.",
            "hi": "मैं केवल *श्रमसाथी सुरक्षा (S.S.S.)* — पंजीकरण, रोजगार, डिजिटल अनुबंध व महिला सुरक्षा में ही मदद कर सकता हूँ।\nमुख्य मेन्यू के लिए *MENU* लिखें।",
            "en": "I can only assist with *ShramSaathi Suraksha (S.S.S.)* — worker registration, jobs, digital contracts, wage protection & women safety.\nType *MENU* to see options.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "off_topic_refusal"}

    # 6. Quick FAQs (Free Fees, ID Card, Digital Agreement, 8 Sectors, Helplines)
    if any(k in low for k in FEE_KEYWORDS):
        reply = {
            "mr": f"✅ *श्रमसाथी सुरक्षा (S.S.S.)* वर कामगार नोंदणी, डिजिटल व्हिजिटिंग ID कार्ड आणि मदत कॉल बुकिंग *१००% मोफत (₹०)* आहे.\nअ‍ॅप लिंक: {app_url}\nमुख्य मेन्यूसाठी *MENU* लिहा.",
            "hi": f"✅ *श्रमसाथी सुरक्षा (S.S.S.)* पर कामगार पंजीकरण, डिजिटल ID कार्ड और सहायता कॉल *100% मुफ्त (₹0)* है।\nलिंक: {app_url}\nमेन्यू के लिए *MENU* लिखें।",
            "en": f"✅ Worker registration, Digital Visiting ID Card, and Help Calls on *S.S.S.* are *100% FREE (₹0)*.\nApp: {app_url}\nType *MENU* for options.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "faq_free"}

    if any(k in low for k in ID_CARD_KEYWORDS):
        reply = {
            "mr": f"🪪 *मोफत डिजिटल व्हिजिटिंग ID कार्ड*\nतुमचा फोटो, कामगार क्रमांक (`SSS-W-xxx`) व कौशल्यासह ओळखपत्र लगेच डाउनलोड करण्यासाठी वेब अ‍ॅप उघडा:\n{app_url}\nWhatsApp वर प्राथमिक नोंदणीसाठी *1* पाठवा.",
            "hi": f"🪪 *मुफ्त डिजिटल विजिटिंग ID कार्ड*\nफोटो और कामगार नंबर (`SSS-W-xxx`) के साथ ID कार्ड तुरंत बनाने के लिए ऐप खोलें:\n{app_url}\nWhatsApp पर पंजीकरण के लिए *1* भेजें।",
            "en": f"🪪 *Free Digital Visiting ID Card*\nCreate & download your photo ID card (`SSS-W-xxx`) instantly on our web app:\n{app_url}\nReply *1* to start quick registration on WhatsApp.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "faq_id_card"}

    if any(k in low for k in AGREEMENT_KEYWORDS):
        reply = {
            "mr": f"📄 *१७-मुद्दे डिजिटल करार (`SSS/JOB/xxxx`)*\nकाम, पगार दर, ओव्हरटाइम, विश्रांती, राहणे-जेवण आणि महिला सुरक्षा अटी लिखित स्वरूपात नोंदवण्यासाठी वेब अ‍ॅप वापरा:\n{app_url}\nमालक मदतीसाठी *4* पाठवा.",
            "hi": f"📄 *17-सूत्रीय डिजिटल अनुबंध (`SSS/JOB/xxxx`)*\nवेतन, ओवरटाइम, समय और महिला सुरक्षा शर्तें लिखित रूप में दर्ज करने के लिए ऐप खोलें:\n{app_url}\nनियोक्ता सहायता के लिए *4* भेजें।",
            "en": f"📄 *17-Point Digital Agreement (`SSS/JOB/xxxx`)*\nRecord wages, overtime, hours & women safety terms in writing on our web app:\n{app_url}\nReply *4* for employer call support.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "faq_agreement"}

    if any(k in low for k in SECTORS_KEYWORDS):
        reply = {
            "mr": (
                "🏭 *S.S.S. ची ८ प्रमुख कार्यक्षेत्रे:*\n"
                "1. लग्न समारंभ व केटरिंग\n2. डेकोरेशन व इव्हेंट\n3. हॉटेल व हॉस्पिटॅलिटी\n4. बांधकाम क्षेत्र\n"
                "5. शेती व कृषी\n6. कारखाने व औद्योगिक\n7. घरकाम व सेवा क्षेत्र\n8. दुकाने, मॉल, हॉस्पिटल, कॉल सेंटर\n\n"
                f"अधिक माहितीसाठी: {app_url}\nमुख्य मेन्यूसाठी *MENU* लिहा."
            ),
            "hi": (
                "🏭 *S.S.S. के 8 प्रमुख कार्यक्षेत्र:*\n"
                "1. शादी व केटरिंग\n2. डेकोरेशन व इवेंट\n3. होटल व हॉस्पिटैलिटी\n4. निर्माण (कंस्ट्रक्शन)\n"
                "5. कृषि\n6. कारखाने व औद्योगिक\n7. घरेलू व सेवा कार्य\n8. दुकान, मॉल, अस्पताल, कॉल सेंटर\n\n"
                f"लिंक: {app_url}\nमेन्यू के लिए *MENU* लिखें।"
            ),
            "en": (
                "🏭 *8 Core S.S.S. Sectors:*\n"
                "1. Wedding & Catering\n2. Decoration & Events\n3. Hotel & Hospitality\n4. Construction\n"
                "5. Agriculture\n6. Factories & Industrial\n7. Domestic & Services\n8. Retail, Mall, Hospital, Call Centers\n\n"
                f"App: {app_url}\nType *MENU* for options."
            ),
        }[lang]
        return {"type": "text", "text": reply, "tag": "faq_sectors"}

    if any(k in low for k in HELPLINE_KEYWORDS):
        reply = {
            "mr": (
                "📞 *महत्त्वाचे हेल्पलाइन क्रमांक (24/7)*\n"
                "• *112* — पोलिस आपत्कालीन मदत\n"
                "• *1091 / 181* — महिला सुरक्षा हेल्पलाइन\n"
                "• *15100* — मोफत विधी सेवा (MSLSA/NALSA)\n"
                "• *022-22025607* — महाराष्ट्र कामगार विभाग\n"
                "• *1930* — सायबर फसवणूक तक्रार\n\n"
                "मुख्य मेन्यूसाठी *MENU* लिहा."
            ),
            "hi": (
                "📞 *महत्वपूर्ण हेल्पलाइन नंबर (24/7)*\n"
                "• *112* — पुलिस आपातकाल\n"
                "• *1091 / 181* — महिला हेल्पलाइन\n"
                "• *15100* — मुफ्त कानूनी सहायता (MSLSA/NALSA)\n"
                "• *022-22025607* — महाराष्ट्र श्रम विभाग\n"
                "• *1930* — साइबर धोखाधड़ी शिकायत\n\n"
                "मेन्यू के लिए *MENU* लिखें।"
            ),
            "en": (
                "📞 *Important Helpline Numbers (24/7)*\n"
                "• *112* — Police Emergency\n"
                "• *1091 / 181* — Women Safety Helpline\n"
                "• *15100* — Free Legal Aid (MSLSA/NALSA)\n"
                "• *022-22025607* — Maharashtra Labour Dept\n"
                "• *1930* — Cyber Fraud Helpline\n\n"
                "Type *MENU* for options."
            ),
        }[lang]
        return {"type": "text", "text": reply, "tag": "faq_helplines"}

    return None
