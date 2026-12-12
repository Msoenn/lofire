"""Broker-independent bridge logic.

``BridgeCore`` consumes decoded MQTT messages and returns the messages that
should be published.  The MQTT service is only a transport around it, which is
what makes the behaviour testable without a broker.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable

from . import commands, protocol
from .config import Config
from .discovery import build_discovery
from .state import GrillState, alert_name, as_int
from .topics import Topics

log = logging.getLogger(__name__)

BROKER_GRILL = "grill"
BROKER_HA = "ha"

@dataclass(frozen=True, slots=True)
class OutgoingMessage:
    broker: str
    topic: str
    payload: str
    retain: bool = False


def _payload(value: Any) -> str:
    return "unknown" if value is None else str(value)


def _binary(value: bool) -> str:
    return "ON" if value else "OFF"


class BridgeCore:
    def __init__(
        self,
        config: Config,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.config = config
        self.topics = Topics(config.base_topic, config.discovery_prefix)
        self._clock = clock
        self.grill_states: dict[str, GrillState] = {}
        self._published_availability: dict[str, str] = {}
        self._discovery_signatures: dict[str, tuple[Any, ...]] = {}

    # -- public API -------------------------------------------------------

    def get_state(self, uuid: str) -> GrillState:
        return self._state(uuid)

    def handle_message(
        self, topic: str, payload: bytes | bytearray | memoryview | str | None
    ) -> list[OutgoingMessage]:
        """Handle one inbound MQTT message from either broker."""
        try:
            now = self._clock()
            leaf = topic.rsplit("/", 1)[-1]
            if topic.startswith("$aws/rules/"):
                if leaf == protocol.STATUS_RULE:
                    return self._on_status(payload, now)
                if leaf == protocol.SETTINGS_RULE:
                    return self._on_settings(payload, now)
                if leaf == protocol.FEATURES_RULE:
                    return self._on_features(payload, now)
                if leaf == protocol.ALERTS_RULE:
                    return self._on_alert(payload, now)
                if leaf == protocol.DIAG_RULE:
                    return self._on_diag(payload, now)
                if leaf == protocol.USAGE_RULE:
                    return self._on_usage(payload, now)
                if leaf == protocol.CUSTOM_COOK_RULE:
                    return self._on_custom_cook(payload, now)

            parts = topic.split("/")
            if len(parts) == 3 and parts[0] == "prod" and parts[2] == "lwt":
                return self._on_lwt(parts[1])

            if self._is_command_topic(topic):
                return self._on_command(topic, payload)

            log.debug("Ignoring unsupported topic %s", topic)
            return []
        except Exception:
            log.exception("Failed to process message on %s", topic)
            return []

    def tick(self) -> list[OutgoingMessage]:
        """Time-driven work: polling, availability, timers, fell-out state."""
        now = self._clock()
        out: list[OutgoingMessage] = []
        try:
            for state in list(self.grill_states.values()):
                online = state.is_online(now, self.config.offline_after_seconds)
                out.extend(self._sync_availability(state, online))
                if not online:
                    state.reset_fell_out()
                    continue

                if state.next_poll is None:
                    state.next_poll = now + self.config.poll_seconds
                elif now >= state.next_poll:
                    out.append(self._run_cmd(state.uuid, commands.REFRESH))
                    while state.next_poll <= now:
                        state.next_poll += self.config.poll_seconds

                changed = state.update_fell_out(
                    now, self.config.fell_out_delta_f, self.config.fell_out_minutes
                )
                if changed and state.last_published_fell_out != state.fell_out:
                    out.append(self._fell_out_message(state))
                    state.last_published_fell_out = state.fell_out

                remaining = state.timer_remaining(now)
                if remaining != state.last_published_timer:
                    out.append(self._timer_message(state, remaining))
                    state.last_published_timer = remaining
                minutes = state.timer_minutes_remaining(now)
                if minutes != state.last_published_timer_minutes:
                    out.append(self._timer_minutes_message(state, minutes))
                    state.last_published_timer_minutes = minutes
        except Exception:
            log.exception("Failed during bridge tick")
        return out

    def bootstrap_messages(self) -> list[OutgoingMessage]:
        """Republish discovery and liveness after the HA broker reconnects."""
        now = self._clock()
        out: list[OutgoingMessage] = []
        for state in self.grill_states.values():
            online = state.is_online(now, self.config.offline_after_seconds)
            availability = "online" if online else "offline"
            out.append(
                OutgoingMessage(
                    BROKER_HA,
                    self.topics.availability_topic(state.uuid),
                    availability,
                    retain=True,
                )
            )
            self._published_availability[state.uuid] = availability
            out.extend(self._discovery_for(state))
            self._discovery_signatures[state.uuid] = self._discovery_signature(state)
        return out

    # -- message handlers -------------------------------------------------

    def _state(self, uuid: str) -> GrillState:
        state = self.grill_states.get(uuid)
        if state is None:
            state = GrillState(uuid=uuid)
            self.grill_states[uuid] = state
        return state

    def _on_status(self, payload: Any, now: float) -> list[OutgoingMessage]:
        obj = protocol.parse_status(payload)
        if obj is None:
            return []
        uuid = obj["uuid"]
        state = self._state(uuid)
        state.status = obj["status"]
        state.touch(now)
        if state.next_poll is None:
            state.next_poll = now + self.config.poll_seconds
        state.update_fell_out(
            now, self.config.fell_out_delta_f, self.config.fell_out_minutes
        )
        out = self._sync_metadata(state, now)
        out.extend(self._all_state_messages(state, now))
        return out

    def _on_settings(self, payload: Any, now: float) -> list[OutgoingMessage]:
        obj = protocol.parse_settings(payload)
        if obj is None:
            return []
        state = self._state(obj["uuid"])
        state.settings = obj["settings"]
        state.touch(now)
        out = self._sync_metadata(state, now)
        out.extend(self._all_state_messages(state, now))
        return out

    def _on_features(self, payload: Any, now: float) -> list[OutgoingMessage]:
        obj = protocol.parse_features(payload)
        if obj is None:
            return []
        state = self._state(obj["uuid"])
        state.features = obj["features"]
        limits = obj.get("limits")
        state.limits = limits if isinstance(limits, dict) else {}
        state.touch(now)
        out = self._sync_metadata(state, now)
        out.extend(self._all_state_messages(state, now))
        return out

    def _on_diag(self, payload: Any, now: float) -> list[OutgoingMessage]:
        records = protocol.parse_diag_batch(payload)
        if not records:
            return []
        out: list[OutgoingMessage] = []
        touched: set[str] = set()
        for record in records:
            uuid = record["uuid"]
            state = self._state(uuid)
            state.diagnostics = record["diagnostics"]
            state.touch(now)
            touched.add(uuid)
        for uuid in touched:
            state = self.grill_states[uuid]
            out.extend(self._sync_metadata(state, now))
            out.extend(self._all_state_messages(state, now))
        return out

    def _on_alert(self, payload: Any, now: float) -> list[OutgoingMessage]:
        obj = protocol.parse_alert(payload)
        if obj is None:
            return []
        uuid = obj["uuid"]
        state = self._state(uuid)
        state.touch(now)
        alert = obj["alert"]
        alert_id = as_int(alert.get("alert_id"))
        alert_type = as_int(alert.get("alert_type"))
        out = self._sync_metadata(state, now)
        event = {
            "event_type": alert_name(alert_id),
            "alert_id": alert_id,
            "alert_type": alert_type,
        }
        out.append(
            OutgoingMessage(
                BROKER_HA,
                self.topics.state_topic(uuid, "event", "alert"),
                json.dumps(event, separators=(",", ":")),
                retain=False,
            )
        )
        return out

    def _on_usage(self, payload: Any, now: float) -> list[OutgoingMessage]:
        obj = protocol.parse_usage(payload)
        if obj is None:
            return []
        state = self._state(obj["uuid"])
        state.usage = obj
        state.touch(now)
        log.debug("Usage payload for %s: %r", state.uuid, obj)
        return self._sync_metadata(state, now) + self._all_state_messages(state, now)

    def _on_custom_cook(self, payload: Any, now: float) -> list[OutgoingMessage]:
        obj = protocol.parse_custom_cook(payload)
        if obj is None:
            return []
        state = self._state(obj["uuid"])
        state.custom_cook = obj
        state.touch(now)
        log.debug("Custom cook payload for %s: %r", state.uuid, obj)
        return self._sync_metadata(state, now)

    def _on_lwt(self, uuid: str) -> list[OutgoingMessage]:
        state = self._state(uuid)
        state.mark_lwt()
        log.info("Grill %s reported offline (LWT)", uuid)
        return self._sync_availability(state, online=False)

    # -- commands ---------------------------------------------------------

    def _is_command_topic(self, topic: str) -> bool:
        prefix = f"{self.topics.base_topic}/"
        if not topic.startswith(prefix):
            return False
        parts = topic[len(prefix) :].split("/")
        return len(parts) == 4 and parts[3] == "set"

    def _on_command(self, topic: str, payload: Any) -> list[OutgoingMessage]:
        parts = topic[len(self.topics.base_topic) + 1 :].split("/")
        uuid, domain, key, _ = parts
        text = protocol.decode_payload(payload).strip()
        state = self._state(uuid)

        if domain == "climate" and key == "temperature":
            value = commands.parse_number(text)
            if value is None:
                log.warning("Ignoring invalid grill temperature command %r", text)
                return []
            return [
                self._run_cmd(
                    uuid,
                    commands.grill_temperature_command(
                        value, state.max_grill_temperature
                    ),
                )
            ]

        if domain == "climate" and key == "mode":
            mode = text.lower()
            if mode == "off":
                return [self._run_cmd(uuid, commands.SHUTDOWN)]
            if mode == "heat":
                log.warning(
                    "Ignoring 'heat' command for %s: ignition is only possible at the grill",
                    uuid,
                )
                return []
            log.warning("Ignoring unknown climate mode %r", text)
            return []

        if domain == "number" and key == "probe_target":
            value = commands.parse_number(text)
            if value is None:
                log.warning("Ignoring invalid probe target %r", text)
                return []
            return [self._run_cmd(uuid, commands.probe_target_command(value))]

        if domain == "number" and key == "timer_minutes":
            value = commands.parse_number(text)
            if value is None:
                log.warning("Ignoring invalid timer minutes %r", text)
                return []
            return [self._run_cmd(uuid, commands.timer_command(value))]

        if domain == "switch" and key == "keep_warm":
            state_text = text.upper()
            if state_text == "ON":
                return [self._run_cmd(uuid, commands.KEEP_WARM_ON)]
            if state_text == "OFF":
                return [self._run_cmd(uuid, commands.KEEP_WARM_OFF)]
            log.warning("Ignoring invalid keep-warm command %r", text)
            return []

        if domain == "button":
            command = commands.BUTTON_COMMANDS.get(key)
            if command is None:
                log.warning("Ignoring unknown button %r", key)
                return []
            return [self._run_cmd(uuid, command)]

        log.warning("Ignoring unsupported command topic %s", topic)
        return []

    def _run_cmd(self, uuid: str, payload: str) -> OutgoingMessage:
        return OutgoingMessage(
            BROKER_GRILL, self.topics.run_cmd_topic(uuid), payload, retain=False
        )

    # -- publishing helpers ----------------------------------------------

    def _discovery_signature(self, state: GrillState) -> tuple[Any, ...]:
        return (
            state.temperature_unit,
            state.max_grill_temperature,
            state.model,
            state.firmware_version,
        )

    def _discovery_for(self, state: GrillState) -> list[OutgoingMessage]:
        out: list[OutgoingMessage] = []
        for entity in build_discovery(state, self.topics):
            out.append(
                OutgoingMessage(
                    BROKER_HA,
                    self.topics.discovery_topic(entity.component, state.uuid, entity.key),
                    json.dumps(entity.config, separators=(",", ":"), sort_keys=True),
                    retain=True,
                )
            )
        return out

    def _sync_availability(
        self, state: GrillState, online: bool
    ) -> list[OutgoingMessage]:
        availability = "online" if online else "offline"
        if self._published_availability.get(state.uuid) == availability:
            return []
        self._published_availability[state.uuid] = availability
        return [
            OutgoingMessage(
                BROKER_HA,
                self.topics.availability_topic(state.uuid),
                availability,
                retain=True,
            )
        ]

    def _sync_metadata(self, state: GrillState, now: float) -> list[OutgoingMessage]:
        out = self._sync_availability(
            state, state.is_online(now, self.config.offline_after_seconds)
        )
        signature = self._discovery_signature(state)
        if self._discovery_signatures.get(state.uuid) != signature:
            out.extend(self._discovery_for(state))
            self._discovery_signatures[state.uuid] = signature
        return out

    def _all_state_messages(self, state: GrillState, now: float) -> list[OutgoingMessage]:
        out: list[OutgoingMessage] = []

        def add(domain: str, key: str, value: Any) -> None:
            out.append(
                OutgoingMessage(
                    BROKER_HA,
                    self.topics.state_topic(state.uuid, domain, key),
                    _payload(value),
                    retain=True,
                )
            )

        add("climate", "current_temperature", state.grill_temperature)
        add("climate", "temperature", state.setpoint)
        add("climate", "mode", state.climate_mode)
        add("climate", "action", state.climate_action)

        add("sensor", "probe", state.probe_temperature)
        add("sensor", "pellet_level", state.pellet_level)
        add("sensor", "ambient", state.ambient_temperature)
        add("sensor", "status", state.status_text)
        remaining = state.timer_remaining(now)
        add("sensor", "cook_timer", remaining)
        add("sensor", "rssi", state.rssi)
        add("sensor", "firmware", state.firmware_version)
        add("sensor", "errors", state.errors)
        for key in (
            "fan_tach",
            "auger",
            "fan",
            "hotrod",
            "auger_current",
            "hotrod_current",
            "hotrod_resistance",
            "hotrod_voltage",
        ):
            add("sensor", key, state.diagnostic(key))

        add("binary_sensor", "probe_connected", _binary(state.probe_connected))
        add("binary_sensor", "probe_alarm", _binary(state.probe_alarm_fired))
        add(
            "binary_sensor",
            "cold_weather",
            _binary(as_int(state.diagnostics.get("cold_weather")) == 1),
        )
        add(
            "binary_sensor",
            "hot_weather",
            _binary(as_int(state.diagnostics.get("hot_weather")) == 1),
        )
        add("binary_sensor", "probe_fell_out", _binary(state.fell_out))

        # Usage report (sent by the grill at the end of a cook/cool-down): clean reminders + lifetime stats.
        usage = (state.usage or {}).get("usage")
        if isinstance(usage, dict):
            clean = as_int(usage.get("grill_clean_countdown"))
            grease = as_int(usage.get("grease_trap_clean_countdown"))
            add("sensor", "clean_countdown", clean)
            add("sensor", "grease_countdown", grease)
            add("binary_sensor", "clean_needed", _binary(clean == 0))
            add("binary_sensor", "grease_needed", _binary(grease == 0))
            add("sensor", "cook_cycles", as_int(usage.get("cook_cycles")))
            runtime = as_int(usage.get("runtime"))
            add("sensor", "runtime_hours", None if runtime is None else round(runtime / 3600, 1))
            stats = usage.get("error_stats")
            if isinstance(stats, dict):
                add("sensor", "lifetime_errors", sum(as_int(v) or 0 for v in stats.values()))

        add("number", "probe_target", state.probe_target)
        minutes = state.timer_minutes_remaining(now)
        add("number", "timer_minutes", minutes)

        add("switch", "keep_warm", _binary(state.keep_warm))

        state.last_published_timer = remaining
        state.last_published_timer_minutes = minutes
        state.last_published_fell_out = state.fell_out
        return out

    def _timer_message(self, state: GrillState, remaining: int) -> OutgoingMessage:
        return OutgoingMessage(
            BROKER_HA,
            self.topics.state_topic(state.uuid, "sensor", "cook_timer"),
            str(remaining),
            retain=True,
        )

    def _timer_minutes_message(self, state: GrillState, minutes: int) -> OutgoingMessage:
        return OutgoingMessage(
            BROKER_HA,
            self.topics.state_topic(state.uuid, "number", "timer_minutes"),
            str(minutes),
            retain=True,
        )

    def _fell_out_message(self, state: GrillState) -> OutgoingMessage:
        return OutgoingMessage(
            BROKER_HA,
            self.topics.state_topic(state.uuid, "binary_sensor", "probe_fell_out"),
            _binary(state.fell_out),
            retain=True,
        )
