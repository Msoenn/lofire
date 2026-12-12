from __future__ import annotations

import pytest

from lofire_bridge.config import Config


def test_defaults_from_empty_environment():
    config = Config.from_env({})
    assert config.grill_mqtt_host == "127.0.0.1"
    assert config.grill_mqtt_port == 1883
    assert config.ha_mqtt_host == "127.0.0.1"
    assert config.ha_mqtt_port == 1883
    assert config.grill_mqtt_user is None
    assert config.grill_mqtt_pass is None
    assert config.discovery_prefix == "homeassistant"
    assert config.base_topic == "lofire"
    assert config.poll_seconds == 60
    assert config.offline_after_seconds == 180
    assert config.log_level == "INFO"
    assert config.fell_out_delta_f == 15
    assert config.fell_out_minutes == 3


def test_environment_overrides_and_credentials():
    config = Config.from_env(
        {
            "GRILL_MQTT_HOST": "10.0.0.5",
            "GRILL_MQTT_PORT": "1884",
            "GRILL_MQTT_USER": "grill",
            "GRILL_MQTT_PASS": "secret",
            "HA_MQTT_HOST": "10.0.0.6",
            "HA_MQTT_PORT": "1885",
            "HA_MQTT_USER": "ha",
            "HA_MQTT_PASS": "hasecret",
            "DISCOVERY_PREFIX": "/ha/",
            "BASE_TOPIC": "/bbq/",
            "POLL_SECONDS": "30",
            "OFFLINE_AFTER_SECONDS": "90",
            "LOG_LEVEL": "debug",
            "FELL_OUT_DELTA_F": "10.5",
            "FELL_OUT_MINUTES": "2",
        }
    )
    assert config.grill_mqtt_host == "10.0.0.5"
    assert config.grill_mqtt_port == 1884
    assert config.grill_mqtt_user == "grill"
    assert config.grill_mqtt_pass == "secret"
    assert config.ha_mqtt_user == "ha"
    assert config.ha_mqtt_pass == "hasecret"
    assert config.discovery_prefix == "ha"
    assert config.base_topic == "bbq"
    assert config.poll_seconds == 30
    assert config.offline_after_seconds == 90
    assert config.log_level == "DEBUG"
    assert config.fell_out_delta_f == 10.5
    assert config.fell_out_minutes == 2


@pytest.mark.parametrize(
    "environ",
    [
        {"GRILL_MQTT_PORT": "not-a-port"},
        {"GRILL_MQTT_PORT": "0"},
        {"HA_MQTT_PORT": "70000"},
        {"POLL_SECONDS": "0"},
        {"OFFLINE_AFTER_SECONDS": "0"},
        {"FELL_OUT_MINUTES": "-1"},
        {"FELL_OUT_DELTA_F": "-1"},
        {"DISCOVERY_PREFIX": " / "},
    ],
)
def test_invalid_configuration_rejected(environ):
    with pytest.raises(ValueError):
        Config.from_env(environ)


def test_empty_optional_credentials_are_none():
    config = Config.from_env({"GRILL_MQTT_USER": "", "GRILL_MQTT_PASS": ""})
    assert config.grill_mqtt_user is None
    assert config.grill_mqtt_pass is None
