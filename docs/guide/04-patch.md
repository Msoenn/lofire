# Step 4: Patch the firmware

**What this step does:** creates your own certificate authority (CA) and broker
certificate, then changes the app image so the grill connects to your broker
and trusts your CA.
**Time:** about 10 minutes.
**You need:** `app.bin` from [step 3](03-back-up.md), OpenSSL 1.1.1+,
Python 3, and the broker hostname you picked in
[step 1](01-before-you-start.md#network).

A CA is the key that signs certificates. The grill will only connect to a
broker whose certificate was signed by the CA built into its firmware. The
patch swaps the original CA for yours.

## Create your CA and server certificate

On the machine that will run the broker, from the repository root:

```sh
tools/make-ca.sh deploy/docker-compose/certs grill.example.lan
```

This creates a 20-year EC P-256 CA (`ca.crt`, `ca.key`) and a server
certificate (`server.crt`, `server.key`) with
`subjectAltName=DNS:grill.example.lan`. Use one directory for both the CA you
embed in the grill and the certificate the broker serves; the compose example
uses `deploy/docker-compose/certs`, and Kubernetes can build its Secret from
the same files. What each file is for:
[deploy/docker-compose/certs/README.md](../../deploy/docker-compose/certs/README.md).

The hostname must:

* resolve on your LAN to the broker,
* match the server certificate SAN, and
* fit in the space of the original URI (the patcher will tell you).

If the hostname is too long, choose a shorter name (for example `grill.lan`).

## Patch the app image

The patcher needs only Python's standard library. Do a dry run first:

```sh
python3 tools/patch_firmware.py \
  --in app.bin \
  --out app-patched.bin \
  --ca deploy/docker-compose/certs/ca.crt \
  --uri mqtts://grill.example.lan:8883 \
  --dry-run
```

Read the report. It shows the old and new URI, both CA bundles, and how many
bytes fit. Then run it without `--dry-run`:

```sh
python3 tools/patch_firmware.py \
  --in app.bin \
  --out app-patched.bin \
  --ca deploy/docker-compose/certs/ca.crt \
  --uri mqtts://grill.example.lan:8883
```

The tool verifies the input image, replaces:

* the AWS IoT broker URI → your `mqtts://...:8883`,
* CA bundle A (Amazon Root CA 1 + Amazon Root CA 3) → Amazon Root CA 1 + your CA,
* CA bundle B (old AddTrust root) → your CA,

pads each replacement with NUL bytes to its original length, recomputes the
ESP32 image checksum and appended SHA-256, and then re-parses the output to
verify segments, checksum and hash.

Use an **EC P-256** CA. RSA-4096 usually does not fit; the tool aborts clearly
if the replacement is too large. The same applies to a hostname that makes the
URI longer than the original.

## How you know it worked

The patcher finishes without an error and `app-patched.bin` exists. If it
stops with an error, see the patcher entries in
[troubleshooting](08-undo-and-troubleshooting.md#patcher-says-the-image-checksum-does-not-match).

**Next:** [Step 5: Flash and verify](05-flash-and-verify.md)
