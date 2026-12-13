# Grill protocol

This document describes the local MQTT protocol used by a Traeger WiFIRE **D2**
controller after its broker URI and CA bundles have been repointed at your own
broker. It was verified on one **Pro 575, D2 controller, firmware 02.02.05,
ESP-IDF v3.1.3**. Firmware versions and models differ; treat this as a map, not
a contract.

The grill does **not** need Traeger's cloud or AWS IoT for any of this. The
`$aws/...` topic names are just strings the firmware publishes to; a local
broker accepts them like any other topic.

Placeholders used below: UUID `AABBCCDDEEFF`, hostname `grill.example.lan`.
Never publish a real UUID, MAC, SSID, key, certificate, or firmware dump.

Confidence labels:

* **verified** — observed on the tested grill.
* **inferred** — strongly suggested by timing or related fields, but not proven.
* **unverified** — reported by other projects, not confirmed here.

## Transport

* MQTT over TLS on port **8883**.
* TLS 1.2; the firmware sends **SNI** for the hostname in the patched URI.
* No username or password. The grill presents its original AWS IoT client
  certificate; the local broker does **not** need to verify it
  (`require_certificate false`).
* The broker certificate must chain to the CA embedded in the firmware and its
  SAN must match the hostname in the URI.
* The hostname must resolve on the LAN to the broker. The grill does not use
  mDNS here; plain DNS or a hosts entry on your resolver is required.

Because the TLS listener allows anonymous clients, run a **separate** Mosquitto
for the grill. Do not reuse the broker that holds your Home Assistant state.

## Topics

| Topic | Direction | Payload |
| --- | --- | --- |
| `prod/<UUID>/lwt` | grill → broker | MQTT last will; `{}` observed |
| `$aws/rules/prod_cap_status` | grill → broker | status JSON |
| `$aws/rules/prod_cap_settings` | grill → broker | settings JSON |
| `$aws/rules/prod_cap_features` | grill → broker | features + limits JSON |
| `$aws/rules/prod_cap_alerts` | grill → broker | alert JSON |
| `$aws/rules/prod_cap_diag` | grill → broker | batched diagnostics JSON |
| `$aws/rules/prod_cap_usage` | grill → broker | usage JSON, at end of cool-down |
| `$aws/rules/prod_cap_customCook` | grill → broker | custom-cook slots, one message per slot |
| `$aws/things/<UUID>/jobs/...` | grill → broker | AWS IoT Jobs / OTA channel |
| `prod/<UUID>/run_cmd` | bridge → grill | bare command string |

`$aws/things/<UUID>/jobs/...`: the grill polls this for firmware updates. It is
the OTA channel. **Never answer these messages and never forward them to
Traeger.** If nothing answers, the grill simply has no update to apply.

### Envelope

Most payloads are one JSON object:

```json
{"uuid": "AABBCCDDEEFF", "schema_version": "1.0", "<section>": { ... }}
```

`time` fields are Unix epoch seconds. The `uuid` is the grill's device identity
and is used in every topic that includes it.

## Commands

Publish a **bare string** to `prod/<UUID>/run_cmd`; no JSON, no quotes:

```text
11,225
```

| Payload | Effect | Confidence |
| --- | --- | --- |
| `90` | report status now | verified |
| `11,<F>` | set grill temperature, e.g. `11,225` | verified |
| `14,<F>` | set probe target, e.g. `14,165` | verified |
| `17` | shut down. From a cook: ~15 minute cool-down (status 8), then sleep. From idle (not lit): status 9, then 2 (sleeping, screen off) about 5 s later | verified |
| `18` | keep warm on; sets `set` to 165 | verified |
| `19` | keep warm off; restores the previous `set` | verified |
| `12,<seconds>` | start cook timer; five digits, e.g. `12,00300` | verified |
| `13` | clear cook timer | verified |
| `20` | super smoke on; silently ignored on models without it | verified ignored on Pro 575 |
| `21` | super smoke off | inferred counterpart of `20` |

There is **no remote ignite**. Ignition is only possible at the grill. The
commands have no acknowledgement; publish `90` afterwards and watch
`prod_cap_status` if you need confirmation.

## Status

Topic: `$aws/rules/prod_cap_status`. Sent on change (about once a minute while
cooking) and immediately after `90`.

```json
{
  "uuid": "AABBCCDDEEFF",
  "schema_version": "1.0",
  "status": {
    "time": 1700000000,
    "server_status": 0,
    "system_status": 3,
    "grill": 47,
    "set": 165,
    "units": 1,
    "smoke": 0,
    "keepwarm": 0,
    "probe_con": 0,
    "probe_alarm_fired": 0,
    "probe": 0,
    "probe_set": 0,
    "ambient": 71,
    "errors": 0,
    "pellet_level": 25,
    "cook_timer_start": 0,
    "cook_timer_end": 0,
    "cook_timer_complete": 0,
    "sys_timer_start": 0,
    "sys_timer_end": 0,
    "sys_timer_complete": 0,
    "cook_id": "",
    "in_custom": 0,
    "current_cycle": 0,
    "current_step": 0,
    "real_time": 0
  }
}
```

