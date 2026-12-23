"""Pure-Python Branded PNG Banner/Ticket Generator + TTL Meta Media Upload Cache."""

from __future__ import annotations

import json
import mimetypes
import struct
import threading
import time
import urllib.error
import urllib.request
import uuid
import zlib
from pathlib import Path

from brain import atomic_write_text

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
DATA_DIR = BASE_DIR / "data"
MEDIA_CACHE_FILE = DATA_DIR / "media_cache.json"

MEDIA_CACHE_TTL_SEC = 25 * 24 * 3600  # Meta media IDs expire after ~30 days
_CACHE_LOCK = threading.RLock()

# Complete 5x7 bitmap font (A-Z, 0-9, basic punctuation)
FONT_5X7 = {
    " ": [0, 0, 0, 0, 0, 0, 0],
    "-": [0, 0, 0, 0b11111, 0, 0, 0],
    ":": [0, 0b00100, 0, 0, 0b00100, 0, 0],
    ".": [0, 0, 0, 0, 0, 0b00100, 0],
    "/": [0b00001, 0b00010, 0b00010, 0b00100, 0b01000, 0b01000, 0b10000],
    "&": [0b01100, 0b10010, 0b10100, 0b01000, 0b10101, 0b10010, 0b01101],
    "(": [0b00010, 0b00100, 0b01000, 0b01000, 0b01000, 0b00100, 0b00010],
    ")": [0b01000, 0b00100, 0b00010, 0b00010, 0b00010, 0b00100, 0b01000],
    "#": [0b01010, 0b01010, 0b11111, 0b01010, 0b11111, 0b01010, 0b01010],
    "0": [0b01110, 0b10001, 0b10011, 0b10101, 0b11001, 0b10001, 0b01110],
    "1": [0b00100, 0b01100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110],
    "2": [0b01110, 0b10001, 0b00001, 0b00110, 0b01000, 0b10000, 0b11111],
    "3": [0b11110, 0b00001, 0b00001, 0b01110, 0b00001, 0b00001, 0b11110],
    "4": [0b00010, 0b00110, 0b01010, 0b10010, 0b11111, 0b00010, 0b00010],
    "5": [0b11111, 0b10000, 0b11110, 0b00001, 0b00001, 0b10001, 0b01110],
    "6": [0b01110, 0b10000, 0b11110, 0b10001, 0b10001, 0b10001, 0b01110],
    "7": [0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b01000, 0b01000],
    "8": [0b01110, 0b10001, 0b10001, 0b01110, 0b10001, 0b10001, 0b01110],
    "9": [0b01110, 0b10001, 0b10001, 0b01111, 0b00001, 0b00001, 0b01110],
    "A": [0b01110, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001],
    "B": [0b11110, 0b10001, 0b10001, 0b11110, 0b10001, 0b10001, 0b11110],
    "C": [0b01110, 0b10001, 0b10000, 0b10000, 0b10000, 0b10001, 0b01110],
    "D": [0b11110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b11110],
    "E": [0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b11111],
    "F": [0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b10000],
    "G": [0b01110, 0b10001, 0b10000, 0b10111, 0b10001, 0b10001, 0b01110],
    "H": [0b10001, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001],
    "I": [0b01110, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110],
    "J": [0b00111, 0b00010, 0b00010, 0b00010, 0b10010, 0b10010, 0b01100],
    "K": [0b10001, 0b10010, 0b10100, 0b11000, 0b10100, 0b10010, 0b10001],
    "L": [0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b11111],
    "M": [0b10001, 0b11011, 0b10101, 0b10101, 0b10001, 0b10001, 0b10001],
    "N": [0b10001, 0b11001, 0b10101, 0b10011, 0b10001, 0b10001, 0b10001],
    "O": [0b01110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110],
    "P": [0b11110, 0b10001, 0b10001, 0b11110, 0b10000, 0b10000, 0b10000],
    "Q": [0b01110, 0b10001, 0b10001, 0b10001, 0b10101, 0b10010, 0b01101],
    "R": [0b11110, 0b10001, 0b10001, 0b11110, 0b10100, 0b10010, 0b10001],
    "S": [0b01111, 0b10000, 0b10000, 0b01110, 0b00001, 0b00001, 0b11110],
    "T": [0b11111, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100],
    "U": [0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110],
    "V": [0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01010, 0b00100],
    "W": [0b10001, 0b10001, 0b10001, 0b10101, 0b10101, 0b11011, 0b10001],
    "X": [0b10001, 0b10001, 0b01010, 0b00100, 0b01010, 0b10001, 0b10001],
    "Y": [0b10001, 0b10001, 0b01010, 0b00100, 0b00100, 0b00100, 0b00100],
    "Z": [0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b11111],
}


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _draw_text(buf: bytearray, width: int, height: int, x0: int, y0: int, text: str, rgb: tuple[int, int, int], scale: int = 3) -> None:
    r, g, b = rgb
    cx = x0
    for ch in text.upper():
        glyph = FONT_5X7.get(ch, FONT_5X7[" "])
        for row_idx, row_bits in enumerate(glyph):
            for col_idx in range(5):
                if (row_bits >> (4 - col_idx)) & 1:
                    for sy in range(scale):
                        for sx in range(scale):
                            px = cx + col_idx * scale + sx
                            py = y0 + row_idx * scale + sy
                            if 0 <= px < width and 0 <= py < height:
                                off = (py * width + px) * 3
                                buf[off] = r
                                buf[off + 1] = g
                                buf[off + 2] = b
        cx += 6 * scale


