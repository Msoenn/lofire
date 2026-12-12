from __future__ import annotations

from tests.helpers import BASE_TOPIC, UUID, load_fixture_messages, status_payload


def availability(outgoing):
    return [
        message
        for message in outgoing
        if message.topic == f"{BASE_TOPIC}/{UUID}/availability"
    ]


def poll_commands(outgoing):
    return [
        message
        for message in outgoing
        if message.broker == "grill"
        and message.topic == f"prod/{UUID}/run_cmd"
        and message.payload == "90"
    ]


def start(core, clock):
    clock.set(1000)
    core.handle_message("$aws/rules/prod_cap_status", status_payload(system_status=3))
    return core.get_state(UUID)


def test_bridge_status_topic_is_under_base_topic(core):
    assert core.topics.bridge_status_topic == f"{BASE_TOPIC}/bridge/status"
    assert core.topics.availability_topic(UUID) == f"{BASE_TOPIC}/{UUID}/availability"


def test_online_after_message_then_offline_after_threshold(core, clock):
    state = start(core, clock)
    assert state.is_online(1000, 180) is True

    clock.set(1179)
    assert availability(core.tick()) == []
    clock.set(1180)
    assert availability(core.tick()) == []
    assert core.get_state(UUID).is_online(1180, 180) is True

    clock.set(1181)
    offline = availability(core.tick())
    assert len(offline) == 1
    assert offline[0].payload == "offline"
    assert offline[0].retain is True


def test_lwt_marks_grill_offline_immediately(core, clock):
    start(core, clock)
    clock.set(1001)
    outgoing = core.handle_message(f"prod/{UUID}/lwt", b"{}\x00")
    messages = availability(outgoing)
    assert len(messages) == 1
    assert messages[0].payload == "offline"
    assert core.get_state(UUID).lwt is True
    assert core.get_state(UUID).is_online(1001, 180) is False


def test_new_message_after_lwt_brings_grill_online(core, clock):
    start(core, clock)
    core.handle_message(f"prod/{UUID}/lwt", b"{}")
    clock.set(1002)
    outgoing = core.handle_message(
        "$aws/rules/prod_cap_status", status_payload(system_status=3)
    )
    messages = availability(outgoing)
    assert len(messages) == 1
    assert messages[0].payload == "online"
    assert core.get_state(UUID).lwt is False


def test_polls_refresh_every_poll_seconds_while_online(core, clock):
    start(core, clock)
    clock.set(1059)
    assert poll_commands(core.tick()) == []
    clock.set(1060)
    assert len(poll_commands(core.tick())) == 1
    clock.set(1119)
    assert poll_commands(core.tick()) == []
    clock.set(1120)
    assert len(poll_commands(core.tick())) == 1


def test_no_polling_after_offline(core, clock):
    start(core, clock)
    clock.set(1181)
    core.tick()  # publishes offline
    clock.set(1300)
    assert poll_commands(core.tick()) == []


def test_tick_with_no_grills_is_harmless(core, clock):
    clock.set(1000)
    assert core.tick() == []


def test_availability_online_is_published_on_first_message(core, clock):
    clock.set(1000)
    outgoing = core.handle_message(
        "$aws/rules/prod_cap_status", status_payload(system_status=3)
    )
    messages = availability(outgoing)
    assert len(messages) == 1
    assert messages[0].payload == "online"
    assert messages[0].retain is True


def test_replay_does_not_leave_grill_offline(core, clock):
    for record in load_fixture_messages():
        clock.set(record.epoch)
        core.handle_message(record.topic, record.payload)
    state = core.get_state(UUID)
    assert state.lwt is False
    assert state.is_online(record.epoch, 180) is True


def test_bootstrap_republishes_discovery_and_availability(core, clock):
    start(core, clock)
    clock.set(1000)
    outgoing = core.bootstrap_messages()
    discovery = [m for m in outgoing if m.topic.startswith("homeassistant/")]
    assert len(discovery) == 36
    assert availability(outgoing)[0].payload == "online"
