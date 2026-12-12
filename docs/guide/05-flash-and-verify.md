# Step 5: Flash and verify

**What this step does:** writes the patched app back to the chip, in the
running app partition only.
**Time:** about 10 minutes.
**You need:** `app-patched.bin` from [step 4](04-patch.md), the running app
offset from [step 3](03-back-up.md#find-the-running-app-partition), and the
board wired as in [step 2](02-connect-to-the-board.md).

The commands below use the tested offset `0x120000`. Use **your** offset.

## Write the app partition

1. Power off, jumper **IO0 (T2) to GND (B3)**, power on into download mode.
2. Write the patched app at the **running app offset**, not at 0:

   ```sh
   esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 \
     write-flash 0x120000 app-patched.bin
   ```

3. Verify it read back:

   ```sh
   esptool --port /dev/ttyUSB0 --before no-reset --after no-reset -b 115200 \
     verify-flash 0x120000 app-patched.bin
   ```

4. Power off, remove the IO0 jumper, power on normally.

Do not write the bootloader, partition table, NVS or the other OTA slot. Do not
run `erase-flash`.

## How you know it worked

* `verify-flash` finishes without an error.
* The normal boot log at 115200 shows the app booting from the same offset as
  before (or from the partition you patched).
* The grill's own display and controls still work.

The grill now looks for your broker, which you start in the next step. When the
broker runs, check the rest in
[step 6](06-run-the-broker.md#how-you-know-it-worked).

If the grill will not boot, see
[The grill will not boot after writing](08-undo-and-troubleshooting.md#the-grill-will-not-boot-after-writing).

**Next:** [Step 6: Run the broker and bridge](06-run-the-broker.md)
