# Porting a fork to one phone

Keep `phonectl` for commands, services, packages, paths and release filenames.
Change the hardware assumptions in the fork, not the user interface.

1. **Recovery first.** Do not use the Xiaomi 12 GPT on another phone. Remove or
   replace `recovery/` (including checksums and provenance) and rewrite
   `docs/src/recovery.html` from the target's verified recovery procedure.
   Omit the GPT repair if you cannot verify it. `tools/mkdocs.py` requires the
   reviewed guide's literal heading to name the configured model and product.
2. **Identity and storage.** Set `src/phonectl/device.py` from the bootloader,
   device tree and stock partition table. Compare `installer/core.py`'s USB
   writes and order with the new layout, including blanked partitions, AVB
   (`tools/mkvbmeta.py`) and the minimum `userdata` size. Review slot attributes,
   disk selection and retry handling in `src/phonectl/gpt.py` and `slots.py`.
   The GPT logical block size is independent of the boot image page size
   (`bootimg.py`) and Android sparse blocks (`tools/mksparse.py`, `put_seed`).
3. **Boot and kernel.** Verify image format, offsets and DTB placement in
   `src/phonectl/bootimg.py` and the command line in `src/overlay/etc/phonectl/`.
   Review `kernel/dts/`, `kernel/config/`, `kernel/patches/` and
   `tests/kernel-config.sh` for the SoC, panel, battery and charging drivers.
4. **Firmware and peripherals.** Check sources and hashes in `versions.env`,
   Qualcomm firmware selection in `packages/build.sh`, and vendor extraction
   and board data in `src/phonectl/wifi.py`. Check `hw.py`, `buttons.py`,
   `screen.py` and `power.py` against actual input, display, thermal and
   charging interfaces before enabling automatic power controls.
5. **Validate before writing.** Review CPU count, RAM, partition labels and
   peripheral checks in `src/overlay/usr/share/phonectl/initramfs/phonectl-validate.sh`.
   Update hardware fixtures in `tests/unit/`, run `python3 -m pytest tests/unit`
   and `sh tests/integration/select.sh`, then verify the RAM-only hardware
   check on the target if its bootloader supports it.
6. **Publish only verified claims.** Check model numbers and key combinations
   in `docs/src/install.html`, update `docs/src/limits.html`, and replace
   `docs/verification.md` with results for the new phone. Regenerate the
   guides with `python3 tools/mkdocs.py`.
