from __future__ import annotations

import json

from lofire_bridge import protocol
from tests.helpers import (
    UUID,
    alert_payload,
    diag_payload,
    diagnostic,
    load_fixture_messages,
    status_payload,
)


def replay(core, clock, records, *, capture=None):
    messages = []
    for record in records:
        clock.set(record.epoch)
        outgoing = core.handle_message(record.topic, record.payload)
        messages.extend(outgoing)
        if capture is not None:
            capture(record, outgoing)
    return messages


def state_messages(outgoing, key):
    return [
        message
        for message in outgoing
        if message.topic.endswith(f"/{key}/state")
    ]


def test_fixture_status_transitions_are_3_4_5_6_8(core, clock):
    transitions: list[int] = []
    last = None
    for record in load_fixture_messages():
        clock.set(record.epoch)
        core.handle_message(record.topic, record.payload)
        if record.topic.endswith("prod_cap_status"):
            status = core.get_state(UUID).system_status
            if status != last:
                transitions.append(status)
                last = status
    assert transitions == [3, 4, 5, 6, 8]


def test_fixture_pellet_level_and_probe_are_parsed(core, clock):
    replay(core, clock, load_fixture_messages())
    state = core.get_state(UUID)
    assert state.pellet_level == 90
    assert state.probe_connected is True
    assert state.probe_temperature == 182
    assert state.diagnostics["fan_tach"] == 3360.0


def test_probe_is_none_when_unplugged_while_cooking(core, clock):
    found = False
    for record in load_fixture_messages():
        clock.set(record.epoch)
        outgoing = core.handle_message(record.topic, record.payload)
        if not record.topic.endswith("prod_cap_status"):
            continue
        state = core.get_state(UUID)
        if state.system_status == 6 and not state.probe_connected:
            found = True
            assert state.probe_temperature is None
            probe_messages = state_messages(outgoing, "probe")
            assert probe_messages
            assert probe_messages[0].payload == "unknown"
    assert found


def test_thermocouple_fault_reports_grill_temperature_unavailable(core, clock):
    clock.set(1000)
    outgoing = core.handle_message(
        "$aws/rules/prod_cap_status",
        status_payload(system_status=6, grill=707, errors=32, probe_con=1, probe=150),
    )
    state = core.get_state(UUID)
    assert state.grill_temperature is None
    assert state.errors == 32
    current = [
        message
        for message in outgoing
        if message.topic.endswith("/climate/current_temperature/state")
    ]
    assert current and current[0].payload == "unknown"


def test_thermocouple_sentinel_without_error_bit_is_a_temperature(core, clock):
    clock.set(1000)
    core.handle_message(
        "$aws/rules/prod_cap_status",
        status_payload(system_status=6, grill=707, errors=0),
    )
    assert core.get_state(UUID).grill_temperature == 707


def test_diag_batch_yields_multiple_records_and_uses_latest(core, clock):
    record = next(
        record for record in load_fixture_messages() if record.topic.endswith("prod_cap_diag")
    )
    parsed = protocol.parse_diag_batch(record.payload)
    assert len(parsed) >= 2
    last = parsed[-1]
    clock.set(record.epoch)
    core.handle_message(record.topic, record.payload)
    state = core.get_state(UUID)
    assert state.diagnostics["time"] == last["diagnostics"]["time"]
    assert state.diagnostic("fan_tach") == last["diagnostics"]["fan_tach"]
    assert state.diagnostic("auger_current") == last["diagnostics"]["auger_current"]
    assert parsed[0]["diagnostics"]["time"] != last["diagnostics"]["time"]


def test_synthetic_diag_batch_with_nuls(core, clock):
    clock.set(1000)
    payload = diag_payload(
        diagnostic(time=1, fan=10), diagnostic(time=2, fan=20), separator=b"\x00"
    )
    core.handle_message("$aws/rules/prod_cap_diag", payload)
    state = core.get_state(UUID)
    assert state.diagnostic("fan") == 20
    assert state.diagnostics["time"] == 2


def test_alerts_23_2_6_map_to_event_names(core, clock):
    events = []
    for record in load_fixture_messages():
        clock.set(record.epoch)
        outgoing = core.handle_message(record.topic, record.payload)
        if record.topic.endswith("prod_cap_alerts"):
            event_messages = [
                message for message in outgoing if message.topic.endswith("/event/alert/state")
            ]
            assert len(event_messages) == 1
            events.append(json.loads(event_messages[0].payload))
    assert [event["event_type"] for event in events] == [
        "grill_ready",
        "probe_target_reached",
        "timer_cleared",
    ]
    assert events[0]["alert_id"] == 23 and events[0]["alert_type"] == 0
    assert events[1]["alert_id"] == 2 and events[1]["alert_type"] == 0
    assert events[2]["alert_id"] == 6 and events[2]["alert_type"] == 1


def test_unknown_alert_uses_alert_id_name(core, clock):
    clock.set(1000)
    outgoing = core.handle_message("$aws/rules/prod_cap_alerts", alert_payload(999, alert_type=4))
    event = [
        message for message in outgoing if message.topic.endswith("/event/alert/state")
    ][0]
    payload = json.loads(event.payload)
    assert payload == {
        "event_type": "alert_999",
        "alert_id": 999,
        "alert_type": 4,
    }


def test_settings_and_features_update_state(core, clock):
    record = next(
        record
        for record in load_fixture_messages()
        if record.topic.endswith("prod_cap_settings")
    )
    clock.set(record.epoch)
    core.handle_message(record.topic, record.payload)
    state = core.get_state(UUID)
    assert state.rssi == -52
    assert state.firmware_version == "02.02.05"
    assert state.model == "WiFIRE D2 (device type 2104)"


def test_usage_and_custom_cook_are_stored(core, clock):
    clock.set(1000)
    core.handle_message("$aws/rules/prod_cap_status", status_payload(system_status=3))
    usage = b'{"uuid":"%s","usage":{"time":1,"cook_time":60}}' % UUID.encode()
    core.handle_message("$aws/rules/prod_cap_usage", usage)
    assert core.get_state(UUID).usage is not None

    custom_cook = (
        b'{"uuid":"%s","custom_cook":{"time":2,"cook_cycles":[]}}' % UUID.encode()
    )
    outgoing = core.handle_message("$aws/rules/prod_cap_customCook", custom_cook)
    assert outgoing == []
    assert core.get_state(UUID).custom_cook is not None


def test_malformed_messages_do_not_crash_and_later_messages_work(core, clock):
    clock.set(1000)
    for payload in (b"", b"{", b"[1,2]", b"\x00\x00", b"not json"):
        assert core.handle_message("$aws/rules/prod_cap_status", payload) == []
        assert core.handle_message("$aws/rules/prod_cap_diag", payload) == []
        assert core.handle_message("$aws/rules/prod_cap_alerts", payload) == []
    outgoing = core.handle_message(
        "$aws/rules/prod_cap_status", status_payload(system_status=3)
    )
    assert core.get_state(UUID).status_text == "idle"
    assert outgoing
