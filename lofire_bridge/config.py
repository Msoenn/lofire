"""Environment-driven configuration for lofire-bridge."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

DEFAULT_GRILL_MQTT_HOST = "127.0.0.1"
DEFAULT_HA_MQTT_HOST = "127.0.0.1"
DEFAULT_MQTT_PORT = 1883
DEFAULT_DISCOVERY_PREFIX = "homeassistant"
DEFAULT_BASE_TOPIC = "lofire"
DEFAULT_POLL_SECONDS = 60
DEFAULT_OFFLINE_AFTER_SECONDS = 180
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_FELL_OUT_DELTA_F = 15
DEFAULT_FELL_OUT_MINUTES = 3


def _text(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(name)
    if value is None or not value.strip():
        return default
    return value.strip()


def _optional_text(env: Mapping[str, str], name: str) -> str | None:
    value = env.get(name)
    if value is None or value == "":
        return None
    return value


def _int(env: Mapping[str, str], name: str, default: int, *, minimum: int | None = None) -> int:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def _float(env: Mapping[str, str], name: str, default: float, *, minimum: float | None = None) -> float:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


@dataclass(frozen=True, slots=True)
class Config:
    """Bridge configuration.  Defaults match the home-lab setup."""

    grill_mqtt_host: str = DEFAULT_GRILL_MQTT_HOST
    grill_mqtt_port: int = DEFAULT_MQTT_PORT
    grill_mqtt_user: str | None = None
    grill_mqtt_pass: str | None = None
    ha_mqtt_host: str = DEFAULT_HA_MQTT_HOST
    ha_mqtt_port: int = DEFAULT_MQTT_PORT
    ha_mqtt_user: str | None = None
    ha_mqtt_pass: str | None = None
    discovery_prefix: str = DEFAULT_DISCOVERY_PREFIX
    base_topic: str = DEFAULT_BASE_TOPIC
    poll_seconds: int = DEFAULT_POLL_SECONDS
    offline_after_seconds: int = DEFAULT_OFFLINE_AFTER_SECONDS
    log_level: str = DEFAULT_LOG_LEVEL
    fell_out_delta_f: float = DEFAULT_FELL_OUT_DELTA_F
    fell_out_minutes: float = DEFAULT_FELL_OUT_MINUTES

    def __post_init__(self) -> None:
        for name in ("grill_mqtt_port", "ha_mqtt_port"):
            port = getattr(self, name)
            if not 1 <= port <= 65535:
                raise ValueError(f"{name} must be between 1 and 65535, got {port}")
        if self.poll_seconds < 1:
            raise ValueError("POLL_SECONDS must be >= 1")
        if self.offline_after_seconds < 1:
            raise ValueError("OFFLINE_AFTER_SECONDS must be >= 1")
        if self.fell_out_minutes < 0:
            raise ValueError("FELL_OUT_MINUTES must be >= 0")
        if self.fell_out_delta_f < 0:
            raise ValueError("FELL_OUT_DELTA_F must be >= 0")
        if not self.discovery_prefix.strip("/").strip():
            raise ValueError("DISCOVERY_PREFIX must not be empty")
        if not self.base_topic.strip("/").strip():
            raise ValueError("BASE_TOPIC must not be empty")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Config":
        env = os.environ if environ is None else environ
        return cls(
            grill_mqtt_host=_text(env, "GRILL_MQTT_HOST", DEFAULT_GRILL_MQTT_HOST),
            grill_mqtt_port=_int(env, "GRILL_MQTT_PORT", DEFAULT_MQTT_PORT),
            grill_mqtt_user=_optional_text(env, "GRILL_MQTT_USER"),
            grill_mqtt_pass=_optional_text(env, "GRILL_MQTT_PASS"),
            ha_mqtt_host=_text(env, "HA_MQTT_HOST", DEFAULT_HA_MQTT_HOST),
            ha_mqtt_port=_int(env, "HA_MQTT_PORT", DEFAULT_MQTT_PORT),
            ha_mqtt_user=_optional_text(env, "HA_MQTT_USER"),
            ha_mqtt_pass=_optional_text(env, "HA_MQTT_PASS"),
            discovery_prefix=_text(env, "DISCOVERY_PREFIX", DEFAULT_DISCOVERY_PREFIX)
            .strip("/")
            .strip(),
            base_topic=_text(env, "BASE_TOPIC", DEFAULT_BASE_TOPIC).strip("/").strip(),
            poll_seconds=_int(env, "POLL_SECONDS", DEFAULT_POLL_SECONDS, minimum=1),
            offline_after_seconds=_int(
                env, "OFFLINE_AFTER_SECONDS", DEFAULT_OFFLINE_AFTER_SECONDS, minimum=1
            ),
            log_level=_text(env, "LOG_LEVEL", DEFAULT_LOG_LEVEL).upper(),
            fell_out_delta_f=_float(
                env, "FELL_OUT_DELTA_F", DEFAULT_FELL_OUT_DELTA_F, minimum=0
            ),
            fell_out_minutes=_float(env, "FELL_OUT_MINUTES", DEFAULT_FELL_OUT_MINUTES, minimum=0),
        )
