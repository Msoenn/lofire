"""Parsing of the grill's raw MQTT payloads.

The payloads are untrusted: every function here returns ``None`` or an empty
list for malformed input and never raises for bad JSON.
"""

from __future__ import annotations

import json
import logging
from typing import Any

log = logging.getLogger(__name__)

STATUS_RULE = "prod_cap_status"
SETTINGS_RULE = "prod_cap_settings"
FEATURES_RULE = "prod_cap_features"
ALERTS_RULE = "prod_cap_alerts"
DIAG_RULE = "prod_cap_diag"
USAGE_RULE = "prod_cap_usage"
CUSTOM_COOK_RULE = "prod_cap_customCook"

_JSON_WHITESPACE = " \t\r\n\ufeff"


def decode_payload(payload: bytes | bytearray | memoryview | str | None) -> str:
    """Decode a payload as text, replacing undecodable bytes.

    The grill terminates at least its LWT payload with a NUL byte, and diag
    batches may contain NUL separators.  Callers decide whether NULs matter.
    """
    if payload is None:
        return ""
    if isinstance(payload, str):
        return payload
    return bytes(payload).decode("utf-8", errors="replace")


def _clean(payload: bytes | bytearray | memoryview | str | None) -> str:
    return decode_payload(payload).strip(_JSON_WHITESPACE + "\x00")


def parse_json_object(payload: bytes | bytearray | memoryview | str | None) -> dict[str, Any] | None:
    """Parse exactly one JSON object, ignoring surrounding whitespace/NULs."""
    text = _clean(payload)
    if not text:
        return None
    try:
        value = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        log.debug("Ignoring malformed payload (%s): %.200r", exc, text)
        return None
    if not isinstance(value, dict):
        log.debug("Ignoring non-object payload: %.200r", text)
        return None
    return value


def _validated(
    payload: bytes | bytearray | memoryview | str | None, field: str
) -> dict[str, Any] | None:
    obj = parse_json_object(payload)
    if obj is None:
        return None
    uuid = obj.get("uuid")
    value = obj.get(field)
    if not isinstance(uuid, str) or not uuid:
        log.warning("Ignoring %s payload without a uuid", field)
        return None
    if not isinstance(value, dict):
        log.warning("Ignoring %s payload without a %r object", field, field)
        return None
    return obj


def parse_status(payload: bytes | bytearray | memoryview | str | None) -> dict[str, Any] | None:
    return _validated(payload, "status")


def parse_settings(payload: bytes | bytearray | memoryview | str | None) -> dict[str, Any] | None:
    return _validated(payload, "settings")


def parse_features(payload: bytes | bytearray | memoryview | str | None) -> dict[str, Any] | None:
    return _validated(payload, "features")


def parse_alert(payload: bytes | bytearray | memoryview | str | None) -> dict[str, Any] | None:
    return _validated(payload, "alert")


def parse_diag_batch(
    payload: bytes | bytearray | memoryview | str | None,
) -> list[dict[str, Any]]:
    """Decode every JSON object in a batched diagnostics payload.

    Objects can be concatenated directly or separated by NUL bytes and/or
    whitespace.  A malformed object is logged and skipped by resynchronising on
    the next ``{``; parsing never raises.
    """
    text = decode_payload(payload)
    decoder = json.JSONDecoder()
    objects: list[dict[str, Any]] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in _JSON_WHITESPACE or char == "\x00":
            index += 1
            continue
        try:
            value, end = decoder.raw_decode(text, index)
        except json.JSONDecodeError as exc:
            next_brace = text.find("{", index + 1)
            log.warning("Skipping malformed diagnostics fragment at %d (%s)", index, exc)
            if next_brace < 0:
                break
            index = next_brace
            continue
        index = end
        if not isinstance(value, dict):
            log.debug("Ignoring non-object diagnostics fragment")
            continue
        uuid = value.get("uuid")
        diagnostics = value.get("diagnostics")
        if not isinstance(uuid, str) or not uuid or not isinstance(diagnostics, dict):
            log.debug("Ignoring diagnostics fragment without uuid/diagnostics")
            continue
        objects.append(value)
    return objects


def parse_usage(payload: bytes | bytearray | memoryview | str | None) -> dict[str, Any] | None:
    obj = parse_json_object(payload)
    if obj is None:
        return None
    if not isinstance(obj.get("uuid"), str):
        return None
    return obj


def parse_custom_cook(
    payload: bytes | bytearray | memoryview | str | None,
) -> dict[str, Any] | None:
    return parse_usage(payload)
