import re
import unicodedata
from datetime import datetime, time
from urllib.parse import quote
from zoneinfo import ZoneInfo

DEFAULT_TIMEZONE = "America/Argentina/Buenos_Aires"


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return cleaned or "item"


def normalize_upper(value: str | None) -> str | None:
    """Regla global 1: normaliza textos descriptivos a MAYÚSCULAS limpias (UPPER(TRIM(...)))."""
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value.strip())
    return cleaned.upper() if cleaned else None


def normalize_barcode_or_none(value: str | None) -> str | None:
    """Regla global 2: convierte códigos vacíos o con espacios en None (NULL en PostgreSQL)."""
    if value is None:
        return None
    cleaned = "".join(ch for ch in value.strip() if not ch.isspace())
    return cleaned if cleaned else None


def build_whatsapp_url(phone: str, message: str | None = None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    base = f"https://wa.me/{digits}"
    if message:
        return f"{base}?text={quote(message)}"
    return base


def compute_open_status(
    hours: list,
    special_hours: list | None = None,
    tz_name: str = DEFAULT_TIMEZONE,
) -> tuple[bool, list[dict[str, str]]]:
    """Evalúa si el comercio está abierto ahora (soportando horario cortado y fechas especiales)."""
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo(DEFAULT_TIMEZONE)

    now = datetime.now(tz)
    today_date = now.date()
    current_time: time = now.time().replace(tzinfo=None)
    dow = today_date.weekday()  # 0=Lunes .. 6=Domingo

    # 1. Revisar si existe horario especial para hoy
    if special_hours:
        today_special = [sh for sh in special_hours if sh.special_date == today_date]
        if today_special:
            slots: list[dict[str, str]] = []
            is_open = False
            for sh in today_special:
                if not sh.is_closed and sh.open_time and sh.close_time:
                    slots.append(
                        {
                            "open": sh.open_time.strftime("%H:%M"),
                            "close": sh.close_time.strftime("%H:%M"),
                        }
                    )
                    if sh.open_time <= current_time <= sh.close_time:
                        is_open = True
            return is_open, slots

    # 2. Horario semanal estándar (múltiples franjas posibles por horario cortado)
    today_rows = [h for h in hours if h.day_of_week == dow]
    slots = []
    is_open = False
    for row in sorted(today_rows, key=lambda r: r.open_time or time.min):
        if not row.is_closed and row.open_time and row.close_time:
            slots.append(
                {
                    "open": row.open_time.strftime("%H:%M"),
                    "close": row.close_time.strftime("%H:%M"),
                }
            )
            if row.open_time <= current_time <= row.close_time:
                is_open = True

    return is_open, slots
