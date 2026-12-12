"""Paho MQTT transport for :class:`lofire_bridge.core.BridgeCore`."""

from __future__ import annotations

import logging
import time
import os
import signal
import socket
import threading
from typing import Any

from paho.mqtt import client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from .config import Config
from .core import BROKER_GRILL, BridgeCore, OutgoingMessage
from .protocol import (
    ALERTS_RULE,
    CUSTOM_COOK_RULE,
    DIAG_RULE,
    FEATURES_RULE,
    SETTINGS_RULE,
    STATUS_RULE,
    USAGE_RULE,
)

log = logging.getLogger(__name__)

GRILL_SUBSCRIPTIONS = tuple(
    f"$aws/rules/{rule}"
    for rule in (
        STATUS_RULE,
        SETTINGS_RULE,
        FEATURES_RULE,
        ALERTS_RULE,
        DIAG_RULE,
        USAGE_RULE,
        CUSTOM_COOK_RULE,
    )
) + ("prod/+/lwt",)

TICK_SECONDS = 1.0


class BridgeService:
    def __init__(self, config: Config, *, core: BridgeCore | None = None) -> None:
        self.config = config
        self.core = core if core is not None else BridgeCore(config)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        suffix = f"{socket.gethostname()}-{os.getpid()}"
        self._grill_client = mqtt.Client(
            CallbackAPIVersion.VERSION2,
            client_id=f"lofire-bridge-grill-{suffix}",
        )
        self._ha_client = mqtt.Client(
            CallbackAPIVersion.VERSION2,
            client_id=f"lofire-bridge-ha-{suffix}",
        )
        self._configure_clients()

    def _configure_clients(self) -> None:
        grill = self._grill_client
        if self.config.grill_mqtt_user:
            grill.username_pw_set(
                self.config.grill_mqtt_user, self.config.grill_mqtt_pass
            )
        grill.on_connect = self._on_grill_connect
        grill.on_disconnect = self._on_grill_disconnect
        grill.on_message = self._on_message
        grill.reconnect_delay_set(min_delay=1, max_delay=60)

        ha = self._ha_client
        if self.config.ha_mqtt_user:
            ha.username_pw_set(self.config.ha_mqtt_user, self.config.ha_mqtt_pass)
        ha.on_connect = self._on_ha_connect
        ha.on_disconnect = self._on_ha_disconnect
        ha.on_message = self._on_message
        ha.reconnect_delay_set(min_delay=1, max_delay=60)
        ha.will_set(
            self.core.topics.bridge_status_topic,
            payload="offline",
            qos=1,
            retain=True,
        )

    # -- callbacks --------------------------------------------------------

    def _on_grill_connect(
        self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any, properties: Any
    ) -> None:
        if getattr(reason_code, "is_failure", False):
            log.error("Grill broker connection failed: %s", reason_code)
            return
        log.info(
            "Connected to grill broker %s:%s",
            self.config.grill_mqtt_host,
            self.config.grill_mqtt_port,
        )
        for topic in GRILL_SUBSCRIPTIONS:
            client.subscribe(topic, qos=1)
            log.debug("Subscribed to %s", topic)

    def _on_ha_connect(
        self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any, properties: Any
    ) -> None:
        if getattr(reason_code, "is_failure", False):
            log.error("Home Assistant broker connection failed: %s", reason_code)
            return
        log.info(
            "Connected to HA broker %s:%s",
            self.config.ha_mqtt_host,
            self.config.ha_mqtt_port,
        )
        client.publish(
            self.core.topics.bridge_status_topic,
            payload="online",
            qos=1,
            retain=True,
        )
        client.subscribe(self.core.topics.command_subscription, qos=1)
        with self._lock:
            messages = self.core.bootstrap_messages()
        self._publish(messages)

    def _on_grill_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        if not self._stop.is_set():
            log.warning("Grill broker disconnected: %s", reason_code)

    def _on_ha_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        if not self._stop.is_set():
            log.warning("HA broker disconnected: %s", reason_code)

    def _on_message(self, client: mqtt.Client, userdata: Any, message: mqtt.MQTTMessage) -> None:
        try:
            if (
                message.retain
                and message.topic.startswith(f"{self.core.topics.base_topic}/")
                and message.topic.endswith("/set")
            ):
                # Safety: a retained command (e.g. a stale "off" = shutdown) would
                # replay on every reconnect. Commands must be live, never retained.
                log.warning("Ignoring retained command on %s", message.topic)
                return
            with self._lock:
                outgoing = self.core.handle_message(message.topic, message.payload)
            self._publish(outgoing)
        except Exception:
            log.exception("Failed handling MQTT message on %s", message.topic)

    # -- publishing -------------------------------------------------------

    def _publish(self, messages: list[OutgoingMessage]) -> None:
        for message in messages:
            client = (
                self._grill_client
                if message.broker == BROKER_GRILL
                else self._ha_client
            )
            try:
                info = client.publish(
                    message.topic, message.payload, qos=1, retain=message.retain
                )
                if info.rc != mqtt.MQTT_ERR_SUCCESS:
                    log.warning(
                        "Failed to publish %s (rc=%s)", message.topic, info.rc
                    )
            except Exception:
                log.exception("Publish to %s failed", message.topic)

    # -- lifecycle --------------------------------------------------------

    def run(self) -> None:
        self._install_signal_handlers()
        log.info(
            "Starting lofire-bridge (grill %s:%s, HA %s:%s)",
            self.config.grill_mqtt_host,
            self.config.grill_mqtt_port,
            self.config.ha_mqtt_host,
            self.config.ha_mqtt_port,
        )
        try:
            self._grill_client.connect_async(
                self.config.grill_mqtt_host, self.config.grill_mqtt_port, keepalive=60
            )
            self._ha_client.connect_async(
                self.config.ha_mqtt_host, self.config.ha_mqtt_port, keepalive=60
            )
            self._grill_client.loop_start()
            self._ha_client.loop_start()
            self._last_online = 0.0
            while not self._stop.wait(TICK_SECONDS):
                try:
                    with self._lock:
                        messages = self.core.tick()
                    self._publish(messages)
                    # Re-assert "online": during a rolling update the OLD bridge's LWT/"offline"
                    # can land after the new bridge said "online" (hit 2026-12-11).
                    now = time.monotonic()
                    if self._ha_client.is_connected() and now - self._last_online >= 30:
                        self._last_online = now
                        self._ha_client.publish(
                            self.core.topics.bridge_status_topic, payload="online", qos=1, retain=True
                        )
                except Exception:
                    log.exception("Bridge tick failed")
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        self._stop.set()
        try:
            self._ha_client.publish(
                self.core.topics.bridge_status_topic,
                payload="offline",
                qos=1,
                retain=True,
            )
        except Exception:
            log.debug("Could not publish bridge offline status", exc_info=True)
        for client in (self._grill_client, self._ha_client):
            try:
                client.disconnect()
            except Exception:
                pass
            try:
                client.loop_stop()
            except Exception:
                pass

    def stop(self) -> None:
        self._stop.set()

    def _install_signal_handlers(self) -> None:
        try:
            signal.signal(signal.SIGTERM, lambda *_: self.stop())
            signal.signal(signal.SIGINT, lambda *_: self.stop())
        except ValueError:
            # Not the main thread (for example under a test harness).
            pass

