from __future__ import annotations

from lofire_bridge.mqtt_service import GRILL_SUBSCRIPTIONS, BridgeService
from tests.helpers import UUID, config


def test_grill_subscriptions_cover_every_payload_topic():
    for rule in (
        "prod_cap_status",
        "prod_cap_settings",
        "prod_cap_features",
        "prod_cap_alerts",
        "prod_cap_diag",
        "prod_cap_usage",
        "prod_cap_customCook",
    ):
        assert f"$aws/rules/{rule}" in GRILL_SUBSCRIPTIONS
    assert "prod/+/lwt" in GRILL_SUBSCRIPTIONS


def test_service_builds_core_and_command_subscription():
    service = BridgeService(config())
    assert service.core.topics.command_subscription == "lofire/+/+/+/set"
    assert service.core.topics.run_cmd_topic(UUID) == f"prod/{UUID}/run_cmd"
    service.stop()


def test_retained_command_is_ignored():
    """A retained HA command (e.g. a stale 'off' = shutdown) must never be replayed."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from lofire_bridge.mqtt_service import BridgeService

    svc = BridgeService.__new__(BridgeService)
    svc.core = MagicMock()
    svc.core.topics.base_topic = "lofire"
    svc._lock = MagicMock()
    svc._publish = MagicMock()
    msg = SimpleNamespace(topic="lofire/AABBCCDDEEFF/climate/mode/set", payload=b"off", retain=True)
    svc._on_message(None, None, msg)
    svc.core.handle_message.assert_not_called()
    msg.retain = False
    svc._on_message(None, None, msg)
    svc.core.handle_message.assert_called_once()
