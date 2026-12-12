# Kubernetes example

`lofire.yaml` is a generic single-pod example:

* `grill-broker` (eclipse-mosquitto:2) with TLS 8883 for the patched grill and
  plaintext 1883 for the sidecar,
* `lofire-bridge` as a sidecar reaching the broker on `127.0.0.1:1883`,
* a `LoadBalancer` Service publishing **only** 8883.

Nothing here is cluster-specific. Edit the image and `HA_MQTT_HOST`
placeholders, then apply into your own namespace.

No prebuilt image is published. Build the bridge image yourself from the
repository root and push it to a registry your cluster can pull from:

```sh
docker build -t <your-registry>/lofire-bridge:latest .
docker push <your-registry>/lofire-bridge:latest
```

Then set `image:` in `lofire.yaml` to that name. Rebuild it from time to time
to pick up security fixes in the Python base image.

## 1. Certificates

Generate the CA and server certificate first (from the repository root):

```sh
tools/make-ca.sh deploy/docker-compose/certs grill.example.lan
```

Create the Secret from those files. Do not commit it:

```sh
kubectl -n <namespace> create secret generic grill-tls \
  --from-file=ca.crt=deploy/docker-compose/certs/ca.crt \
  --from-file=server.crt=deploy/docker-compose/certs/server.crt \
  --from-file=server.key=deploy/docker-compose/certs/server.key
```

The grill certificate must have `grill.example.lan` in its SAN, and that name
must resolve to the Service's external address.

## 2. Home Assistant credentials (optional)

If the HA broker requires authentication, create:

```sh
kubectl -n <namespace> create secret generic lofire-ha-mqtt \
  --from-literal=username='<user>' \
  --from-literal=password='<password>'
```

The Deployment marks these Secret lookups optional, so you can skip this step
for an anonymous HA broker.

## 3. Apply

```sh
kubectl -n <namespace> apply -f lofire.yaml
kubectl -n <namespace> rollout status deployment/lofire
```

Point your LAN DNS name (`grill.example.lan`) at the Service's external IP.
Then patch the grill with `mqtts://grill.example.lan:8883` and the generated
`ca.crt`.

## Exposing 8883 with TLS passthrough

The grill speaks MQTT over TLS with SNI and verifies the broker against the CA
you embedded. Any proxy in the path must therefore pass bytes through
unchanged, not terminate TLS:

* `Service` type `LoadBalancer` with a TCP listener on 8883 is the simplest
  option (shown in the manifest).
* If you use an ingress controller, use its **TCP/TLS passthrough** feature
  (for example a `tcp-services` ConfigMap), not an HTTP `Ingress`. The
  certificate must remain the one mounted into Mosquitto.
* If you use a reverse proxy, use `stream`/SNI passthrough (for example HAProxy
  `mode tcp` or nginx `stream` with `ssl_preread`), not HTTP proxying.
* Do not publish 1883. It is pod-internal and allows anonymous plaintext access.

## Notes

* Keep `replicas: 1` and `strategy: Recreate`. MQTT state is in memory and the
  grill has one identity; two pods would be two brokers.
* `persistence false` means retained messages and queued state are lost on
  restart. The bridge republishes discovery and asks the grill for status.
* To rotate certificates, replace the `grill-tls` Secret and restart the pod.
  The grill must trust the new CA only after you patch its firmware again; keep
  the old CA in the broker's `cafile` if you need a transition period, or patch
  the grill before changing the broker certificate.
* NetworkPolicy: allow TCP 8883 from the grill's LAN/VLAN to the pod and let
  the sidecar reach your HA broker; deny everything else.
