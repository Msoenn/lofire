#!/usr/bin/env bash
# Create a local CA and a server certificate for the grill's MQTT broker.
#
# The grill verifies the broker against the CA embedded by tools/patch_firmware.py
# and sends SNI, so the server certificate's SAN must be the hostname in the
# patched mqtts:// URI.
set -euo pipefail

DAYS=7300  # 20 years
CA_CN="Grill Local CA"

die() {
    printf 'make-ca: %s\n' "$*" >&2
    exit 1
}

usage() {
    cat >&2 <<'EOF'
Usage: tools/make-ca.sh <output-dir> <hostname>

Creates a 20-year EC P-256 CA and a server certificate for <hostname>
(subjectAltName = DNS:<hostname>) in <output-dir>:

  ca.crt      CA certificate: embed this with tools/patch_firmware.py --ca
  ca.key      CA private key (mode 600): keep it offline/private
  server.crt  broker certificate: mount into mosquitto as certfile
  server.key  broker private key (mode 600): mount into mosquitto as keyfile

Refuses to overwrite existing files. <hostname> must resolve on your LAN to
the broker and must match the URI patched into the grill, for example
mqtts://grill.example.lan:8883.
EOF
}

if [ "$#" -ne 2 ]; then
    usage
    exit 2
fi

out=$1
host=$2

command -v openssl >/dev/null 2>&1 || die "openssl is not installed"
[ -n "$out" ] || die "output directory must not be empty"
[ -n "$host" ] || die "hostname must not be empty"
[ "${#host}" -le 253 ] || die "hostname is longer than 253 characters"
if ! [[ "$host" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]]; then
    die "invalid hostname '$host' (letters, digits, dots and hyphens only)"
fi
case "$host" in
    *..*) die "invalid hostname '$host' (consecutive dots)" ;;
esac

if [ -e "$out" ] && [ ! -d "$out" ]; then
    die "$out exists and is not a directory"
fi
mkdir -p -- "$out"

for file in ca.crt ca.key server.crt server.key; do
    if [ -e "$out/$file" ]; then
        die "refusing to overwrite $out/$file"
    fi
done

umask 077

cleanup_on_error() {
    status=$?
    if [ "$status" -ne 0 ]; then
        rm -f -- "$out/ca.key" "$out/ca.crt" \
            "$out/server.key" "$out/server.crt" \
            "$out/server.csr" "$out/server.ext" "$out/ca.srl"
    fi
    exit "$status"
}
trap cleanup_on_error EXIT

openssl ecparam -name prime256v1 -genkey -noout -out "$out/ca.key"
openssl req -new -x509 -key "$out/ca.key" -sha256 -days "$DAYS" \
    -subj "/CN=$CA_CN" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -out "$out/ca.crt"

openssl ecparam -name prime256v1 -genkey -noout -out "$out/server.key"
openssl req -new -key "$out/server.key" -subj "/CN=$host" \
    -out "$out/server.csr"

cat >"$out/server.ext" <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:$host
EOF

openssl x509 -req -in "$out/server.csr" \
    -CA "$out/ca.crt" -CAkey "$out/ca.key" -CAcreateserial \
    -CAserial "$out/ca.srl" \
    -days "$DAYS" -sha256 -extfile "$out/server.ext" \
    -out "$out/server.crt"

openssl x509 -in "$out/server.crt" -noout -ext subjectAltName \
    | grep -F "DNS:$host" >/dev/null \
    || die "generated certificate is missing the expected SAN"

rm -f -- "$out/server.csr" "$out/server.ext" "$out/ca.srl"
chmod 600 -- "$out/ca.key" "$out/server.key"
chmod 644 -- "$out/ca.crt" "$out/server.crt"

printf 'Created CA and server certificate in %s\n' "$out"
printf '  CA certificate:     %s\n' "$out/ca.crt"
printf '  server certificate: %s\n' "$out/server.crt"
printf '  hostname (SAN):     %s\n' "$host"