def _ascii_label(text: str) -> str:
    return "".join(ch for ch in (text or "").upper() if ch in FONT_5X7).strip()[:24]


def generate_ticket_png(
    ticket_id: str,
    date_str: str,
    slot: str,
    out_path: Path | None = None,
    name_hint: str = "",
) -> Path:
    """Create a zero-dependency branded PNG ticket card for a confirmed ₹0 help call."""
    width, height = 640, 320
    buf = bytearray([15, 41, 66] * (width * height))  # Deep Navy #0F2942

    # Gold border (5px) + Saffron/Gold/Green top bar (10px)
    for y in range(height):
        for x in range(width):
            off = (y * width + x) * 3
            if x < 5 or x >= width - 5 or y < 5 or y >= height - 5:
                buf[off:off + 3] = bytes((250, 204, 21))
            elif 5 <= y < 15:
                if x < width // 3:
                    buf[off:off + 3] = bytes((249, 115, 22))
                elif x < (2 * width) // 3:
                    buf[off:off + 3] = bytes((250, 204, 21))
                else:
                    buf[off:off + 3] = bytes((22, 163, 74))

    _draw_text(buf, width, height, 32, 34, "SHRAMSAATHI SURAKSHA (S.S.S.)", (250, 204, 21), scale=3)
    _draw_text(buf, width, height, 32, 78, "FREE HELP CALL CONFIRMED", (255, 255, 255), scale=3)
    _draw_text(buf, width, height, 32, 134, f"TICKET: {ticket_id}", (249, 115, 22), scale=4)
    _draw_text(buf, width, height, 32, 192, f"DATE: {date_str}  SLOT: {slot}", (220, 252, 231), scale=3)
    safe_name = _ascii_label(name_hint)
    if safe_name:
        _draw_text(buf, width, height, 32, 232, f"MEMBER: {safe_name}", (226, 232, 240), scale=2)
    _draw_text(buf, width, height, 32, 268, "FEE: RS 0 FREE  SOS: 112 / 1091 / 181", (203, 213, 225), scale=2)

    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)
        raw_rows.extend(buf[y * stride:(y + 1) * stride])

    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw_rows), 6))
        + _png_chunk(b"IEND", b"")
    )

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    target = out_path or (DATA_DIR / f"{ticket_id}.png")
    target.write_bytes(png_bytes)
    return target


def _cache_key(file_path: Path, phone_number_id: str) -> str:
    st = file_path.stat()
    return f"{phone_number_id}:{file_path.resolve()}:{int(st.st_mtime)}:{st.st_size}"


def _load_media_cache() -> dict:
    if not MEDIA_CACHE_FILE.exists():
        return {}
    try:
        data = json.loads(MEDIA_CACHE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def invalidate_media_cache(file_path: Path, phone_number_id: str) -> None:
    if not file_path.exists():
        return
    with _CACHE_LOCK:
        cache = _load_media_cache()
        key = _cache_key(file_path, phone_number_id)
        if key in cache:
            cache.pop(key, None)
            atomic_write_text(MEDIA_CACHE_FILE, json.dumps(cache, ensure_ascii=False, indent=2))


def get_or_upload_media(
    file_path: Path,
    phone_number_id: str,
    token: str,
    force_refresh: bool = False,
) -> str | None:
    """Upload an image/PDF to Meta /{PHONE_NUMBER_ID}/media and cache its media_id with 25-day TTL."""
    if not token or not phone_number_id or not file_path.exists():
        return None
    key = _cache_key(file_path, phone_number_id)
    now = time.time()

    with _CACHE_LOCK:
        cache = _load_media_cache()
        if not force_refresh and key in cache:
            entry = cache[key]
            if isinstance(entry, dict):
                if entry.get("media_id") and now - float(entry.get("uploaded_at", 0)) < MEDIA_CACHE_TTL_SEC:
                    return str(entry["media_id"])
            # Ignore legacy bare-string entries so they get upgraded with timestamp

    mime_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
    boundary = f"----SSSBoundary{uuid.uuid4().hex}"
    body = bytearray()
    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="messaging_product"\r\n\r\nwhatsapp\r\n'.encode())
    body.extend(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file_path.name}"\r\nContent-Type: {mime_type}\r\n\r\n'.encode()
    )
    body.extend(file_path.read_bytes())
    body.extend(f"\r\n--{boundary}--\r\n".encode())

    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/media"
    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="ignore")[:240]
        except Exception:
            pass
        print(f"[whatsapp] media upload HTTP {exc.code} body={err_body}")
        return None
    except Exception as exc:
        print(f"[error] media upload failed: {exc}")
        return None

    media_id = res.get("id")
    if media_id:
        with _CACHE_LOCK:
            cache = _load_media_cache()
            cache[key] = {"media_id": media_id, "uploaded_at": now, "file": file_path.name}
            atomic_write_text(MEDIA_CACHE_FILE, json.dumps(cache, ensure_ascii=False, indent=2))
    return media_id
