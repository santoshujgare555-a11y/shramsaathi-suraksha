"""Zero-AI-Cost Trilingual Brain, Guardrails, Memory (60-msg reset), and Lead/Handover Logger."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

DATA_DIR = Path(__file__).resolve().parent / "data"
CHATS_FILE = DATA_DIR / "chats.json"
LEADS_FILE = DATA_DIR / "leads.jsonl"
HANDOVERS_FILE = DATA_DIR / "handovers.jsonl"
try:
    TZ = ZoneInfo("Asia/Kolkata")
except Exception:
    TZ = timezone(timedelta(hours=5, minutes=30), name="IST")
MAX_HISTORY = 60

WEB_APP_URL = "https://santoshujgare555-a11y.github.io/shramsaathi-suraksha/"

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
    "धमकी", "threat", "police", "पोलिस", "112", "1091", "मदत करा वाचवा",
]

WAGE_LEGAL_KEYWORDS = [
    "पगार", "थकबाकी", "थकीत", "मानधन", "ओव्हरटाइम", "salary", "wage", "unpaid",
    "overtime", "तक्रार", "complaint", "वकील", "कायदा", "legal", "court", "कामगार विभाग",
]

HUMAN_KEYWORDS = [
    "human", "agent", "person", "call me", "talk to human", "representative",
    "मानव", "प्रतिनिधी", "व्यक्तीशी बोला", "माणसाशी बोला", "बात कराओ",
]


def now_ist_str() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M IST")


def _load_chats() -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not CHATS_FILE.exists():
        return {}
    try:
        return json.loads(CHATS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_chats(chats: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CHATS_FILE.write_text(json.dumps(chats, ensure_ascii=False, indent=2), encoding="utf-8")


def record_message(phone: str, role: str, text: str) -> int:
    """Append a message to per-user history; resets cleanly after 60 messages."""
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


def save_lead(lead: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    entry = {"ts": now_ist_str(), **lead}
    with LEADS_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"[lead] saved phone={lead.get('phone')} type={lead.get('type')}")


def log_handover(phone: str, category: str, summary: str, urgent: bool = False) -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "handover_id": f"HO-{int(datetime.now(TZ).timestamp())}",
        "ts": now_ist_str(),
        "phone": phone,
        "category": category,
        "summary": summary[:400],
        "urgent": urgent,
        "status": "open",
    }
    with HANDOVERS_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"[handover] id={entry['handover_id']} urgent={urgent} cat={category}")
    return entry


def detect_lang(text: str, current_lang: str = "mr") -> str:
    low = text.lower()
    if any(w in low for w in ["hindi", "हिन्दी", "हिंदी", "namaste", "नमस्ते"]):
        return "hi"
    if any(w in low for w in ["मराठी", "marathi", "नमस्कार"]):
        return "mr"
    if re.search(r"\b(english|hello|are you|bot|register|book call|complaint|essay|help|human|salary|safety|job|work)\b", low):
        return "en"
    return current_lang


def check_guardrails_or_intent(phone: str, text: str, lang: str = "mr") -> dict | None:
    """Handle bot identity, off-topic refusal, SOS/POSH handover, wage dispute handover, or FAQ."""
    low = text.lower().strip()

    # 1. Honest AI/bot disclosure
    if any(re.search(pat, low) for pat in BOT_IDENTITY_PATTERNS):
        reply = {
            "mr": "हो, मी *श्रमसाथी सुरक्षा (S.S.S.)* चा स्वयंचलित डिजिटल सहाय्यक बोट आहे.\nतुम्हाला कामगार नोंदणी, डिजिटल कार्ड, मोफत मदत कॉल किंवा तक्रार यासाठी मदत करतो.\n\nमानवी प्रतिनिधीशी बोलायचे असल्यास *6* पाठवा किंवा *MENU* लिहा.",
            "hi": "हाँ, मैं *श्रमसाथी सुरक्षा (S.S.S.)* का स्वचालित डिजिटल सहायक बोट हूँ।\nमानवीय प्रतिनिधि से बात करने के लिए *6* भेजें या *MENU* लिखें।",
            "en": "Yes, I am an automated digital assistant for *ShramSaathi Suraksha (S.S.S.)*.\nTo speak with a human team member, reply *6* or type *MENU*.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "identity"}

    # 2. Urgent Women Safety SOS / POSH Handover
    if any(k in low for k in SOS_KEYWORDS):
        ho = log_handover(phone, "WOMEN_SAFETY_SOS", text, urgent=True)
        reply = {
            "mr": f"🚨 *तात्काळ सुरक्षा मदत (SOS)*\nधोका असल्यास काम थांबवून सुरक्षित ठिकाणी जा आणि थेट कॉल करा:\n• *112* — पोलिस आपत्कालीन मदत\n• *1091 / 181* — महिला हेल्पलाइन\n• *15100* — मोफत विधी सेवा\n\nतुमचा तातडीचा संदेश आमच्या *मानवी सुरक्षा टीमकडे* पाठवला आहे (संदर्भ: {ho['handover_id']}).",
            "hi": f"🚨 *आपातकालीन महिला सुरक्षा (SOS)*\nखतरा महसूस हो तो काम रोककर तुरंत कॉल करें:\n• *112* — पुलिस मदद\n• *1091 / 181* — महिला हेल्पलाइन\n• *15100* — मुफ्त कानूनी सहायता\n\nआपका संदेश हमारी *मानवीय सुरक्षा टीम* को भेज दिया गया है ({ho['handover_id']})।",
            "en": f"🚨 *URGENT SAFETY HELP (SOS)*\nPlease move to a safe place and call immediately:\n• *112* — Police Emergency\n• *1091 / 181* — Women Helpline\n• *15100* — Free Legal Aid\n\nAlert logged for our *Human Safety Team* (Ref: {ho['handover_id']}).",
        }[lang]
        return {"type": "text", "text": reply, "tag": "sos_handover"}

    # 3. Wage Dispute / Legal Aid Handover
    if any(k in low for k in WAGE_LEGAL_KEYWORDS):
        ho = log_handover(phone, "WAGE_DISPUTE_OR_LEGAL", text, urgent=False)
        reply = {
            "mr": f"⚖️ *वेतन थकबाकी व कायदेशीर मदत*\nमी अंतिम कायदेशीर निर्णय देऊ शकत नाही; तुमची विनंती *मानवी समन्वय टीमकडे* नोंदवली आहे (संदर्भ: {ho['handover_id']}).\n\n• तक्रार व मसुदा अ‍ॅप: {WEB_APP_URL}\n• महाराष्ट्र कामगार विभाग: *022-22025607*\n• मोफत वकील (MSLSA): *15100*\n\nमोफत मदत कॉल बुक करण्यासाठी *4* पाठवा.",
            "hi": f"⚖️ *बकाया वेतन एवं कानूनी सहायता*\nमैं कानूनी निर्णय नहीं दे सकता; आपका अनुरोध *मानवीय टीम* को भेजा गया है ({ho['handover_id']})।\n• शिकायत पोर्टल: {WEB_APP_URL}\n• मुफ्त वकील (MSLSA): *15100*\n\nमुफ्त कॉल बुक करने के लिए *4* भेजें।",
            "en": f"⚖️ *Wage Dispute & Legal Support*\nI cannot issue legal rulings; your case has been forwarded to our *Human Team* (Ref: {ho['handover_id']}).\n• Portal & Draft Tool: {WEB_APP_URL}\n• Free Legal Aid: *15100*\n\nReply *4* to book a free help call.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "wage_handover"}

    # 4. Explicit Human Handover request
    if any(k in low for k in HUMAN_KEYWORDS):
        ho = log_handover(phone, "HUMAN_REQUEST", text, urgent=False)
        reply = {
            "mr": f"🤝 तुमची विनंती आमच्या *मानवी प्रतिनिधीकडे* पाठवली आहे (संदर्भ: {ho['handover_id']}).\nआमची टीम सकाळी ९ ते रात्री ९ दरम्यान संपर्क करेल.\nतुम्ही मोफत कॉल स्लॉट बुक करू शकता — त्यासाठी *4* पाठवा.",
            "hi": f"🤝 आपका अनुरोध हमारे *मानवीय प्रतिनिधि* को भेज दिया गया है ({ho['handover_id']})।\nहमारी टीम सुबह 9 से रात 9 के बीच संपर्क करेगी। कॉल स्लॉट के लिए *4* भेजें।",
            "en": f"🤝 Connected to our *Human Team* (Ref: {ho['handover_id']}).\nOur team responds between 9 AM – 9 PM IST. Reply *4* to book a free callback slot.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "human_handover"}

    # 5. Off-topic Guardrail
    if any(k in low for k in OFF_TOPIC_KEYWORDS):
        reply = {
            "mr": "मी फक्त *श्रमसाथी सुरक्षा (S.S.S.)* — कामगार नोंदणी, रोजगार, डिजिटल करार, वेतन सुरक्षा व महिला सुरक्षा याबाबतच मदत करू शकतो.\nमुख्य मेन्यू पाहण्यासाठी *MENU* लिहा.",
            "hi": "मैं केवल *श्रमसाथी सुरक्षा (S.S.S.)* — पंजीकरण, रोजगार, डिजिटल अनुबंध व महिला सुरक्षा में ही मदद कर सकता हूँ।\nमुख्य मेन्यू के लिए *MENU* लिखें।",
            "en": "I can only assist with *ShramSaathi Suraksha (S.S.S.)* — worker registration, jobs, digital contracts, wage protection & women safety.\nType *MENU* to see options.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "off_topic_refusal"}

    # 6. Quick Website / ID Card / Fees FAQ
    if any(k in low for k in ["fee", "शुल्क", "पैसे लागतात", "किंमत", "price", "charge", "मोफत"]):
        reply = {
            "mr": f"✅ *श्रमसाथी सुरक्षा (S.S.S.)* वर कामगार नोंदणी, डिजिटल व्हिजिटिंग ID कार्ड आणि मदत कॉल बुकिंग *१००% मोफत (₹०)* आहे.\nअ‍ॅप लिंक: {WEB_APP_URL}\nमुख्य मेन्यूसाठी *MENU* लिहा.",
            "hi": f"✅ *श्रमसाथी सुरक्षा (S.S.S.)* पर कामगार पंजीकरण, डिजिटल ID कार्ड और सहायता कॉल *100% मुफ्त (₹0)* है।\nलिंक: {WEB_APP_URL}\nमेन्यू के लिए *MENU* लिखें।",
            "en": f"✅ Worker registration, Digital Visiting ID Card, and Help Calls on *S.S.S.* are *100% FREE (₹0)*.\nApp: {WEB_APP_URL}\nType *MENU* for options.",
        }[lang]
        return {"type": "text", "text": reply, "tag": "faq_free"}

    return None
