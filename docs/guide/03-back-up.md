# Step 3: Back up the firmware

**What this step does:** checks the chip's security settings, saves two full
copies of its memory, and pulls out the one part (the app image) you will
patch.
**Time:** about 30 minutes. Each full read at 115200 baud takes a while.
**You need:** the board wired and powered as in
[step 2](02-connect-to-the-board.md), esptool installed.

Do the parts of this page in order. Never skip the two full reads and the hash
comparison.

Commands use **esptool v5** syntax (`read-flash`, `write-flash`). On v4 the
subcommands are `read_flash`, `write_flash`; the flags are the same.

Use `--before no-reset --after no-reset` on every esptool command. There is no
auto-reset circuit on this header; letting esptool toggle DTR/RTS does nothing
useful.

## Check the board

Power the board and read the eFuses (one-time settings burned into the chip):

```sh
espefuse --port /dev/ttyUSB0 --before no-reset --after no-reset summary
```

Required values on the tested board:

```text
FLASH_CRYPT_CNT              = 0
ABS_DONE_0                   = False
ABS_DONE_1                   = False
```

`FLASH_CRYPT_CNT` is flash encryption; `ABS_DONE_0/1` is secure boot. If
`FLASH_CRYPT_CNT` is odd/nonzero or either `ABS_DONE` is `True`, **stop**.
This procedure cannot work on that board and must not be attempted. Do not
erase, do not write, do not "try it anyway".

Check the flash size as well:

```sh
esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 flash-id
```

The tested controller has **4 MB** (`0x400000`). Adjust the read size if yours
differs.

## Enter download mode

1. Power off.
2. Jumper **IO0 (T2) to GND (B3)**.
3. Power on and confirm the 115200 boot log shows
   `boot:0x7 (DOWNLOAD_BOOT(UART0/UART1/SDIO_REI_REO_V2))`.

## Back up the whole flash, twice

Read the **entire** flash, not just the app:

```sh
esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 \
  read-flash 0 0x400000 dump-a.bin

esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 \
  read-flash 0 0x400000 dump-b.bin
```

Compare before doing anything else:

```sh
sha256sum dump-a.bin dump-b.bin
cmp dump-a.bin dump-b.bin && echo "dumps match"
```

If they differ, power-cycle (IO0 jumper still in place) and read both again.
Do not patch or write until two independent reads match.

The dump contains the grill's **AWS IoT private key and certificate** and your
**Wi-Fi SSID/password**. Keep it private, store it encrypted, and never upload
it or paste bytes from it into an issue.

```sh
# examples; use whichever encryption tool you already trust
age -p -o dump-a.bin.age dump-a.bin
# or
gpg -c dump-a.bin
```

Keep at least one copy somewhere you can reach if the board will not boot.
This dump is your way back
([restore](08-undo-and-troubleshooting.md#restore-the-original-firmware)).

## Find the running app partition

The flash is split into partitions. The grill runs its app from one of them.
You must patch that one.

Remove the IO0 jumper, power-cycle, and capture the normal boot log at 115200
with any serial terminal. Look for:

```text
Loaded app from partition at offset 0x120000
```

That is the **running** app partition. It can change after an OTA update
(an over-the-air firmware update); always re-read it from the current boot log.

For a cross-check, read the partition table:

```sh
esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 \
  read-flash 0x8000 0x1000 partition-table.bin
```

If you have ESP-IDF's `gen_esp32part.py`, run it on that file. The tested
grill booted from `ota_0` at `0x120000`, and its table was:

| Partition | Offset | Size |
| --- | --- | --- |
| `nvs` | `0x9000` | — |
| `otadata` | `0x19000` | — |
| `factory` | `0x20000` | — |
| `ota_0` | `0x120000` | 1 MB |
| `ota_1` | `0x220000` | 1 MB |
| `storage` | `0x320000` | — |

These are **not** defaults to assume. Use your own table/boot log.

## Extract the app image

Put the IO0 jumper back, power-cycle into download mode, and read the app
partition at its offset and size. For the tested `ota_0`:

```sh
esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 \
  read-flash 0x120000 0x100000 app.bin
```

Use the offset and size from **your** partition table / boot log. Check that
the result is an ESP32 app image:

```sh
esptool image-info app.bin
```

## How you know it worked

* `cmp` printed `dumps match`, and an encrypted copy of the dump is stored
  safely.
* You wrote down the running app offset from your own boot log.
* `esptool image-info app.bin` identifies an ESP32 application image. If it
  does not, you read the wrong offset or size.

If esptool stops talking after a fast read, see
["No serial data received"](08-undo-and-troubleshooting.md#no-serial-data-received-after-a-460800-baud-run).

**Next:** [Step 4: Patch the firmware](04-patch.md)
