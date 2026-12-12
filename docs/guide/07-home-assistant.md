# Step 7: Home Assistant

**What this step does:** shows the grill in Home Assistant and adds a starting
dashboard.
**Time:** about 10 minutes.
**You need:** the broker and bridge running from
[step 6](06-run-the-broker.md), and Home Assistant with the MQTT integration.

## Add the grill

Make sure Home Assistant's MQTT integration points at your HA broker (the same
one you set as `HA_MQTT_HOST`). The bridge publishes discovery entities
automatically; no YAML is required. You get one device per grill.

## What entities appear

| Component | Entities |
| --- | --- |
| climate | `Grill` (`off`/`heat`; heat must be started at the grill) |
| sensor | probe temperature, pellet level, controller temperature, status, cook timer remaining, WiFi RSSI, firmware, errors, fan tachometer, auger/fan/hot-rod duty cycles, auger current, hot-rod current/resistance/voltage, cooks until grill clean, lifetime cooks, lifetime runtime, lifetime errors, `grease_trap_clean_countdown` (meaning not yet confirmed) |
| binary_sensor | probe connected, probe alarm fired, cold weather, hot weather, probe may have fallen out, grill needs cleaning (the grill's "Clean Grill" counter reached 0), `grease_trap_clean_countdown` at 0 |
| number | probe target (50–250 in the grill's temperature unit), timer minutes (1–1440) |
| switch | keep warm |
| button | shutdown, clear timer, refresh |
| event | alert (`grill_ready`, `probe_target_reached`, `timer_cleared`; unknown ids publish `alert_<id>`) |

All entities show as unavailable unless both the grill and the bridge are
online. The fan, auger and hot-rod readings only arrive while the grill is running. The cleaning and lifetime values arrive once, at the end of each shutdown cycle. Topic layout and settings: [bridge reference](../reference/bridge.md).

## Import the dashboard card

[examples/dashboard-card.yaml](../../examples/dashboard-card.yaml) is a
starting dashboard. Add a manual card in a dashboard and paste the file's
contents. Adjust entity IDs to match yours.

## What the controls do

* **Grill** (climate): set the grill temperature, or turn it off. Heat must be
  started at the grill.
* **Probe target** and **Timer minutes**: set the probe target and a cook
  timer.
* **Keep warm**: turn keep warm on or off.
* **Shutdown**: shuts the grill down. **Clear timer** clears the timer.
  **Refresh** asks the grill for a fresh status report.

## What is not possible

* **No remote ignition.** The grill has no remote-ignite command. Ignition is
  only possible at the grill. That is a safety feature, and this project does
  not try to bypass it.
* **No super smoke.** Super smoke is not exposed. The grill's super smoke
  command is silently ignored on models without it, such as the Pro 575 (see
  [protocol reference](../reference/protocol.md)).

## How you know it worked

The grill device appears in Home Assistant with the entities above, and the
probe temperature and status update while the grill is on.

**Next:** keep [Step 8: Undo and troubleshooting](08-undo-and-troubleshooting.md)
handy for when something goes wrong or you want the original firmware back.
