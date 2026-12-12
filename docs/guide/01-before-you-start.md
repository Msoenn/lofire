# Step 1: Before you start

**What this step does:** checks that your grill can be converted, and lists
everything you need before you touch the board.
**Time:** about 15 minutes of reading.
**You need:** nothing yet.

Read this whole page first. If anything here does not match your grill or
board, stop and compare part numbers. Do not guess.

## Is my grill supported?

Only Traeger WiFIRE **D2** controllers work, and only when two hardware
security features are both turned off:

* **Flash encryption** must be **OFF**. (Flash encryption scrambles the
  firmware stored on the chip so it cannot be read or changed.)
* **Secure boot** must be **OFF**. (Secure boot makes the chip refuse to run
  firmware that was not signed by the maker.)

You check both in [step 3](03-back-up.md#check-the-board) with
`espefuse summary`. If either one is on, **stop**. The method in this
repository cannot read or patch that flash, and you must not attempt it.

What was tested:

* Grill: **Pro 575** with a **D2 WiFIRE controller**.
* Firmware: **02.02.05**, ESP-IDF v3.1.3.
* Chip: one **ESP32-WROVER-E** module with **4 MB SPI flash**. The Wi-Fi,
  MQTT, display, probes, auger, fan and hot rod all run on that module.

Other D2 models and firmware versions may have a different image layout. The
patch tool aborts rather than guessing.

## Parts list

* Tag-Connect **TC2050-IDC** or **TC2050-IDC-NL** cable (the "no legs" version
  is fine) plus its **10-pin ribbon socket**. This is a spring-pin cable that
  presses onto pads on the board, so you do not have to solder.
* A **3.3 V USB-UART adapter** (FTDI FT232 used here) with its voltage jumper
  set to **3.3 V**. **Never 5 V.** This adapter lets your computer talk to the
  chip over a serial line.
* Jumper wires, and a way to connect the adapter's ground.
* A multimeter for checking polarity and continuity.
* Power for the board: a **20 V** supply for bench work (see
  [step 2](02-connect-to-the-board.md#power-on-the-bench)), or the grill's own
  power.

## Software

* Python **3.12** for the bridge. The patch tool uses only the standard library.
* **esptool v5** (v4 works with underscore subcommands, see
  [step 3](03-back-up.md)).
* **OpenSSL 1.1.1+** for `tools/make-ca.sh`.
* Docker + Docker Compose, or Kubernetes, for the reference deployment.
* A Home Assistant installation with an MQTT broker.

## Network

* A LAN hostname for the broker (for example `grill.example.lan`) that resolves
  from the grill and matches the server certificate SAN (the name written
  inside the certificate). The grill does not use mDNS; plain DNS or a hosts
  entry on your resolver is required.
* TCP **8883** reachable from the grill to the broker.

## Risks and what you give up

* Only do this to a grill **you own**.
* Modifying the controller may void the warranty. You are responsible for safe
  operation.
* **The Traeger app stops working.** The grill points at your broker, not
  Traeger's cloud. The app will not see it, and Traeger's cloud will not see it.
* **No more Traeger firmware updates.** The local broker does not answer the
  update channel. See the [FAQ](../reference/faq.md) for how to take an
  official update anyway.
* Full safety rules for working on the board are in
  [step 2](02-connect-to-the-board.md#safety).

## It is reversible

Before changing anything you save a full copy of the chip's memory. Writing
that copy back puts the grill on its original firmware, and the Traeger app
works again. See [step 8](08-undo-and-troubleshooting.md#restore-the-original-firmware).

Placeholders used in this guide: `/dev/ttyUSB0` is the USB-UART adapter,
`grill.example.lan` is your broker's LAN hostname. Do not copy a real UUID,
MAC, SSID or key into a public place.

## How you know it worked

You have every part on the list, the software installed, a hostname picked
for the broker, and you accept the risks above.

**Next:** [Step 2: Connect to the board](02-connect-to-the-board.md)
