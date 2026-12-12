# TLS certificates for the grill broker

`compose.yaml` mounts this directory at `/mosquitto/certs` read-only. Generate
the certificates from the repository root:

```sh
tools/make-ca.sh deploy/docker-compose/certs grill.example.lan
```

Replace `grill.example.lan` with the hostname the grill will connect to. It
must:

* resolve on your LAN to the machine running this compose stack,
* match the `subjectAltName` (SAN) in `server.crt`, and
* be the hostname in the URI patched into the firmware
  (`mqtts://grill.example.lan:8883`).

`make-ca.sh` creates:

| File | Purpose |
| --- | --- |
| `ca.crt` | CA certificate; embed it with `tools/patch_firmware.py --ca` |
| `ca.key` | CA private key, mode 600; keep it offline and never publish it |
| `server.crt` | broker certificate, mounted as `certfile` |
| `server.key` | broker private key, mode 600, mounted as `keyfile` |

The broker runs as `PUID:PGID` from `.env` so it can read the mode-600 keys.
If you generated the certificates as a different user, set `PUID`/`PGID` to
`id -u` / `id -g`.

Certificates and keys in this directory are ignored by git except this README
and `.gitignore`. Never commit them.