| Field | Meaning | Confidence |
| --- | --- | --- |
| `time` | epoch seconds | verified |
| `server_status` | 0/1 observed; meaning unknown | unverified |
| `system_status` | state machine value, see below | verified |
| `grill` | current grill temperature | verified |
| `set` | target grill temperature | verified |
| `units` | 0 = °C, 1 = °F | inferred |
| `smoke` | super smoke state | inferred |
| `keepwarm` | keep-warm state, 0/1 | verified |
| `probe_con` | probe connected, 0/1 | verified |
| `probe_alarm_fired` | probe alarm latched, 0/1 | verified |
| `probe` | probe temperature; only meaningful when `probe_con` is 1 | verified |
| `probe_set` | probe target; resets to 0 after the alarm fires | verified |
| `ambient` | probably controller-board temperature | inferred |
| `errors` | bit field; bit 32 = thermocouple disconnected | verified |
| `pellet_level` | percent in steps of 5 | verified |
| `cook_timer_start` / `_end` / `_complete` | cook timer, epoch-based | verified |
| `sys_timer_start` / `_end` / `_complete` | system timer; preheat is 600 s | verified |
| `cook_id` | cook identity string | verified |
| `in_custom`, `current_cycle`, `current_step` | custom-cook progress | verified |
| `real_time` | unknown | unverified |

When the thermocouple is disconnected the grill reports `"grill": 707` with
`errors` bit 32 set. That is a sentinel, not a temperature.

The probe alarm (`probe_alarm_fired`) is held until preheat finishes. The probe
target (`probe_set`) resets to 0 after it fires. There is **no** "probe fell
out" alert from the grill; the bridge computes that itself from probe vs grill
temperature and time.

### `system_status`

| Value | Meaning | Confidence |
| --- | --- | --- |
| 3 | idle | verified |
| 4 | igniting | verified |
| 5 | preheating (`sys_timer` = 600 s) | verified |
| 6 | cooking / at temperature | verified |
| 8 | cooling down after shutdown | verified |
| 2 | sleeping (screen off) | verified |
| 7 | custom cook | unverified |
| 9 | shutdown | verified |
| 99 | offline | unverified |

## Settings and features

Topic: `$aws/rules/prod_cap_settings`, sent at startup and on change.

```json
{
  "uuid": "AABBCCDDEEFF",
  "schema_version": "1.0",
  "settings": {
    "time": 1700000000,
    "ssid": "example-ssid",
    "rssi": -52,
    "speaker": 1,
    "language": 0,
    "units": 1,
    "fw_version": "02.02.05",
    "config_version": "04.017",
    "feature": 0,
    "fw_build_num": "20240719.125005",
    "device_type_id": 2104
  }
}
```

`ssid` and `rssi` are the grill's Wi-Fi connection. `device_type_id` identifies
the model family. `units` is 0 = °C, 1 = °F (inferred).

Topic: `$aws/rules/prod_cap_features`, sent at startup.

```json
{
  "uuid": "AABBCCDDEEFF",
  "schema_version": "1.0",
  "features": {
    "time": 1700000000,
    "pellet_sensor_enabled": 1,
    "pellet_sensor_connected": 1,
    "super_smoke_enabled": 0,
    "cold_smoke_enabled": 0,
    "grill_mode_enabled": 0,
    "open_loop_mode_enabled": 0
  },
  "limits": {"max_grill_temp": 500}
}
```

`super_smoke_enabled` is 0 on a Pro 575; that is why `20`/`21` are ignored.
`limits.max_grill_temp` is the highest settable temperature.

## Alerts

Topic: `$aws/rules/prod_cap_alerts`.

```json
{
  "uuid": "AABBCCDDEEFF",
  "schema_version": "1.0",
  "alert": {
    "alert_id": 23,
    "alert_type": 0,
    "alert_time": 1700000000,
    "alert_data": {}
  }
}
```

`alert_data` was empty in every observed alert.

| `alert_id` | `alert_type` | Meaning | Confidence |
| --- | --- | --- | --- |
| 23 | 0 | grill reached temperature | inferred from timing |
| 2 | 0 | probe target reached; arrives right after 23 | inferred from timing |
| 6 | 1 | cook timer was cleared | inferred from timing |

Other IDs exist. Treat unknown IDs as opaque and publish them for
diagnostics; do not guess safety-relevant meanings.

## Diagnostics

Topic: `$aws/rules/prod_cap_diag`. Payloads arrive **batched**: several JSON
objects concatenated, sometimes separated by NUL bytes. Split on `}`/`{` or use
a streaming JSON decoder; do not split on newlines.

