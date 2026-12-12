# Step 2: Connect to the board

**What this step does:** wires your computer to the grill's controller and
powers the board, so you can talk to the chip.
**Time:** about 30–60 minutes the first time.
**You need:** the parts from [step 1](01-before-you-start.md#parts-list).

Read the [safety rules](#safety) at the bottom of this page before you open
the grill.

## What is inside

The whole controller is one ESP32-WROVER-E module (the chip that runs
everything) on a circuit board.

![The ESP32-WROVER-E module on the controller board](../images/esp32-module.jpg)

![The controller board in its housing, with J1, the ESP32 module and P1 (power in) marked](../images/board-overview.jpg)

## Find J1, the debug header

J1 is a 10-pad **Tag-Connect TC2050** footprint on the controller board, next
to the ESP32 module. There is no pin header soldered in place; the spring-pin
cable presses onto the pads.

![J1 (circled), the 10-pad Tag-Connect footprint, next to the ESP32 module](../images/j1-location.jpg)

![J1 pad layout (L1–L5, R1–R5)](../images/j1-pad-map.jpg)

## Hold the ribbon socket the right way

Hold the 10-pin IDC socket so that:

* the **red stripe is on the RIGHT**,
* the **ribbon goes DOWN**,
* the **key bump is at the BOTTOM**.

In that orientation the project names the pins:

```text
                         red stripe
                             v
  T5  T4  T3  T2  T1     top row     (T1 is next to the red stripe)
  B5  B4  B3  B2  B1     bottom row  (B1 is next to the red stripe)
         [key bump]
            |
          ribbon
```

`T1`..`T5` and `B1`..`B5` are names used by this project only. They are not
printed on the cable. If your cable or socket looks different, stop and verify
continuity with a multimeter rather than trusting the picture in your head.

![Tag-Connect ribbon socket, face-on, red stripe on the right. The five pins this project uses are circled: T1 ESP TX, B1 ESP RX, T2 IO0, B2 and B3 GND](../images/ribbon-socket.jpg)

## Wire the USB-UART adapter

**You need 3 wires to the adapter, plus 1 short jumper on the socket.**

| Wire | From (ribbon socket) | To | What it does |
| --- | --- | --- | --- |
| 1 | **T1** (ESP32 TX) | adapter **RXD** | grill talks, adapter listens |
| 2 | **B1** (ESP32 RX) | adapter **TXD** | adapter talks, grill listens |
| 3 | **B2** (GND) | adapter **GND** | shared ground |
| IO0 jumper | **T2** (IO0) | **B3** (GND), both on the socket | puts the chip in download mode: fit it before powering on to back up or flash, remove it for normal boot |

Leave every other hole empty. **Do not connect the adapter's VCC pin**: the
controller has its own power, and the adapter only provides TX, RX and ground.

The hole names match the labeled ribbon-socket photo above (red stripe on the
right). If nothing appears in the serial log, the usual cause is TX and RX
swapped: check wires 1 and 2. A swap causes silence, not damage.

## Power on the bench

The controller's power connector is **P1**, a Molex Mini-Fit Jr style
4-position connector with **two + positions and two - positions**.

![Power connector P1: A, B = +, C, D = −](../images/p1-power-connector.jpg)

Options that worked:

1. A USB-C PD **trigger cable set to 20 V**, feeding a barrel-to-screw-terminal
   adapter wired to P1 (+ to A, − to C). 20 V worked on the tested board; its
   input capacitor is rated 35 V. The board draws very little with nothing
   else connected, so any PD charger that offers 20 V is enough.
2. Flash it inside the grill, powered by the grill's own supply. This avoids a
   bench supply, but the board is harder to reach.

Before powering:

* Verify polarity with a multimeter. Do not assume which of the four P1
  positions is positive.
* Check for stray wire strands or a short between + and -.
* Keep the board on a non-conductive surface.
* Do not connect the USB-UART adapter's VCC.

## Download mode and normal boot

The chip can start in two ways. **Download mode** lets esptool read and write
its memory. **Normal boot** runs the grill firmware.

Serial settings: **115200 baud, 8N1**, 3.3 V levels.

**Download (flash) mode:** jumper **IO0 (T2) to GND (B3)**, then power on or
reset. The ROM boot log at 115200 contains:

```text
boot:0x7 (DOWNLOAD_BOOT(UART0/UART1/SDIO_REI_REO_V2))
```

**Normal boot:** remove the IO0 jumper and power-cycle. The app log at 115200
contains a line such as:

```text
Loaded app from partition at offset 0x120000
```

That offset is the **running app partition** on your board. You will use it in
[step 3](03-back-up.md#find-the-running-app-partition).

## Safety

* Only do this to a grill **you own**.
* Modifying the controller may void the warranty. You are responsible for safe
  operation.
* Unplug the grill from mains power before opening it or unplugging the
  controller. The 20 V bench rail is low voltage but can deliver a lot of
  current; avoid shorts.
* Never use a 5 V adapter setting. Never feed 5 V into the 3.3 V ESP32.
* Use ESD precautions: touch a grounded metal surface before handling the
  board, and avoid touching components unnecessarily. (ESD is static
  electricity, which can damage chips.)
* Let the grill cool completely before opening it. Ash and grease are messy and
  can be hot.
* Do not leave a modified grill cooking unattended. The grill's own safety
  behavior is unchanged, but your broker and automations are now part of the
  system.
* Keep the full flash dump (made in step 3) private. It contains the grill's
  AWS IoT private key and certificate and your Wi-Fi credentials. Store it
  encrypted and never publish it.

## How you know it worked

With the IO0 jumper in place and the board powered, a serial terminal at
115200 shows the `boot:0x7 (DOWNLOAD_BOOT...)` line. If it does not, see
[Cannot enter download mode](08-undo-and-troubleshooting.md#cannot-enter-download-mode)
and [Garbled boot log](08-undo-and-troubleshooting.md#garbled-boot-log).

**Next:** [Step 3: Back up the firmware](03-back-up.md)
