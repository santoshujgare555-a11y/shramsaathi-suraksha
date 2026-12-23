"""Thread-Safe Free Help-Call & Grievance Coordination Slot Booking (₹0 fee, configurable IST)."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from brain import atomic_write_text, get_tz

DATA_DIR = Path(__file__).resolve().parent / "data"
BOOKINGS_FILE = DATA_DIR / "bookings.json"
TZ = get_tz()

_BOOKING_LOCK = threading.RLock()

HOLD_MINUTES = 10
WORKING_SLOTS = [
    "09:00", "09:45", "10:30", "11:15", "12:00",
    "14:00", "14:45", "15:30", "16:15", "17:00",
    "17:45", "18:30", "19:15", "20:00",
]

CALL_TYPES = {
    "reg_help": {
        "title": "कामगार नोंदणी मदत",
        "titles": {"mr": "कामगार नोंदणी मदत", "hi": "कामगार पंजीकरण सहायता", "en": "Worker Registration Help"},
        "fee": "₹0 (मोफत)",
        "duration": "30 min",
    },
    "wage_help": {
        "title": "थकीत पगार समन्वय",
        "titles": {"mr": "थकीत पगार समन्वय", "hi": "बकाया वेतन समन्वय", "en": "Unpaid Wage Coordination"},
        "fee": "₹0 (मोफत)",
        "duration": "30 min",
    },
    "employer_help": {
        "title": "मालक / करार मदत",
        "titles": {"mr": "मालक / करार मदत", "hi": "नियोक्ता / अनुबंध मदद", "en": "Employer / Contract Help"},
        "fee": "₹0 (मोफत)",
        "duration": "30 min",
    },
}


def _now_ist() -> datetime:
    return datetime.now(get_tz())


def _load_store() -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not BOOKINGS_FILE.exists():
        return {"bookings": [], "holds": []}
    try:
        data = json.loads(BOOKINGS_FILE.read_text(encoding="utf-8"))
        return {
            "bookings": data.get("bookings", []),
            "holds": data.get("holds", []),
        }
    except Exception:
        return {"bookings": [], "holds": []}


def _save_store(store: dict) -> None:
    atomic_write_text(BOOKINGS_FILE, json.dumps(store, ensure_ascii=False, indent=2))


def _next_ticket_id(bookings: list[dict]) -> str:
    max_no = 0
    for b in bookings:
        tid = str(b.get("ticket_id", ""))
        if tid.startswith("SSS-CALL-"):
            tail = tid.rsplit("-", 1)[-1]
            if tail.isdigit():
                max_no = max(max_no, int(tail))
    return f"SSS-CALL-{max_no + 1:03d}"


def prune_expired_holds(store: dict | None = None, now: datetime | None = None) -> dict:
    """Release any 10-minute holds whose expiry timestamp has passed."""
    with _BOOKING_LOCK:
        if store is None:
            store = _load_store()
        cur = now or _now_ist()
        active_holds = []
        for h in store.get("holds", []):
            try:
                exp = datetime.fromisoformat(h["expires_at"])
                if exp > cur:
                    active_holds.append(h)
            except Exception:
                continue
        if len(active_holds) != len(store.get("holds", [])):
            store["holds"] = active_holds
            _save_store(store)
        return store


def get_available_slots(date_str: str | None = None, part_of_day: str = "any", now: datetime | None = None) -> list[str]:
    """Return free 30-min call slots (09:00-20:00 IST) excluding confirmed bookings & active holds."""
    with _BOOKING_LOCK:
        cur = now or _now_ist()
        target_date = date_str or cur.strftime("%Y-%m-%d")
        store = prune_expired_holds(now=cur)

        taken = set()
        for b in store["bookings"]:
            if b.get("date") == target_date and b.get("status") == "confirmed":
                taken.add(b["slot"])
        for h in store["holds"]:
            if h.get("date") == target_date:
                taken.add(h["slot"])

        is_today = target_date == cur.strftime("%Y-%m-%d")
        min_dt = cur + timedelta(minutes=15)
        tz = get_tz()

        free = []
        for s in WORKING_SLOTS:
            if s in taken:
                continue
            hh = int(s[:2])
            if part_of_day == "morning" and hh >= 12:
                continue
            if part_of_day == "afternoon" and not (12 <= hh < 17):
                continue
            if part_of_day == "evening" and hh < 17:
                continue
            if is_today:
                slot_dt = datetime.strptime(f"{target_date} {s}", "%Y-%m-%d %H:%M").replace(tzinfo=tz)
                if slot_dt <= min_dt:
                    continue
            free.append(s)
        return free


def hold_slot(
    phone: str,
    call_type_id: str,
    date_str: str,
    slot: str,
    now: datetime | None = None,
) -> tuple[bool, dict | str]:
    """Atomically place a 10-minute hold on a slot so two users cannot double-book."""
    with _BOOKING_LOCK:
        cur = now or _now_ist()
        store = prune_expired_holds(now=cur)
        available = get_available_slots(date_str, "any", now=cur)
        if slot not in available:
            return False, "हा स्लॉट आधीच आरक्षित झाला आहे. कृपया दुसरा वेळ निवडा."

        store["holds"] = [h for h in store["holds"] if h.get("phone") != phone]
        hold = {
            "hold_id": f"HOLD-{int(cur.timestamp())}-{uuid.uuid4().hex[:4].upper()}",
            "phone": phone,
            "call_type": call_type_id,
            "date": date_str,
            "slot": slot,
            "expires_at": (cur + timedelta(minutes=HOLD_MINUTES)).isoformat(),
        }
        store["holds"].append(hold)
        _save_store(store)
        return True, hold


def confirm_free_booking(
    phone: str,
    user_name: str,
    topic: str,
    now: datetime | None = None,
) -> tuple[bool, dict | str]:
    """Atomically confirm a held ₹0 help-call slot into a permanent booking ticket."""
    with _BOOKING_LOCK:
        cur = now or _now_ist()
        store = prune_expired_holds(now=cur)
        hold = next((h for h in store["holds"] if h.get("phone") == phone), None)
        if not hold:
            return False, "तुमचा १० मिनिटांचा स्लॉट होल्ड संपला आहे. कृपया पुन्हा स्लॉट निवडा."

        if any(
            b.get("date") == hold["date"]
            and b.get("slot") == hold["slot"]
            and b.get("status") == "confirmed"
            for b in store["bookings"]
        ):
            return False, "क्षमस्व, हा स्लॉट बुक झाला आहे. कृपया दुसरा वेळ निवडा."

        ticket_no = _next_ticket_id(store["bookings"])
        ct = CALL_TYPES.get(hold["call_type"], CALL_TYPES["reg_help"])
        booking = {
            "ticket_id": ticket_no,
            "phone": phone,
            "name": user_name.strip() or "सदस्य",
            "topic": topic.strip() or ct["title"],
            "call_type": ct["title"],
            "call_type_id": hold["call_type"],
            "fee": "₹0 (मोफत)",
            "date": hold["date"],
            "slot": hold["slot"],
            "status": "confirmed",
            "created_at": cur.isoformat(),
        }
        store["holds"] = [h for h in store["holds"] if h.get("phone") != phone]
        store["bookings"].append(booking)
        _save_store(store)
        return True, booking


def get_all_bookings() -> list[dict]:
    with _BOOKING_LOCK:
        store = _load_store()
        return list(reversed(store.get("bookings", [])))


def get_user_bookings(phone: str, active_only: bool = True) -> list[dict]:
    with _BOOKING_LOCK:
        store = _load_store()
        items = [b for b in store.get("bookings", []) if b.get("phone") == phone]
        if active_only:
            items = [b for b in items if b.get("status") == "confirmed"]
        return list(reversed(items))


def cancel_booking(ticket_id: str, phone: str | None = None) -> tuple[bool, dict | str]:
    """Cancel a confirmed booking (optionally checking owner phone)."""
    with _BOOKING_LOCK:
        store = _load_store()
        for b in store.get("bookings", []):
            if b.get("ticket_id") == ticket_id:
                if phone is not None and b.get("phone") != phone:
                    return False, "ही बुकिंग तुमच्या नंबरवरची नाही."
                if b.get("status") != "confirmed":
                    return False, "ही बुकिंग आधीच रद्द किंवा पूर्ण झाली आहे."
                b["status"] = "cancelled"
                b["updated_at"] = _now_ist().isoformat()
                _save_store(store)
                return True, b
        return False, "तिकीट क्रमांक सापडला नाही."


def update_booking_status(ticket_id: str, new_status: str) -> bool:
    if new_status not in ("confirmed", "completed", "cancelled"):
        return False
    with _BOOKING_LOCK:
        store = _load_store()
        changed = False
        for b in store.get("bookings", []):
            if b.get("ticket_id") == ticket_id:
                b["status"] = new_status
                b["updated_at"] = _now_ist().isoformat()
                changed = True
                break
        if changed:
            _save_store(store)
        return changed
