# LoFIRE

> **Unofficial. Not affiliated with or endorsed by Traeger. Use at your own risk: modifying your grill's controller may void its warranty; you are responsible for safe operation. Only ever do this to a grill you own.**

LoFIRE moves a Traeger WiFIRE **D2** grill off Traeger's cloud and onto your own
MQTT broker, then shows it in Home Assistant. It has two parts: a small patch
tool that repoints the grill's firmware at **your** `mqtts://` broker and
**your** CA, and `lofire-bridge`, which turns the grill's messages into Home
Assistant entities. When you are done, the grill reports temperatures, pellet
level and timers to Home Assistant, and you can set temperatures, timers and
keep warm from there. No firmware is included, no Traeger endpoint is
hardcoded, and nothing in this repository talks to Traeger's cloud.

```mermaid
flowchart LR
  G["Grill controller<br/>patched firmware"] -- "MQTT over TLS, 8883<br/>mqtts://grill.example.lan:8883" --> B["Dedicated Mosquitto<br/>grill-broker"]
  B -- "plaintext 1883<br/>internal only" --> BR["lofire-bridge"]
  BR -- "MQTT discovery + state" --> HA["Home Assistant<br/>MQTT broker"]
  HA --> UI["Home Assistant dashboard"]
```

Text version:

```text
grill --TLS 8883--> dedicated grill broker --plaintext 1883--> lofire-bridge --> HA broker
```

## What you need

* A Traeger WiFIRE D2 grill with flash encryption and secure boot off.
* A Tag-Connect TC2050 cable, a 3.3 V USB-UART adapter, jumper wires, a multimeter.
* A 20 V bench supply, or the grill's own power.
* A computer with Python 3.12, esptool and OpenSSL.
* Docker Compose or Kubernetes, and Home Assistant with MQTT. No prebuilt
  image is published: you build the bridge from this repository's Dockerfile.

Details: [Step 1: Before you start](docs/guide/01-before-you-start.md).

## **[Start the guide →](docs/guide/01-before-you-start.md)**

1. [Before you start](docs/guide/01-before-you-start.md): supported grills, parts, risks
2. [Connect to the board](docs/guide/02-connect-to-the-board.md): J1, wiring, power, download mode, safety
3. [Back up the firmware](docs/guide/03-back-up.md): check the board, back up twice, extract the app
4. [Patch the firmware](docs/guide/04-patch.md): make your CA, patch the app image
5. [Flash and verify](docs/guide/05-flash-and-verify.md): write the app partition
6. [Run the broker and bridge](docs/guide/06-run-the-broker.md): Docker Compose or Kubernetes
7. [Home Assistant](docs/guide/07-home-assistant.md): entities, dashboard, what the controls do
8. [Undo and troubleshooting](docs/guide/08-undo-and-troubleshooting.md): restore the original firmware, fixes

## Reference

* [Grill MQTT protocol](docs/reference/protocol.md): topics, commands, payloads, confidence notes
* [lofire-bridge](docs/reference/bridge.md): environment variables, topics, commands
* [FAQ](docs/reference/faq.md)
* [Docker Compose stack](deploy/docker-compose/compose.yaml) and its [certificates](deploy/docker-compose/certs/README.md)
* [Kubernetes example](deploy/kubernetes/README.md)
* [Dashboard card](examples/dashboard-card.yaml)
* Code: `lofire_bridge/` (bridge), `tools/patch_firmware.py` (patcher),
  `tools/make-ca.sh` (local EC P-256 CA + server certificate), `tests/`
  (bridge tests plus synthetic-image patcher and CA tests)

## Prior work and credits

This project builds on public research into the same controller family:

* Bishop Fox, 2024 research on the Traeger D2 Wi-Fi controller:
  [advisory](https://bishopfox.com/blog/traeger-wifi-controller-advisory) and
  [methodology](https://bishopfox.com/blog/methodology-for-traeger-grill-hack).
* [`sebirdman/hass_traeger`](https://github.com/sebirdman/hass_traeger), a Home
  Assistant integration that connects to Traeger grills through Traeger's cloud
  and its MQTT feed.

The protocol notes here were verified independently on one grill; links are for
attribution, not code reuse.

## License

MIT. See [LICENSE](LICENSE). This repository contains no Traeger firmware, no
firmware byte excerpts, no Traeger cloud endpoints, and no real keys,
certificates, UUIDs, MACs, SSIDs, IPs or hostnames.
