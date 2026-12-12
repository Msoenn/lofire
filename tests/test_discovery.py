from __future__ import annotations

import json
import re

from lofire_bridge.discovery import build_discovery
from tests.helpers import (
    BASE_TOPIC,
    DISCOVERY_PREFIX,
    UUID,
    features_payload,
    settings_payload,
    status_payload,
)


def collect_discovery(messages):
    found = {}
    for message in messages:
        if message.topic.startswith(f"{DISCOVERY_PREFIX}/"):
            found[message.topic] = json.loads(message.payload)
    return found


def warm_core(core, clock, *, units=1, max_temp=450):
    clock.set(1000)
    out = []
    out += core.handle_message(
        "$aws/rules/prod_cap_status",
        status_payload(system_status=6, units=units, grill=200, set=225),
    )
    out += core.handle_message(
        "$aws/rules/prod_cap_settings",
        settings_payload(units=units, fw_version="02.02.05", device_type_id=2104),
    )
    out += core.handle_message(
        "$aws/rules/prod_cap_features", features_payload(max_grill_temp=max_temp)
    )
    return collect_discovery(out)


def test_discovery_topics_unique_ids_and_json(core, clock):
    configs = warm_core(core, clock)
    assert len(configs) == 36

    unique_ids = set()
    pattern = re.compile(
        rf"^{DISCOVERY_PREFIX}/([^/]+)/lofire_{UUID}/([^/]+)/config$"
    )
    for topic, config in configs.items():
        match = pattern.match(topic)
        assert match, topic
        assert config["unique_id"] not in unique_ids
        unique_ids.add(config["unique_id"])
        assert config["unique_id"].startswith(f"lofire_{UUID}_")
        assert config["device"]["identifiers"] == [f"lofire_{UUID}"]
        assert config["device"]["name"] == "LoFIRE Grill"
        assert config["device"]["manufacturer"] == "Traeger (unofficial)"
        assert "2104" in config["device"]["model"]
        assert config["device"]["sw_version"] == "02.02.05"
        assert config["availability_mode"] == "all"
        availability_topics = {item["topic"] for item in config["availability"]}
        assert availability_topics == {
            f"{BASE_TOPIC}/{UUID}/availability",
            f"{BASE_TOPIC}/bridge/status",
        }
    assert len(unique_ids) == 36


def test_expected_components_and_keys(core, clock):
    configs = warm_core(core, clock)
    keys = {
        (topic.split("/")[1], topic.split("/")[3])
        for topic in configs
    }
    expected = {
        ("climate", "climate"),
        ("sensor", "probe"),
        ("sensor", "pellet_level"),
        ("sensor", "ambient"),
        ("sensor", "status"),
        ("sensor", "cook_timer"),
        ("sensor", "rssi"),
        ("sensor", "firmware"),
        ("sensor", "errors"),
        ("sensor", "fan_tach"),
        ("sensor", "auger"),
        ("sensor", "fan"),
        ("sensor", "hotrod"),
        ("sensor", "auger_current"),
        ("sensor", "hotrod_current"),
        ("sensor", "hotrod_resistance"),
        ("sensor", "hotrod_voltage"),
        ("binary_sensor", "probe_connected"),
        ("binary_sensor", "probe_alarm"),
        ("binary_sensor", "cold_weather"),
        ("binary_sensor", "hot_weather"),
        ("binary_sensor", "probe_fell_out"),
        ("sensor", "clean_countdown"),
        ("sensor", "grease_countdown"),
        ("sensor", "cook_cycles"),
        ("sensor", "runtime_hours"),
        ("sensor", "lifetime_errors"),
        ("binary_sensor", "clean_needed"),
        ("binary_sensor", "grease_needed"),
        ("number", "probe_target"),
        ("number", "timer_minutes"),
        ("switch", "keep_warm"),
        ("button", "shutdown"),
        ("button", "clear_timer"),
        ("button", "refresh"),
        ("event", "alert"),
    }
    assert keys == expected


def test_climate_discovery_topics_and_limits(core, clock):
    configs = warm_core(core, clock, max_temp=475)
    topic = f"{DISCOVERY_PREFIX}/climate/lofire_{UUID}/climate/config"
    climate = configs[topic]
    assert climate["name"] == "Grill"
    assert climate["modes"] == ["off", "heat"]
    assert climate["min_temp"] == 165
    assert climate["max_temp"] == 475
    assert climate["temp_step"] == 5
    assert climate["temperature_unit"] == "F"
    assert climate["current_temperature_topic"] == (
        f"{BASE_TOPIC}/{UUID}/climate/current_temperature/state"
    )
    assert climate["temperature_state_topic"] == (
        f"{BASE_TOPIC}/{UUID}/climate/temperature/state"
    )
    assert climate["temperature_command_topic"] == (
        f"{BASE_TOPIC}/{UUID}/climate/temperature/set"
    )
    assert climate["mode_state_topic"] == f"{BASE_TOPIC}/{UUID}/climate/mode/state"
    assert climate["mode_command_topic"] == f"{BASE_TOPIC}/{UUID}/climate/mode/set"
    assert climate["action_topic"] == f"{BASE_TOPIC}/{UUID}/climate/action/state"


