"""Usage report (end of cook): clean reminders and lifetime stats. Payload shape recorded 2026-12-11."""

USAGE = (
    '{"uuid": "AABBCCDDEEFF", "schema_version": "1.0", "usage": {"time": 1797031793, "auger": 709347,'
    '"hotrod": 132836,"fan": 779391,"runtime": 780533,"cook_cycles": 30,"error_stats": {"overheat" : 1,'
    '"lowtemp" : 2,"bad_thermocouple" : 4,"low_ambient" : 0,"ignite_fail" : 0,"fan_disco" : 0,"ign_disco" : 0,'
    '"auger_disco" : 0,"auger_ovrcur" : 0}, "grill_clean_countdown": 0, "grease_trap_clean_countdown": 3}}'
)


def _states(msgs):
    return {m.topic: m.payload for m in msgs}


def test_usage_publishes_clean_reminders_and_stats(core):
    out = _states(core.handle_message("$aws/rules/prod_cap_usage", USAGE))
    base = "lofire/AABBCCDDEEFF"
    assert out[f"{base}/sensor/clean_countdown/state"] == "0"
    assert out[f"{base}/binary_sensor/clean_needed/state"] == "ON"
    assert out[f"{base}/sensor/grease_countdown/state"] == "3"
    assert out[f"{base}/binary_sensor/grease_needed/state"] == "OFF"
    assert out[f"{base}/sensor/cook_cycles/state"] == "30"
    assert out[f"{base}/sensor/runtime_hours/state"] == "216.8"
    assert out[f"{base}/sensor/lifetime_errors/state"] == "7"
