# lofire-bridge reference

`lofire-bridge` subscribes to the dedicated grill broker and publishes Home
Assistant MQTT-discovery entities for one device per grill UUID. It never
talks to Traeger's cloud and does not include firmware. Setup is in
[guide step 6](../guide/06-run-the-broker.md); the entity list is in
[guide step 7](../guide/07-home-assistant.md#what-entities-appear).

The grill keeps speaking its normal MQTT protocol. The patch only changes where
it connects and which CA it trusts. The bridge subscribes to the grill's
`$aws/rules/prod_cap_*` topics, publishes Home Assistant discovery entities, and
sends commands on `prod/<UUID>/run_cmd`. Traeger's cloud is not in the path.
Full topic and payload documentation: [protocol.md](protocol.md).

## Running it directly

```sh
pip install .
GRILL_MQTT_HOST=127.0.0.1 HA_MQTT_HOST=127.0.0.1 lofire-bridge
```

## Environment variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `GRILL_MQTT_HOST` | `127.0.0.1` | Broker the grill connects to |
| `GRILL_MQTT_PORT` | `1883` | Grill broker port |
| `GRILL_MQTT_USER` / `GRILL_MQTT_PASS` | unset | Optional grill broker credentials |
| `HA_MQTT_HOST` | `127.0.0.1` | Home Assistant's MQTT broker |
| `HA_MQTT_PORT` | `1883` | HA broker port |
| `HA_MQTT_USER` / `HA_MQTT_PASS` | unset | Optional HA broker credentials |
| `DISCOVERY_PREFIX` | `homeassistant` | HA discovery prefix |
| `BASE_TOPIC` | `lofire` | Prefix for availability, state and command topics |
| `POLL_SECONDS` | `60` | How often to send `90` (report status) while online |
| `OFFLINE_AFTER_SECONDS` | `180` | Silence before the grill is considered offline |
| `LOG_LEVEL` | `INFO` | Python log level |
| `FELL_OUT_DELTA_F` | `15` | Probe-within-grill-temperature threshold |
| `FELL_OUT_MINUTES` | `3` | Continuous minutes before "Probe may have fallen out" |

## Topics and discovery

Discovery configs are retained under
`<DISCOVERY_PREFIX>/<component>/lofire_<uuid>/<key>/config`; states live under
`<BASE_TOPIC>/<uuid>/...`. All entities require both the grill availability
topic (`<BASE_TOPIC>/<uuid>/availability`) and the bridge status topic
(`<BASE_TOPIC>/bridge/status`) to be online.

## Commands

Commands are the bare `run_cmd` codes: `11,<temp>`, `14,<probe target>`,
`12,<seconds>` for timers, `17` shutdown, `18`/`19` keep warm on/off,
`13` clear timer and `90` refresh. Super smoke and ignite are not exposed;
ignition is only possible at the grill.
