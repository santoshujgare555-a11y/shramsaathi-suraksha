"""Free Help-Call & Grievance Coordination Slot Booking (₹0 fee, Asia/Kolkata)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

DATA_DIR = Path(__file__).resolve().parent / "data"
BOOKINGS_FILE = DATA_DIR / "bookings.json"
try:
    TZ = ZoneInfo("Asia/Kolkata")
except Exception:
    TZ = timezone(timedelta(hours=5, minutes=30), name="IST")

HOLD_MINUTES = 10
WORKING_SLOTS = [
    "09:00", "09:45", "10:30", "11:15", "12:00",
    "14:00", "14:45", "15:30", "16:15", "17:00",
    "17:45", "18:30", "19:15", "20:00",
]

CALL_TYPES = {
    "reg_help": {"title": "कामगार नोंदणी मदत", "fee": "₹0 (मोफत)", "duration": "30 min"},
    "wage_help": {"title": "थकीत पगार समन्वय", "fee": "₹0 (मोफत)", "duration": "30 min"},
    "employer_help": {"title": "मालक / करार मदत", "fee": "₹0 (मोफत)", "duration": "30 min"},
}


def _now_ist() -> datetime:
    return datetime.now(TZ)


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
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BOOKINGS_FILE.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")


def prune_expired_holds(store: dict | None = None, now: datetime | None = None) -> dict:
    """Release any 10-minute holds whose expiry timestamp has passed."""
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
            slot_dt = datetime.strptime(f"{target_date} {s}", "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
            if slot_dt <= min_dt:
                continue
        free.append(s)
    return free


def hold_slot(phone: str, call_type_id: str, date_str: str, slot: str, now: datetime | None = None) -> tuple[bool, dict | str]:
    """Place a 10-minute hold on a slot so two users cannot double-book."""
    cur = now or _now_ist()
    store = prune_expired_holds(now=cur)
    available = get_available_slots(date_str, "any", now=cur)
    if slot not in available:
        return False, "हा स्लॉट आधीच आरक्षित झाला आहे. कृपया दुसरा वेळ निवडा."

    # Remove any prior active hold for this same user
    store["holds"] = [h for h in store["holds"] if h.get("phone") != phone]
    hold = {
        "hold_id": f"HOLD-{int(cur.timestamp())}",
        "phone": phone,
        "call_type": call_type_id,
        "date": date_str,
        "slot": slot,
        "expires_at": (cur + timedelta(minutes=HOLD_MINUTES)).isoformat(),
    }
    store["holds"].append(hold)
    _save_store(store)
    return True, hold


def confirm_free_booking(phone: str, user_name: str, topic: str, now: datetime | None = None) -> tuple[bool, dict | str]:
    """Confirm a held ₹0 help-call slot into a permanent booking ticket."""
    cur = now or _now_ist()
    store = prune_expired_holds(now=cur)
    hold = next((h for h in store["holds"] if h.get("phone") == phone), None)
    if not hold:
        return False, "तुमचा १० मिनिटांचा स्लॉट होल्ड संपला आहे. कृपया पुन्हा स्लॉट निवडा."

    # Double-check slot is still unbooked
    if any(b.get("date") == hold["date"] and b.get("slot") == hold["slot"] and b.get("status") == "confirmed" for b in store["bookings"]):
        return False, "क्षमस्व, हा स्लॉट बुक झाला आहे. कृपया दुसरा वेळ निवडा."

    ticket_no = f"SSS-CALL-{len(store['bookings']) + 1:03d}"
    ct = CALL_TYPES.get(hold["call_type"], CALL_TYPES["reg_help"])
    booking = {
        "ticket_id": ticket_no,
        "phone": phone,
        "name": user_name.strip() or "सदस्य",
        "topic": topic.strip() or ct["title"],
        "call_type": ct["title"],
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
