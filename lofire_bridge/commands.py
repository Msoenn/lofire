"""Mapping of Home Assistant entity commands to the grill's bare run_cmd codes."""

from __future__ import annotations

GRILL_MIN_TEMP = 165
PROBE_TARGET_MIN = 50
PROBE_TARGET_MAX = 250
TIMER_MINUTES_MIN = 1
TIMER_MINUTES_MAX = 1440

SHUTDOWN = "17"
CLEAR_TIMER = "13"
REFRESH = "90"
KEEP_WARM_ON = "18"
KEEP_WARM_OFF = "19"

BUTTON_COMMANDS: dict[str, str] = {
    "shutdown": SHUTDOWN,
    "clear_timer": CLEAR_TIMER,
    "refresh": REFRESH,
}


def parse_number(payload: bytes | str | None) -> float | None:
    if payload is None:
        return None
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8", errors="replace")
    text = payload.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def clamp_int(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def grill_temperature_command(value: float, max_temp: int) -> str:
    high = max(GRILL_MIN_TEMP, int(max_temp))
    temperature = clamp_int(int(round(value)), GRILL_MIN_TEMP, high)
    return f"11,{temperature}"


def probe_target_command(value: float) -> str:
    target = clamp_int(int(round(value)), PROBE_TARGET_MIN, PROBE_TARGET_MAX)
    return f"14,{target}"


def timer_command(value: float) -> str:
    minutes = clamp_int(int(round(value)), TIMER_MINUTES_MIN, TIMER_MINUTES_MAX)
    return f"12,{minutes * 60:05d}"
