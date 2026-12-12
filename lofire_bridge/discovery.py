"""Home Assistant MQTT-discovery payload construction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .state import ALERT_EVENT_TYPES, GrillState
from .topics import Topics

DEVICE_NAME = "LoFIRE Grill"
MANUFACTURER = "Traeger (unofficial)"
ORIGIN = {"name": "lofire-bridge"}


@dataclass(frozen=True, slots=True)
class DiscoveryEntity:
    component: str
    key: str
    config: dict[str, Any]


def _device(state: GrillState) -> dict[str, Any]:
    device: dict[str, Any] = {
        "identifiers": [f"lofire_{state.uuid}"],
        "name": DEVICE_NAME,
        "manufacturer": MANUFACTURER,
        "model": state.model,
    }
    if state.firmware_version:
        device["sw_version"] = state.firmware_version
    return device


def _availability(state: GrillState, topics: Topics) -> list[dict[str, str]]:
    return [
        {
            "topic": topics.availability_topic(state.uuid),
            "payload_available": "online",
            "payload_not_available": "offline",
        },
        {
            "topic": topics.bridge_status_topic,
            "payload_available": "online",
            "payload_not_available": "offline",
        },
    ]


def _base(
    state: GrillState,
    topics: Topics,
    component: str,
    key: str,
    name: str,
    *,
    entity_category: str | None = None,
    icon: str | None = None,
) -> dict[str, Any]:
    config: dict[str, Any] = {
        "name": name,
        "unique_id": f"lofire_{state.uuid}_{key}",
        "availability": _availability(state, topics),
        "availability_mode": "all",
        "device": _device(state),
        "origin": ORIGIN,
    }
    if entity_category:
        config["entity_category"] = entity_category
    if icon:
        config["icon"] = icon
    return config


def _sensor(
    state: GrillState,
    topics: Topics,
    *,
    key: str,
    name: str,
    unit: str | None = None,
    device_class: str | None = None,
    state_class: str | None = "measurement",
    entity_category: str | None = None,
    icon: str | None = None,
) -> DiscoveryEntity:
    config = _base(
        state,
        topics,
        "sensor",
        key,
        name,
        entity_category=entity_category,
        icon=icon,
    )
    config["state_topic"] = topics.state_topic(state.uuid, "sensor", key)
    if unit is not None:
        config["unit_of_measurement"] = unit
    if device_class is not None:
        config["device_class"] = device_class
    if state_class is not None:
        config["state_class"] = state_class
    return DiscoveryEntity("sensor", key, config)


def _binary_sensor(
    state: GrillState,
    topics: Topics,
    *,
    key: str,
    name: str,
    entity_category: str | None = None,
    icon: str | None = None,
) -> DiscoveryEntity:
    config = _base(
        state,
        topics,
        "binary_sensor",
        key,
        name,
        entity_category=entity_category,
        icon=icon,
    )
    config.update(
        {
            "state_topic": topics.state_topic(state.uuid, "binary_sensor", key),
            "payload_on": "ON",
            "payload_off": "OFF",
        }
    )
    return DiscoveryEntity("binary_sensor", key, config)


def _number(
    state: GrillState,
    topics: Topics,
    *,
    key: str,
    name: str,
    minimum: int,
    maximum: int,
    step: int,
    unit: str,
    icon: str | None = None,
) -> DiscoveryEntity:
    config = _base(state, topics, "number", key, name, icon=icon)
    config.update(
        {
            "state_topic": topics.state_topic(state.uuid, "number", key),
            "command_topic": topics.command_topic(state.uuid, "number", key),
            "min": minimum,
            "max": maximum,
            "step": step,
            "unit_of_measurement": unit,
        }
    )
    return DiscoveryEntity("number", key, config)


def build_discovery(state: GrillState, topics: Topics) -> list[DiscoveryEntity]:
    """Build every discovery entity for one grill in a stable order."""
    uuid = state.uuid
    unit = state.temperature_unit  # climate wants "F"/"C"
    sensor_unit = f"°{unit}"  # sensors with device_class temperature need "°F"/"°C" or HA drops them
    entities: list[DiscoveryEntity] = []

    climate = _base(state, topics, "climate", "climate", "Grill", icon="mdi:grill")
    climate.update(
        {
            "current_temperature_topic": topics.state_topic(
                uuid, "climate", "current_temperature"
            ),
            "current_temperature_template": (
                "{{ None if value in ['unknown', 'None', ''] else value | float }}"
            ),
            "temperature_state_topic": topics.state_topic(uuid, "climate", "temperature"),
            "temperature_command_topic": topics.command_topic(
                uuid, "climate", "temperature"
            ),
            "mode_state_topic": topics.state_topic(uuid, "climate", "mode"),
            "mode_command_topic": topics.command_topic(uuid, "climate", "mode"),
            "action_topic": topics.state_topic(uuid, "climate", "action"),
            "modes": ["off", "heat"],
            "min_temp": 165,
            "max_temp": state.max_grill_temperature,
            "temp_step": 5,
            "temperature_unit": unit,
        }
    )
    entities.append(DiscoveryEntity("climate", "climate", climate))

    entities.extend(
        [
            _sensor(
                state,
                topics,
                key="probe",
                name="Probe temperature",
                unit=sensor_unit,
                device_class="temperature",
            ),
            _sensor(
                state,
                topics,
                key="pellet_level",
                name="Pellet level",
                unit="%",
                icon="mdi:gauge",
            ),
            _sensor(
                state,
                topics,
                key="ambient",
                name="Controller temperature",
                unit=sensor_unit,
                device_class="temperature",
            ),
            _sensor(
                state,
                topics,
                key="status",
                name="Status",
                state_class=None,
                icon="mdi:grill",
            ),
            _sensor(
                state,
                topics,
                key="cook_timer",
                name="Cook timer",
                unit="s",
                device_class="duration",
                icon="mdi:timer-outline",
            ),
            _sensor(state, topics, key="clean_countdown", name="Cooks until grill clean",
                    icon="mdi:broom"),
            _sensor(state, topics, key="grease_countdown", name="grease_trap_clean_countdown",
                    entity_category="diagnostic", icon="mdi:counter"),
            _sensor(state, topics, key="cook_cycles", name="Lifetime cooks", state_class="total_increasing",
                    entity_category="diagnostic", icon="mdi:counter"),
            _sensor(state, topics, key="runtime_hours", name="Lifetime runtime", unit="h",
                    state_class="total_increasing", entity_category="diagnostic", icon="mdi:clock-outline"),
            _sensor(state, topics, key="lifetime_errors", name="Lifetime errors", state_class="total_increasing",
                    entity_category="diagnostic", icon="mdi:alert-circle-outline"),
            _binary_sensor(state, topics, key="clean_needed", name="Grill needs cleaning", icon="mdi:broom"),
            _binary_sensor(state, topics, key="grease_needed", name="grease_trap_clean_countdown at 0",
                           entity_category="diagnostic", icon="mdi:counter"),
            _sensor(
                state,
                topics,
                key="rssi",
                name="WiFi RSSI",
                unit="dBm",
                device_class="signal_strength",
                entity_category="diagnostic",
            ),
            _sensor(
                state,
                topics,
                key="firmware",
                name="Firmware",
                state_class=None,
                entity_category="diagnostic",
                icon="mdi:chip",
            ),
            _sensor(
                state,
                topics,
                key="errors",
                name="Errors",
                entity_category="diagnostic",
                icon="mdi:alert-circle-outline",
            ),
            _sensor(
                state,
                topics,
                key="fan_tach",
                name="Fan tachometer",
                unit="rpm",
                entity_category="diagnostic",
                icon="mdi:fan",
            ),
            _sensor(
                state,
                topics,
                key="auger",
                name="Auger duty cycle",
                unit="%",
                entity_category="diagnostic",
            ),
            _sensor(
                state,
                topics,
                key="fan",
                name="Fan duty cycle",
                unit="%",
                entity_category="diagnostic",
            ),
            _sensor(
                state,
                topics,
                key="hotrod",
                name="Hot rod duty cycle",
                unit="%",
                entity_category="diagnostic",
            ),
            _sensor(
                state,
                topics,
                key="auger_current",
                name="Auger current",
                unit="A",
                device_class="current",
                entity_category="diagnostic",
            ),
            _sensor(
                state,
                topics,
                key="hotrod_current",
                name="Hot rod current",
                unit="A",
                device_class="current",
                entity_category="diagnostic",
            ),
            _sensor(
                state,
                topics,
                key="hotrod_resistance",
                name="Hot rod resistance",
                unit="Ω",
                entity_category="diagnostic",
            ),
            _sensor(
                state,
                topics,
                key="hotrod_voltage",
                name="Hot rod voltage",
                unit="V",
                device_class="voltage",
                entity_category="diagnostic",
            ),
        ]
    )

    entities.extend(
        [
            _binary_sensor(state, topics, key="probe_connected", name="Probe connected"),
            _binary_sensor(state, topics, key="probe_alarm", name="Probe alarm fired"),
            _binary_sensor(
                state,
                topics,
                key="cold_weather",
                name="Cold weather",
                entity_category="diagnostic",
            ),
            _binary_sensor(
                state,
                topics,
                key="hot_weather",
                name="Hot weather",
                entity_category="diagnostic",
            ),
            _binary_sensor(
                state,
                topics,
                key="probe_fell_out",
                name="Probe may have fallen out",
                icon="mdi:thermometer-alert",
            ),
        ]
    )

    entities.extend(
        [
            _number(
                state,
                topics,
                key="probe_target",
                name="Probe target",
                minimum=50,
                maximum=250,
                step=1,
                unit=sensor_unit,
                icon="mdi:thermometer",
            ),
            _number(
                state,
                topics,
                key="timer_minutes",
                name="Timer (minutes)",
                minimum=1,
                maximum=1440,
                step=1,
                unit="min",
                icon="mdi:timer-outline",
            ),
        ]
    )

    keep_warm = _base(state, topics, "switch", "keep_warm", "Keep warm", icon="mdi:fire")
    keep_warm.update(
        {
            "state_topic": topics.state_topic(uuid, "switch", "keep_warm"),
            "command_topic": topics.command_topic(uuid, "switch", "keep_warm"),
            "payload_on": "18",
            "payload_off": "19",
            "state_on": "ON",
            "state_off": "OFF",
        }
    )
    entities.append(DiscoveryEntity("switch", "keep_warm", keep_warm))

    for key, name, payload, icon in (
        ("shutdown", "Shutdown", "17", "mdi:power"),
        ("clear_timer", "Clear timer", "13", "mdi:timer-off-outline"),
        ("refresh", "Refresh", "90", "mdi:refresh"),
    ):
        config = _base(state, topics, "button", key, name, icon=icon)
        config.update(
            {
                "command_topic": topics.command_topic(uuid, "button", key),
                "payload_press": payload,
            }
        )
        entities.append(DiscoveryEntity("button", key, config))

    alert = _base(state, topics, "event", "alert", "Alert", icon="mdi:bell-alert")
    alert.update(
        {
            "state_topic": topics.state_topic(uuid, "event", "alert"),
            "value_template": "{{ value_json.event_type }}",
            "event_types": list(ALERT_EVENT_TYPES),
        }
    )
    entities.append(DiscoveryEntity("event", "alert", alert))

    return entities