def test_sensor_and_control_discovery_topics(core, clock):
    configs = warm_core(core, clock, max_temp=450)
    probe = configs[f"{DISCOVERY_PREFIX}/sensor/lofire_{UUID}/probe/config"]
    assert probe["state_topic"] == f"{BASE_TOPIC}/{UUID}/sensor/probe/state"
    assert probe["unit_of_measurement"] == "°F"
    assert probe["device_class"] == "temperature"

    fell_out = configs[
        f"{DISCOVERY_PREFIX}/binary_sensor/lofire_{UUID}/probe_fell_out/config"
    ]
    assert fell_out["name"] == "Probe may have fallen out"
    assert fell_out["state_topic"] == (
        f"{BASE_TOPIC}/{UUID}/binary_sensor/probe_fell_out/state"
    )

    probe_target = configs[
        f"{DISCOVERY_PREFIX}/number/lofire_{UUID}/probe_target/config"
    ]
    assert probe_target["min"] == 50
    assert probe_target["max"] == 250
    assert probe_target["step"] == 1
    assert probe_target["command_topic"] == f"{BASE_TOPIC}/{UUID}/number/probe_target/set"

    timer = configs[f"{DISCOVERY_PREFIX}/number/lofire_{UUID}/timer_minutes/config"]
    assert timer["min"] == 1
    assert timer["max"] == 1440
    assert timer["command_topic"] == f"{BASE_TOPIC}/{UUID}/number/timer_minutes/set"

    keep_warm = configs[f"{DISCOVERY_PREFIX}/switch/lofire_{UUID}/keep_warm/config"]
    assert keep_warm["payload_on"] == "18"
    assert keep_warm["payload_off"] == "19"
    assert keep_warm["state_topic"] == f"{BASE_TOPIC}/{UUID}/switch/keep_warm/state"

    for key, payload in (("shutdown", "17"), ("clear_timer", "13"), ("refresh", "90")):
        button = configs[f"{DISCOVERY_PREFIX}/button/lofire_{UUID}/{key}/config"]
        assert button["command_topic"] == f"{BASE_TOPIC}/{UUID}/button/{key}/set"
        assert button["payload_press"] == payload

    event = configs[f"{DISCOVERY_PREFIX}/event/lofire_{UUID}/alert/config"]
    assert event["state_topic"] == f"{BASE_TOPIC}/{UUID}/event/alert/state"
    assert event["value_template"] == "{{ value_json.event_type }}"
    assert event["event_types"] == [
        "grill_ready",
        "probe_target_reached",
        "timer_cleared",
    ]


def test_diagnostics_are_marked_diagnostic_and_have_units(core, clock):
    configs = warm_core(core, clock)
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
        sensor = configs[f"{DISCOVERY_PREFIX}/sensor/lofire_{UUID}/{key}/config"]
        assert sensor["entity_category"] == "diagnostic"
    assert configs[f"{DISCOVERY_PREFIX}/sensor/lofire_{UUID}/fan_tach/config"][
        "unit_of_measurement"
    ] == "rpm"
    assert configs[f"{DISCOVERY_PREFIX}/sensor/lofire_{UUID}/auger/config"][
        "unit_of_measurement"
    ] == "%"
    assert configs[f"{DISCOVERY_PREFIX}/sensor/lofire_{UUID}/hotrod_voltage/config"][
        "unit_of_measurement"
    ] == "V"


def test_celsius_grill_uses_celsius_units(core, clock):
    configs = warm_core(core, clock, units=0)
    climate = configs[f"{DISCOVERY_PREFIX}/climate/lofire_{UUID}/climate/config"]
    assert climate["temperature_unit"] == "C"
    probe = configs[f"{DISCOVERY_PREFIX}/sensor/lofire_{UUID}/probe/config"]
    assert probe["unit_of_measurement"] == "°C"


def test_unsupported_super_smoke_is_not_exposed(core, clock):
    configs = warm_core(core, clock)
    serialized = json.dumps(configs)
    assert "super_smoke" not in serialized
    assert "super smoke" not in serialized.lower()
    assert "ignite" not in serialized.lower()


def test_build_discovery_is_pure_over_state(core, clock):
    clock.set(1000)
    core.handle_message("$aws/rules/prod_cap_status", status_payload())
    entities = build_discovery(core.get_state(UUID), core.topics)
    again = build_discovery(core.get_state(UUID), core.topics)
    assert [entity.config for entity in entities] == [entity.config for entity in again]


def test_temperature_sensors_use_degree_units():
    """HA rejects device_class temperature sensors whose unit is a bare 'F'."""
    import json
    from lofire_bridge.discovery import build_discovery
    from lofire_bridge.state import GrillState
    from lofire_bridge.topics import Topics

    st = GrillState(uuid="AABBCCDDEEFF")
    for e in build_discovery(st, Topics("homeassistant", "lofire")):
        cfg = e.config if hasattr(e, "config") else e.payload
        cfg = cfg if isinstance(cfg, dict) else json.loads(cfg)
        if cfg.get("device_class") == "temperature" and "unit_of_measurement" in cfg:
            assert cfg["unit_of_measurement"] in ("°F", "°C"), cfg["name"]
