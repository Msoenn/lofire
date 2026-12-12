"""Mutable per-grill state and the pure interpretations derived from it."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import ceil
from typing import Any

SYSTEM_STATUS_NAMES: dict[int, str] = {
    2: "sleeping",
    3: "idle",
    4: "igniting",
    5: "preheating",
    6: "cooking",
    7: "custom_cook",
    8: "cooling_down",
    9: "shutdown",
    99: "offline",
}

ALERT_NAMES: dict[int, str] = {
    23: "grill_ready",
    2: "probe_target_reached",
    6: "timer_cleared",
}
ALERT_EVENT_TYPES: tuple[str, ...] = tuple(ALERT_NAMES.values())

#: ``errors`` bit meaning the grill thermocouple is disconnected; the grill
#: then reports the sentinel temperature 707.
THERMOCOUPLE_ERROR_BIT = 32
THERMOCOUPLE_SENTINEL = 707

HEATING_STATUSES = frozenset({4, 5, 6, 7})
FELL_OUT_STATUSES = frozenset({5, 6})
DEFAULT_MAX_GRILL_TEMP = 500


def as_int(value: Any, default: int = 0) -> int:
    """Best-effort integer conversion for trusted-ish JSON scalars."""
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def optional_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def optional_number(value: Any) -> int | float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return int(number) if number.is_integer() else number


def system_status_name(value: int) -> str:
    return SYSTEM_STATUS_NAMES.get(value, f"unknown_{value}")


def alert_name(alert_id: int) -> str:
    return ALERT_NAMES.get(alert_id, f"alert_{alert_id}")


@dataclass
class GrillState:
    """Latest known state for one grill UUID.

    Raw payload sections are kept as decoded dictionaries; the properties are
    pure projections so they are easy to unit-test and reuse from discovery.
    """

    uuid: str
    status: dict[str, Any] = field(default_factory=dict)
    settings: dict[str, Any] = field(default_factory=dict)
    features: dict[str, Any] = field(default_factory=dict)
    limits: dict[str, Any] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    usage: dict[str, Any] | None = None
    custom_cook: dict[str, Any] | None = None
    last_seen: float | None = None
    lwt: bool = False
    next_poll: float | None = None
    fell_out_started: float | None = None
    fell_out: bool = False
    last_published_timer: int | None = None
    last_published_timer_minutes: int | None = None
    last_published_fell_out: bool | None = None

    # -- liveness ---------------------------------------------------------

    def touch(self, now: float) -> None:
        self.last_seen = now
        self.lwt = False

    def mark_lwt(self) -> None:
        self.lwt = True
        self.reset_fell_out()

    def reset_fell_out(self) -> None:
        self.fell_out_started = None
        self.fell_out = False

    def is_online(self, now: float, offline_after_seconds: float) -> bool:
        if self.last_seen is None or self.lwt:
            return False
        return now - self.last_seen <= offline_after_seconds

    # -- status projections ----------------------------------------------

    @property
    def system_status(self) -> int:
        return as_int(self.status.get("system_status"))

    @property
    def status_text(self) -> str:
        return system_status_name(self.system_status)

    @property
    def grill_temperature(self) -> int | None:
        value = optional_int(self.status.get("grill"))
        if value is None:
            return None
        if value == THERMOCOUPLE_SENTINEL and (
            as_int(self.status.get("errors")) & THERMOCOUPLE_ERROR_BIT
        ):
            return None
        return value

    @property
    def probe_connected(self) -> bool:
        return as_int(self.status.get("probe_con")) == 1

    @property
    def probe_temperature(self) -> int | None:
        if not self.probe_connected:
            return None
        return optional_int(self.status.get("probe"))

    @property
    def probe_target(self) -> int | None:
        value = optional_int(self.status.get("probe_set"))
        return value if value is not None and value > 0 else None

    @property
    def probe_alarm_fired(self) -> bool:
        return as_int(self.status.get("probe_alarm_fired")) == 1

    @property
    def ambient_temperature(self) -> int | None:
        return optional_int(self.status.get("ambient"))

    @property
    def setpoint(self) -> int | None:
        return optional_int(self.status.get("set"))

    @property
    def pellet_level(self) -> int | None:
        return optional_int(self.status.get("pellet_level"))

    @property
    def errors(self) -> int:
        return as_int(self.status.get("errors"))

    @property
    def keep_warm(self) -> bool:
        return as_int(self.status.get("keepwarm")) == 1

    # -- settings / features ---------------------------------------------

    @property
    def units(self) -> int:
        raw = self.status.get("units", self.settings.get("units", 1))
        return 0 if as_int(raw, 1) == 0 else 1

    @property
    def temperature_unit(self) -> str:
        return "C" if self.units == 0 else "F"

    @property
    def max_grill_temperature(self) -> int:
        value = optional_int(self.limits.get("max_grill_temp"))
        return max(165, value) if value is not None else DEFAULT_MAX_GRILL_TEMP

    @property
    def rssi(self) -> int | None:
        return optional_int(self.settings.get("rssi"))

    @property
    def firmware_version(self) -> str | None:
        value = self.settings.get("fw_version")
        return str(value) if value not in (None, "") else None

    @property
    def model(self) -> str:
        device_type = optional_int(self.settings.get("device_type_id"))
        if device_type is None:
            return "WiFIRE D2"
        return f"WiFIRE D2 (device type {device_type})"

    # -- climate ----------------------------------------------------------

    @property
    def climate_mode(self) -> str:
        return "heat" if self.system_status in HEATING_STATUSES else "off"

    @property
    def climate_action(self) -> str:
        status = self.system_status
        if status in (4, 5):
            return "preheating"
        if status in (6, 7):
            return "heating"
        if status == 8:
            return "fan"
        return "off"

    # -- timers -----------------------------------------------------------

    @property
    def cook_timer_end(self) -> int:
        return as_int(self.status.get("cook_timer_end"))

    def timer_remaining(self, now: float) -> int:
        end = self.cook_timer_end
        if end <= 0:
            return 0
        try:
            remaining = int(end - now)
        except (TypeError, ValueError, OverflowError):
            return 0
        return max(0, remaining)

    def timer_minutes_remaining(self, now: float) -> int:
        remaining = self.timer_remaining(now)
        return ceil(remaining / 60) if remaining > 0 else 0

    # -- diagnostics ------------------------------------------------------

    def diagnostic(self, key: str) -> int | float | None:
        return optional_number(self.diagnostics.get(key))

    # -- probe fell-out heuristic ----------------------------------------

    def fell_out_condition(self, delta_f: float) -> bool:
        if not self.probe_connected or self.system_status not in FELL_OUT_STATUSES:
            return False
        grill = self.grill_temperature
        probe = self.probe_temperature
        if grill is None or probe is None:
            return False
        return grill - probe <= delta_f

    def update_fell_out(self, now: float, delta_f: float, minutes: float) -> bool:
        """Advance the fell-out timer and return whether the boolean changed."""
        previous = self.fell_out
        if not self.fell_out_condition(delta_f):
            self.fell_out_started = None
            self.fell_out = False
        else:
            if self.fell_out_started is None:
                self.fell_out_started = now
            self.fell_out = (now - self.fell_out_started) >= minutes * 60
        return previous != self.fell_out
