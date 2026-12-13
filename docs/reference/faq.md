# FAQ

Questions that the [guide](../guide/01-before-you-start.md) does not answer
step by step. To go back to the original firmware, see
[restore](../guide/08-undo-and-troubleshooting.md#restore-the-original-firmware).

## Does the Traeger app still work?

No. The grill is pointing at your broker, not Traeger's cloud. The app will not
see it, and Traeger's cloud will not see it. After restoring the original dump,
the app works again.

## Will the grill still receive Traeger firmware updates?

No. The local broker does not answer the AWS IoT Jobs channel, and you must not
forward or emulate it. To take an official update, restore the original dump
first, update through the app, then repeat the backup and patch procedure.

## Can I use my existing Mosquitto?

Not recommended. This setup needs an anonymous TLS listener because the grill
does not send a username or password and its client certificate is not verified.
Run a separate, small broker for the grill (as in the examples) so that
anonymous access cannot reach your Home Assistant broker.

## Do I need Home Assistant?

No. The bridge is optional; the protocol in [protocol.md](protocol.md) works
with any MQTT client. Home Assistant gets automatic discovery from the bridge.

## Which models work?

Only D2 controllers with flash encryption and secure boot off. It was verified
on a Pro 575 with firmware 02.02.05. Other D2 models and firmware versions may
have a different image layout; the patcher aborts rather than guessing.

## Can I share my flash dump or logs?

Do not share the dump: it contains the grill's AWS IoT private key and
certificate and your Wi-Fi credentials. Redact UUIDs, MACs, SSIDs, IPs and
hostnames from logs before posting them.

## Does the grill turn itself off when it's left idle?

No. If the grill is woken (screen touched, knob turned, or switched on) and not
lit, it stays at `system_status` 3 (idle) with the screen on indefinitely; one
was seen idle for more than a day without sleeping. Send `17` (the **Shutdown**
button in Home Assistant) to put it to sleep: from idle it goes 9 → 2 in about
5 seconds, with no cool-down.

To do this automatically, a Home Assistant automation works. Adjust the entity
IDs to match yours:

```yaml
alias: Grill idle auto-sleep
triggers:
  - trigger: state
    entity_id: sensor.grill_status
    to: idle
    for: "00:30:00"
actions:
  - action: button.press
    target:
      entity_id: button.grill_shutdown
```

Idle only happens after a wake and before ignition, so this cannot interrupt a
cook.
