from __future__ import annotations

import pytest

from lofire_bridge.state import (
    GrillState,
    alert_name,
    optional_int,
    system_status_name,
)
from tests.helpers import UUID, diag_payload, diagnostic, status_payload


def apply(core, clock, now=1000, **fields):
    clock.set(now)
    return core.handle_message("$aws/rules/prod_cap_status", status_payload(**fields))


def value_of(outgoing, suffix):
    matches = [message for message in outgoing if message.topic.endswith(suffix)]
    assert len(matches) == 1
    return matches[0].payload


@pytest.mark.parametrize(
    ("system_status", "mode", "action", "text"),
    [
        (2, "off", "off", "sleeping"),
        (3, "off", "off", "idle"),
        (4, "heat", "preheating", "igniting"),
        (5, "heat", "preheating", "preheating"),
        (6, "heat", "heating", "cooking"),
        (7, "heat", "heating", "custom_cook"),
        (8, "off", "fan", "cooling_down"),
        (9, "off", "off", "shutdown"),
        (99, "off", "off", "offline"),
        (42, "off", "off", "unknown_42"),
    ],
)
def test_climate_mode_action_and_status_text(core, clock, system_status, mode, action, text):
    outgoing = apply(core, clock, system_status=system_status, grill=200, set=225)
    state = core.get_state(UUID)
    assert state.climate_mode == mode
    assert state.climate_action == action
    assert state.status_text == text
    assert value_of(outgoing, "/climate/mode/state") == mode
    assert value_of(outgoing, "/climate/action/state") == action
    assert value_of(outgoing, "/sensor/status/state") == text


def test_climate_state_topics_use_grill_and_set(core, clock):
    outgoing = apply(core, clock, system_status=6, grill=203, set=225)
    assert value_of(outgoing, "/climate/current_temperature/state") == "203"
    assert value_of(outgoing, "/climate/temperature/state") == "225"


def test_timer_remaining_counts_down_with_injected_clock(core, clock):
    outgoing = apply(
        core, clock, system_status=6, cook_timer_start=1000, cook_timer_end=1150
    )
    state = core.get_state(UUID)
    assert state.timer_remaining(1000) == 150
    assert state.timer_minutes_remaining(1000) == 3
    assert value_of(outgoing, "/sensor/cook_timer/state") == "150"
    assert value_of(outgoing, "/number/timer_minutes/state") == "3"

    clock.set(1061)
    ticked = core.tick()
    assert value_of(ticked, "/sensor/cook_timer/state") == "89"
    assert value_of(ticked, "/number/timer_minutes/state") == "2"

    clock.set(1150)
    ticked = core.tick()
    assert value_of(ticked, "/sensor/cook_timer/state") == "0"


def test_timer_without_end_is_zero(core, clock):
    outgoing = apply(core, clock, system_status=6, cook_timer_end=0)
    assert value_of(outgoing, "/sensor/cook_timer/state") == "0"
    assert core.get_state(UUID).timer_remaining(99999) == 0


def test_binary_sensor_states_from_status(core, clock):
    outgoing = apply(
        core,
        clock,
        system_status=6,
        keepwarm=1,
        probe_con=1,
        probe=150,
        probe_alarm_fired=1,
    )
    assert value_of(outgoing, "/switch/keep_warm/state") == "ON"
    assert value_of(outgoing, "/binary_sensor/probe_connected/state") == "ON"
    assert value_of(outgoing, "/binary_sensor/probe_alarm/state") == "ON"
    assert value_of(outgoing, "/sensor/probe/state") == "150"


def test_cold_and_hot_weather_come_from_diagnostics(core, clock):
    clock.set(1000)
    outgoing = core.handle_message(
        "$aws/rules/prod_cap_diag",
        diag_payload(diagnostic(cold_weather=1, hot_weather=0)),
    )
    assert value_of(outgoing, "/binary_sensor/cold_weather/state") == "ON"
    assert value_of(outgoing, "/binary_sensor/hot_weather/state") == "OFF"


def test_state_helpers_handle_missing_and_unknown_values():
    assert system_status_name(6) == "cooking"
    assert system_status_name(123) == "unknown_123"
    assert alert_name(23) == "grill_ready"
    assert alert_name(123) == "alert_123"
    assert optional_int(None) is None
    assert optional_int("12") == 12
    assert optional_int("nope") is None
    state = GrillState(uuid=UUID)
    assert state.grill_temperature is None
    assert state.probe_temperature is None
    assert state.timer_remaining(1000) == 0
