"""Shared test helpers: fixture replay, synthetic payloads, fake clock."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"
MESSAGES_LOG = FIXTURES / "session1-messages.log"
UUID = "AABBCCDDEEFF"
BASE_TOPIC = "lofire"
DISCOVERY_PREFIX = "homeassistant"


@dataclass(frozen=True, slots=True)
class FixtureMessage:
    epoch: float
    topic: str
    payload: bytes


class FakeClock:
    def __init__(self, now: float = 1_000.0) -> None:
        self.now = float(now)

    def __call__(self) -> float:
        return self.now

    def set(self, now: float) -> None:
        self.now = float(now)

    def advance(self, seconds: float) -> None:
        self.now += float(seconds)


def load_fixture_messages() -> list[FixtureMessage]:
    records: list[FixtureMessage] = []
    for line in MESSAGES_LOG.read_bytes().split(b"\n"):
        if not line.strip():
            continue
        timestamp, topic, payload = line.split(b" ", 2)
        epoch = datetime.fromisoformat(timestamp.decode()).timestamp()
        records.append(FixtureMessage(epoch, topic.decode(), payload))
    return records


STATUS_DEFAULTS: dict[str, Any] = {
    "time": 0,
    "server_status": 0,
    "system_status": 3,
    "grill": 47,
    "set": 165,
    "units": 1,
    "smoke": 0,
    "keepwarm": 0,
    "probe_con": 0,
    "probe_alarm_fired": 0,
    "probe": 0,
    "probe_set": 0,
    "ambient": 71,
    "errors": 0,
    "pellet_level": 25,
    "cook_timer_start": 0,
    "cook_timer_end": 0,
    "cook_timer_complete": 0,
    "cook_id": 0,
}


def status_payload(uuid: str = UUID, **overrides: Any) -> bytes:
    status = dict(STATUS_DEFAULTS)
    status.update(overrides)
    return json.dumps(
        {"uuid": uuid, "schema_version": "1.0", "status": status}
    ).encode()


def settings_payload(uuid: str = UUID, **overrides: Any) -> bytes:
    settings = {
        "time": 0,
        "ssid": "example-ssid",
        "rssi": -52,
        "speaker": 1,
        "language": 0,
        "units": 1,
        "fw_version": "02.02.05",
        "config_version": "04.017",
        "feature": 0,
        "fw_build_num": "20240719.125005",
        "device_type_id": 2104,
    }
    settings.update(overrides)
    return json.dumps(
        {"uuid": uuid, "schema_version": "1.0", "settings": settings}
    ).encode()


def features_payload(
    uuid: str = UUID, max_grill_temp: int = 500, **overrides: Any
) -> bytes:
    features = {
        "time": 0,
        "pellet_sensor_enabled": 1,
        "pellet_sensor_connected": 1,
        "super_smoke_enabled": 0,
        "cold_smoke_enabled": 0,
        "grill_mode_enabled": 0,
        "open_loop_mode_enabled": 0,
    }
    features.update(overrides)
    return json.dumps(
        {
            "uuid": uuid,
            "schema_version": "1.0",
            "features": features,
            "limits": {"max_grill_temp": max_grill_temp},
        }
    ).encode()


def diag_payload(*diagnostics: dict[str, Any], uuid: str = UUID, separator: bytes = b"\x00") -> bytes:
    objects = [
        json.dumps(
            {"uuid": uuid, "schema_version": "1.0", "diagnostics": values}
        ).encode()
        for values in diagnostics
    ]
    return separator.join(objects)


def diagnostic(
    time: int = 0,
    auger: int = 40,
    fan: int = 100,
    hotrod: int = 7,
    fan_tach: float = 1200.0,
    auger_current: float = 41.9,
    hotrod_current: float = 312.2,
    hotrod_resistance: float = 5.5,
    hotrod_voltage: float = 1.7,
    cold_weather: int = 1,
    hot_weather: int = 0,
) -> dict[str, Any]:
    return {
        "time": time,
        "auger": auger,
        "fan": fan,
        "hotrod": hotrod,
        "pidout": 0,
        "p": 4.0,
        "i": 750.0,
        "d": 800.0,
        "lid_open": 0,
        "hot_weather": hot_weather,
        "cold_weather": cold_weather,
        "flame_out_reignite": 0,
        "auger_current": auger_current,
        "hotrod_current": hotrod_current,
        "auger_tach": 0.0,
        "fan_tach": fan_tach,
        "hotrod_resistance": hotrod_resistance,
        "hotrod_voltage": hotrod_voltage,
    }


def alert_payload(
    alert_id: int, alert_type: int = 0, uuid: str = UUID, alert_time: int = 0
) -> bytes:
    return json.dumps(
        {
            "uuid": uuid,
            "schema_version": "1.0",
            "alert": {
                "alert_id": alert_id,
                "alert_type": alert_type,
                "alert_time": alert_time,
                "alert_data": {},
            },
        }
    ).encode()


def config(**overrides: Any):
    from lofire_bridge.config import Config

    values = {
        "grill_mqtt_host": "127.0.0.1",
        "ha_mqtt_host": "127.0.0.1",
        "poll_seconds": 60,
        "offline_after_seconds": 180,
        "fell_out_delta_f": 15,
        "fell_out_minutes": 3,
    }
    values.update(overrides)
    return Config(**values)

