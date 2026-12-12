from __future__ import annotations

import logging

from tests.helpers import UUID, features_payload


def send(core, domain, key, payload):
    return core.handle_message(f"lofire/{UUID}/{domain}/{key}/set", payload)


def commands(out):
    return [
        message
        for message in out
        if message.broker == "grill" and message.topic == f"prod/{UUID}/run_cmd"
    ]


def one_command(core, domain, key, payload):
    out = send(core, domain, key, payload)
    assert len(out) == 1
    assert out[0].broker == "grill"
    assert out[0].topic == f"prod/{UUID}/run_cmd"
    assert out[0].retain is False
    return out[0].payload


def test_climate_temperature_mapping_and_clamping(core):
    assert one_command(core, "climate", "temperature", b"225") == "11,225"
    assert one_command(core, "climate", "temperature", b"100") == "11,165"
    assert one_command(core, "climate", "temperature", b"900") == "11,500"
    assert one_command(core, "climate", "temperature", b"225.6") == "11,226"
    assert send(core, "climate", "temperature", b"hot") == []


def test_climate_temperature_uses_discovered_limit(core):
    core.handle_message("$aws/rules/prod_cap_features", features_payload(max_grill_temp=450))
    assert one_command(core, "climate", "temperature", b"900") == "11,450"
    assert one_command(core, "climate", "temperature", b"440") == "11,440"


def test_climate_mode_off_sends_shutdown(core):
    assert one_command(core, "climate", "mode", b"off") == "17"


def test_climate_mode_heat_is_ignored_with_warning(core, caplog):
    with caplog.at_level(logging.WARNING):
        assert core.handle_message(f"lofire/{UUID}/climate/mode/set", b"heat") == []
    assert "ignition is only possible at the grill" in caplog.text
    assert core.handle_message(f"lofire/{UUID}/climate/mode/set", b"dry") == []


def test_probe_target_mapping_and_clamping(core):
    assert one_command(core, "number", "probe_target", b"150") == "14,150"
    assert one_command(core, "number", "probe_target", b"40") == "14,50"
    assert one_command(core, "number", "probe_target", b"999") == "14,250"
    assert send(core, "number", "probe_target", b"") == []


def test_timer_mapping_zero_pads_seconds(core):
    assert one_command(core, "number", "timer_minutes", b"5") == "12,00300"
    assert one_command(core, "number", "timer_minutes", b"1") == "12,00060"
    assert one_command(core, "number", "timer_minutes", b"0") == "12,00060"
    assert one_command(core, "number", "timer_minutes", b"1440") == "12,86400"
    assert one_command(core, "number", "timer_minutes", b"9999") == "12,86400"
    assert send(core, "number", "timer_minutes", b"soon") == []


def test_keep_warm_mapping(core):
    assert one_command(core, "switch", "keep_warm", b"ON") == "18"
    assert one_command(core, "switch", "keep_warm", b"off") == "19"
    assert send(core, "switch", "keep_warm", b"maybe") == []


def test_button_mapping(core):
    assert one_command(core, "button", "shutdown", b"PRESS") == "17"
    assert one_command(core, "button", "clear_timer", b"") == "13"
    assert one_command(core, "button", "refresh", b"") == "90"
    assert send(core, "button", "super_smoke", b"") == []


def test_unknown_command_topic_is_ignored(core):
    assert core.handle_message(f"lofire/{UUID}/sensor/status/set", b"x") == []
    assert core.handle_message(f"lofire/{UUID}/button/nope/set", b"x") == []
    assert core.handle_message("lofire/not-enough/set", b"x") == []


def test_all_command_entities_have_distinct_command_topics(core, clock):
    clock.set(1000)
    out = core.handle_message("$aws/rules/prod_cap_status", b'{"uuid":"%s","status":{}}' % UUID.encode())
    from lofire_bridge.discovery import build_discovery

    entities = build_discovery(core.get_state(UUID), core.topics)
    command_topics = [
        entity.config[field]
        for entity in entities
        for field in ("command_topic", "temperature_command_topic", "mode_command_topic")
        if field in entity.config
    ]
    assert len(command_topics) == len(set(command_topics))
    assert core.topics.command_topic(UUID, "climate", "temperature") in command_topics
    assert core.topics.command_topic(UUID, "climate", "mode") in command_topics
    assert core.topics.command_topic(UUID, "number", "probe_target") in command_topics
    assert core.topics.command_topic(UUID, "number", "timer_minutes") in command_topics
    assert core.topics.command_topic(UUID, "switch", "keep_warm") in command_topics
    for key in ("shutdown", "clear_timer", "refresh"):
        assert core.topics.command_topic(UUID, "button", key) in command_topics
    assert out
