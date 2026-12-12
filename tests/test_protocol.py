from __future__ import annotations

import json

from lofire_bridge import protocol
from tests.helpers import (
    UUID,
    alert_payload,
    diag_payload,
    diagnostic,
    features_payload,
    load_fixture_messages,
    settings_payload,
    status_payload,
)


def test_status_parsed_from_fixture_message():
    message = next(
        record for record in load_fixture_messages() if record.topic.endswith("prod_cap_status")
    )
    obj = protocol.parse_status(message.payload)
    assert obj is not None
    assert obj["uuid"] == UUID
    assert obj["status"]["system_status"] == 3
    assert obj["status"]["pellet_level"] == 25


def test_settings_and_features_parsed():
    settings = protocol.parse_settings(settings_payload(rssi=-61))
    assert settings is not None
    assert settings["settings"]["rssi"] == -61
    assert settings["settings"]["device_type_id"] == 2104

    features = protocol.parse_features(features_payload(max_grill_temp=450))
    assert features is not None
    assert features["limits"]["max_grill_temp"] == 450


def test_alert_parsed_with_trailing_nul():
    obj = protocol.parse_alert(alert_payload(23) + b"\x00")
    assert obj is not None
    assert obj["alert"]["alert_id"] == 23


def test_diag_batch_parses_multiple_objects_with_nul_and_whitespace():
    payload = diag_payload(
        diagnostic(time=1, fan_tach=1200.0),
        diagnostic(time=2, fan_tach=2400.0),
        diagnostic(time=3, fan_tach=3600.0),
        separator=b"\x00 \n\t\x00",
    )
    records = protocol.parse_diag_batch(payload)
    assert len(records) == 3
    assert [record["diagnostics"]["time"] for record in records] == [1, 2, 3]
    assert records[2]["diagnostics"]["fan_tach"] == 3600.0


def test_diag_batch_resynchronises_after_garbage():
    good = diag_payload(diagnostic(time=9))
    records = protocol.parse_diag_batch(b"not json at all \x00" + good)
    assert len(records) == 1
    assert records[0]["diagnostics"]["time"] == 9


def test_diag_batch_ignores_fragments_without_diagnostics():
    payload = json.dumps({"uuid": UUID, "other": 1}).encode() + diag_payload(
        diagnostic(time=5)
    )
    records = protocol.parse_diag_batch(payload)
    assert len(records) == 1
    assert records[0]["diagnostics"]["time"] == 5


def test_malformed_payloads_return_none_or_empty():
    for bad in (b"", b"not json", b"[]", b"null", b"{", b"\x00\x00"):
        assert protocol.parse_status(bad) is None
        assert protocol.parse_json_object(bad) is None
    assert protocol.parse_diag_batch(b"") == []
    assert protocol.parse_diag_batch(b"garbage") == []
    assert protocol.parse_status(b'{"status": {}}') is None
    assert protocol.parse_status(b'{"uuid": "x"}') is None
    assert protocol.parse_status(b'{"uuid": "x", "status": []}') is None


def test_diag_empty_object_is_ignored():
    record = protocol.parse_diag_batch(b'\x00 {"uuid":"x","diagnostics":{}}\x00')
    assert record and record[0]["diagnostics"] == {}
