# Step 8: Undo and troubleshooting

**What this step does:** puts the original firmware back, and lists fixes for
problems you may hit in the earlier steps.
**Time:** about 15 minutes to restore.
**You need:** the full dump from [step 3](03-back-up.md#back-up-the-whole-flash-twice)
and the board wired as in [step 2](02-connect-to-the-board.md).

## Restore the original firmware

1. Power off, jumper IO0 (T2) to GND (B3), power on into download mode.
2. Write the saved full dump at offset 0:

   ```sh
   esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 \
     write-flash 0 dump-a.bin
   ```

3. Optionally verify:

   ```sh
   esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 \
     verify-flash 0 dump-a.bin
   ```

4. Power off, remove the jumper, power on.

### How you know it worked

The grill is back on its original firmware and will reconnect to Traeger's
cloud. That also means the Traeger app works again. Keep the dump encrypted
and keep a second copy.

## Troubleshooting

### "No serial data received" after a 460800-baud run

The esptool stub keeps running at 460800 after a read/write at that baud, so the
next connection at 115200 fails with `No serial data received`. Power-cycle
**with the IO0 jumper in place**, then connect again at 115200. Alternatively
keep using the same baud. Do not retry the command repeatedly without a
power-cycle.

### Cannot enter download mode

* IO0 (T2) must be jumpered to GND (B3) **while power is applied**, not after.
* Check adapter ground (B2 or B3) and TX/RX crossover: adapter TX → B1,
  adapter RX → T1.
* Confirm the adapter is set to **3.3 V**, never 5 V.
* Try a lower baud (`-b 115200`) and a different USB port/cable.

### Garbled boot log

* Wrong baud (use 115200).
* Adapter at 5 V or no common ground.
* TX and RX swapped.

### Permission denied opening the serial port

Add your user to the serial group (`dialout` on Debian/Ubuntu, `uucp` on Arch),
then log out and back in. Do not run the whole procedure as root.

### Patcher says the image checksum does not match

You read the wrong offset/size, or the read was corrupted. Re-read the app
partition and compare against a fresh full dump. Do not patch a corrupt image.

### Patcher says the URI does not fit

Use a shorter broker hostname. The replacement must be shorter than the
original NUL-terminated URI string.

### Patcher says the CA bundle does not fit

Use an EC P-256 CA (`tools/make-ca.sh` does this). RSA-4096 certificates are
usually too large for the original string space.

### Patcher says the CA layout is unexpected

Your firmware version or model differs from the tested layout. Do not force it.
The tool intentionally refuses rather than corrupting an image. Describe the
layout (certificate counts and lengths only, never bytes) in an issue.

### Grill boots, but the broker sees no connection

* Does `grill.example.lan` resolve to the broker's address from the grill's
  network?
* Is TCP 8883 reachable (firewall, port mapping, VLAN rules)?
* Does the server certificate SAN exactly match the URI hostname?
* Is the broker using the certificate signed by the CA you embedded?
* Does the broker allow TLS 1.2 and the cipher suite the ESP32 offers?
* Is the grill's clock plausible? Certificate validity is checked against it.
* Check the Mosquitto log for TLS handshake errors; they usually name the
  problem (unknown CA, hostname mismatch, protocol version).

### The grill still connects to Traeger after patching

You patched a partition that is not the one being booted, or an OTA update
switched slots (from `ota_0` to `ota_1`, or back). Re-check
`Loaded app from partition at offset ...` in the current boot log, re-extract
and re-patch the partition the grill actually boots.

### The grill will not boot after writing

Do not panic and do not erase. Put it back in download mode and write the saved
full dump at offset 0 ([restore](#restore-the-original-firmware)). If that
fails, power-cycle with IO0 held and use a lower baud. The full dump is your
recovery path.

## Still stuck?

The [FAQ](../reference/faq.md) covers updates, the Traeger app, and
[sharing logs safely](../reference/faq.md#can-i-share-my-flash-dump-or-logs).

**Back to:** [README](../../README.md)
