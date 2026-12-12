"""Topic construction shared by discovery and the MQTT service."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Topics:
    base_topic: str
    discovery_prefix: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "base_topic", self.base_topic.strip("/"))
        object.__setattr__(self, "discovery_prefix", self.discovery_prefix.strip("/"))

    @property
    def bridge_status_topic(self) -> str:
        return f"{self.base_topic}/bridge/status"

    def discovery_topic(self, component: str, uuid: str, key: str) -> str:
        return f"{self.discovery_prefix}/{component}/lofire_{uuid}/{key}/config"

    def state_topic(self, uuid: str, domain: str, key: str) -> str:
        return f"{self.base_topic}/{uuid}/{domain}/{key}/state"

    def command_topic(self, uuid: str, domain: str, key: str) -> str:
        return f"{self.base_topic}/{uuid}/{domain}/{key}/set"

    def availability_topic(self, uuid: str) -> str:
        return f"{self.base_topic}/{uuid}/availability"

    def run_cmd_topic(self, uuid: str) -> str:
        return f"prod/{uuid}/run_cmd"

    @property
    def command_subscription(self) -> str:
        return f"{self.base_topic}/+/+/+/set"