```text
{"uuid":"AABBCCDDEEFF","schema_version":"1.0","diagnostics":{"time":1700000000,"auger":40,"fan":100,"hotrod":7,"pidout":0,"p":4.0,"i":750.0,"d":800.0,"lid_open":0,"hot_weather":0,"cold_weather":1,"flame_out_reignite":0,"auger_current":41.9,"hotrod_current":312.2,"auger_tach":0.0,"fan_tach":1200.0,"hotrod_resistance":5.5,"hotrod_voltage":1.7}}<NUL>{"uuid":"AABBCCDDEEFF","schema_version":"1.0","diagnostics":{"time":1700000002,"auger":40,"fan":25,"hotrod":78,...}}
```

| Field | Meaning | Confidence |
| --- | --- | --- |
| `auger`, `fan`, `hotrod` | duty cycle, percent | verified |
| `pidout`, `p`, `i`, `d` | PID controller terms | verified fields; semantics partly inferred |
| `lid_open` | lid-open flag | **unreliable** |
| `hot_weather`, `cold_weather` | weather-mode flags | verified 0/1 |
| `flame_out_reignite` | flame-out reignite flag | verified field |
| `auger_current` | auger current, A | verified |
| `hotrod_current` | hot rod current, A | verified |
| `auger_tach` | auger tachometer reading | verified field |
| `fan_tach` | fan tachometer, rpm (observed 1200–2640) | verified |
| `hotrod_resistance` | hot rod resistance, Ω | verified |
| `hotrod_voltage` | hot rod voltage, V | verified |

`lid_open` never changed with the lid open for about 30 seconds on the tested
grill. That grill has no lid switch; the field is probably a temperature-based
inference inside the controller and is not reliable. Do not build automations
on it.

## Usage

Topic: `$aws/rules/prod_cap_usage`, sent once at the end of a cool-down.

```json
{
  "uuid": "AABBCCDDEEFF",
  "schema_version": "1.0",
  "usage": {
    "time": 1700000000,
    "auger": 12345,
    "hotrod": 2345,
    "fan": 34567,
    "runtime": 456789,
    "cook_cycles": 42,
    "error_stats": {
      "overheat": 0,
      "lowtemp": 0,
      "bad_thermocouple": 0,
      "low_ambient": 0,
      "ignite_fail": 0,
      "fan_disco": 0,
      "ign_disco": 0,
      "auger_disco": 0,
      "auger_ovrcur": 0
    },
    "grill_clean_countdown": 3,
    "grease_trap_clean_countdown": 17
  }
}
```

The counter values above are illustrative. `runtime` is seconds; the bridge
divides it by 3600 for display. Units of `auger`, `hotrod`, and `fan` counters
were not verified. `cook_cycles` is the lifetime cook count. `error_stats`
counts lifetime error events by category.

`grill_clean_countdown` reaches 0 when the grill displays "Clean Grill".
`grease_trap_clean_countdown` has the same shape, but its meaning is **not
verified**.

## Custom cooks

Topic: `$aws/rules/prod_cap_customCook`, sent at startup as one message per
slot (slots 0–4 observed).

```json
{
  "uuid": "AABBCCDDEEFF",
  "schema_version": "1.0",
  "custom_cook": {
    "time": 1700000000,
    "cook_cycles": [
      {
        "slot_num": 0,
        "populated": 1,
        "cycle_name": "Example Cook",
        "num_steps": 1,
        "units": 1,
        "steps": [
          {
            "step_num": 1,
            "set_temp": 225,
            "smoke": 0,
            "keepwarm": 0,
            "use_timer": 0,
            "time_set": 0,
            "probe_set_temp": 165
          }
        ]
      }
    ]
  }
}
```

A slot with `"populated": 0` carries no name or steps. The bridge does not use
this topic for entities; it is documented because it appears on startup.

## Last will

Topic: `prod/<UUID>/lwt`. The grill registers this as its MQTT last will:

```text
prod/AABBCCDDEEFF/lwt   {}
```

The local broker publishes it when the grill's
connection drops, which is a useful offline signal. Whether it is retained
depends on the will flags the firmware sets; the bridge treats a message here
as "grill offline" regardless.

## AWS IoT Jobs / OTA

Topic family: `$aws/things/<UUID>/jobs/...`. The grill polls this AWS IoT Jobs
channel for firmware updates. An observed request:

```text
$aws/things/AABBCCDDEEFF/jobs/$next/get   { }
```

With a local broker there is no job service, so the correct behavior is to
ignore these messages.
Never publish a job response, never forward the topic to AWS, and never proxy
the grill to Traeger's cloud.

## Minimum broker behavior

For the bridge to work, the broker must:

* accept TLS MQTT on 8883 with the server certificate and key generated for the
  grill's hostname,
* allow anonymous publish/subscribe on that listener (the grill sends no
  credentials and its client certificate is not verified),
* allow topic names beginning with `$aws/` (these are ordinary topics, not
  `$SYS`),
* allow the bridge to subscribe to the seven `$aws/rules/prod_cap_*` topics and
  `prod/+/lwt`, and publish to `prod/<UUID>/run_cmd`.

The reference deployment uses a dedicated Eclipse Mosquitto with two listeners:
TLS 8883 for the grill and plaintext 1883, unpublished, for the bridge.
