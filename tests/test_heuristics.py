from __future__ import annotations

from tests.helpers import UUID, status_payload


def apply_status(core, clock, **fields):
    clock.set(clock.now)
    return core.handle_message("$aws/rules/prod_cap_status", status_payload(**fields))


def fell_out_messages(outgoing):
    return [
        message
        for message in outgoing
        if message.topic.endswith("/binary_sensor/probe_fell_out/state")
    ]


def test_fell_out_turns_on_after_configured_minutes(core, clock):
    clock.set(1000)
    apply_status(
        core, clock, system_status=5, grill=225, probe=180, probe_con=1
    )
    clock.set(1100)
    apply_status(core, clock, system_status=5, grill=225, probe=215, probe_con=1)
    state = core.get_state(UUID)
    assert state.fell_out is False

    clock.set(1279)
    assert fell_out_messages(core.tick()) == []
    assert core.get_state(UUID).fell_out is False

    clock.set(1280)
    messages = fell_out_messages(core.tick())
    assert len(messages) == 1
    assert messages[0].payload == "ON"
    assert core.get_state(UUID).fell_out is True


def test_fell_out_turns_off_when_probe_drops_away(core, clock):
    clock.set(1000)
    apply_status(core, clock, system_status=6, grill=250, probe=240, probe_con=1)
    clock.advance(180)
    core.tick()
    assert core.get_state(UUID).fell_out is True

    clock.advance(1)
    outgoing = apply_status(
        core, clock, system_status=6, grill=250, probe=120, probe_con=1
    )
    state = core.get_state(UUID)
    assert state.fell_out is False
    assert state.fell_out_started is None
    assert [m.payload for m in fell_out_messages(outgoing)] == ["OFF"]


def test_fell_out_turns_off_when_probe_is_unplugged(core, clock):
    clock.set(1000)
    apply_status(core, clock, system_status=5, grill=225, probe=220, probe_con=1)
    clock.advance(180)
    core.tick()
    assert core.get_state(UUID).fell_out is True

    clock.advance(1)
    apply_status(core, clock, system_status=5, grill=225, probe=0, probe_con=0)
    assert core.get_state(UUID).fell_out is False


def test_fell_out_only_applies_while_preheating_or_cooking(core, clock):
    for status in (2, 3, 4, 7, 8, 9, 99):
        clock.set(2000)
        apply_status(
            core,
            clock,
            system_status=status,
            grill=250,
            probe=240,
            probe_con=1,
        )
        clock.advance(180)
        core.tick()
        assert core.get_state(UUID).fell_out is False


def test_fell_out_requires_continuous_condition(core, clock):
    clock.set(1000)
    apply_status(core, clock, system_status=6, grill=225, probe=220, probe_con=1)
    clock.set(1120)
    apply_status(core, clock, system_status=6, grill=225, probe=120, probe_con=1)
    clock.set(1180)
    apply_status(core, clock, system_status=6, grill=225, probe=220, probe_con=1)
    clock.set(1359)
    core.tick()
    assert core.get_state(UUID).fell_out is False
    clock.set(1360)
    core.tick()
    assert core.get_state(UUID).fell_out is True


def test_fell_out_uses_delta_and_minutes_config(clock):
    from lofire_bridge.core import BridgeCore
    from tests.helpers import config

    core = BridgeCore(config(fell_out_delta_f=5, fell_out_minutes=1), clock=clock)
    clock.set(1000)
    apply_status(core, clock, system_status=6, grill=225, probe=220, probe_con=1)
    clock.set(1059)
    core.tick()
    assert core.get_state(UUID).fell_out is False
    clock.set(1060)
    core.tick()
    assert core.get_state(UUID).fell_out is True


def test_fell_out_not_triggered_when_grill_temperature_unavailable(core, clock):
    clock.set(1000)
    apply_status(
        core,
        clock,
        system_status=6,
        grill=707,
        errors=32,
        probe=700,
        probe_con=1,
    )
    clock.advance(180)
    core.tick()
    assert core.get_state(UUID).fell_out is False


def test_fell_out_interval_restarts_after_offline_gap(core, clock):
    clock.set(1000)
    apply_status(core, clock, system_status=6, grill=225, probe=220, probe_con=1)
    clock.set(1180)
    core.tick()
    assert core.get_state(UUID).fell_out is True

    clock.set(1181)
    core.handle_message(f"prod/{UUID}/lwt", b"{}")
    state = core.get_state(UUID)
    assert state.fell_out is False
    assert state.fell_out_started is None

    clock.set(1200)
    apply_status(core, clock, system_status=6, grill=225, probe=220, probe_con=1)
    clock.set(1300)
    core.tick()
    assert core.get_state(UUID).fell_out is False
    clock.set(1380)
    core.tick()
    assert core.get_state(UUID).fell_out is True
