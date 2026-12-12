# Step 6: Run the broker and bridge

**What this step does:** starts a small MQTT broker for the grill and
`lofire-bridge`, which passes the grill's data to Home Assistant.
**Time:** about 15 minutes.
**You need:** a machine with Docker + Docker Compose (or a Kubernetes
cluster), the certificates from [step 4](04-patch.md), and your Home
Assistant MQTT broker's address.

## Why a separate broker

A broker is the MQTT server that devices connect to. The grill does not send a
username or password. It still presents its original AWS IoT client
certificate, but this broker does not verify it (`require_certificate false`).
So the grill's TLS listener has to allow anonymous clients. Run this
**separate**, small broker for the grill so that anonymous access cannot reach
your Home Assistant broker.

```text
grill --TLS 8883--> dedicated grill broker --plaintext 1883--> lofire-bridge --> HA broker
```

Port 8883 is TLS (encrypted) for the grill. Port 1883 is plaintext and stays
internal; only the bridge uses it. Do not publish 1883.

## Run it with Docker Compose

From the repository root:

```sh
cp deploy/docker-compose/.env.example deploy/docker-compose/.env
$EDITOR deploy/docker-compose/.env
docker compose -f deploy/docker-compose/compose.yaml up -d --build
```

In `.env`, set at least:

* `HA_MQTT_HOST` (and `HA_MQTT_PORT`, `HA_MQTT_USER`, `HA_MQTT_PASS` if
  needed): Home Assistant's MQTT broker, reachable from the bridge container.
* `PUID` / `PGID`: the user that owns `deploy/docker-compose/certs`, so the
  broker can read the mode-600 TLS keys. Set them to your own `id -u` /
  `id -g` if they are not 1000.

The other values are explained in `.env.example` and in the
[bridge reference](../reference/bridge.md#environment-variables).

The compose stack publishes **8883** for the grill and keeps plaintext 1883
internal to the bridge. Files:
[compose.yaml](../../deploy/docker-compose/compose.yaml),
[mosquitto.conf](../../deploy/docker-compose/mosquitto.conf),
[certs/README.md](../../deploy/docker-compose/certs/README.md).

Finally, make `grill.example.lan` resolve on your LAN to the machine running
the stack, and make sure the grill can reach TCP 8883 on it.

## Alternative: Kubernetes

A single-pod example (broker plus bridge sidecar, a `LoadBalancer` Service
publishing only 8883) is in
[deploy/kubernetes/README.md](../../deploy/kubernetes/README.md). It covers
building the bridge image, the certificate Secret, optional HA credentials,
and TLS passthrough.

## Alternative: run the bridge without containers

If you already run the dedicated grill broker some other way:

```sh
pip install .
GRILL_MQTT_HOST=127.0.0.1 HA_MQTT_HOST=127.0.0.1 lofire-bridge
```

## How you know it worked

Power the grill on normally, then check:

* the broker log shows a TLS connection from the grill,
* `lofire-bridge` receives `prod_cap_status` and publishes Home Assistant
  entities (the bridge logs status messages),
* the grill's own display and controls still work.

If the broker sees no connection, see
[Grill boots, but the broker sees no connection](08-undo-and-troubleshooting.md#grill-boots-but-the-broker-sees-no-connection).
If the grill still tries to reach Traeger, see
[The grill still connects to Traeger after patching](08-undo-and-troubleshooting.md#the-grill-still-connects-to-traeger-after-patching).

**Next:** [Step 7: Home Assistant](07-home-assistant.md)
