# Debian home server for the Xiaomi 12 (cupid)

Turns a Xiaomi 12 into a small home server. It replaces Android with
Debian 13, a kernel patched for this phone, and **phonectl**, the tools that
install and manage the server.

This is an unofficial project, not affiliated with Debian or Xiaomi.

> **Warning:** installing this erases the phone and can leave it unbootable.
> It is only for the Xiaomi 12 (cupid), not the 12X, 12 Pro or other models.

- **Guides:** run `python3 tools/mkdocs.py` and open `docs/index.html` in a browser. They work offline.
- **Build:** `./build.sh` creates the installer and the system image in `release/`. See `docs/build.html`.
- **Install:** after building, run `python3 release/phonectl-installer.pyz` (keep it next to the `.zip`)
- **Emergencies:** `docs/recovery.html`
- **What is tested:** [Verification](docs/verification.md)

## Forking for another phone

Each fork targets one phone. Keep `phonectl` as the command, package and
service prefix. Start with [device.py](src/phonectl/device.py) for the model,
fastboot product, device tree, firmware path and partition requirements.
The installer, release manifest and installed system use those same values.

Changing the identity alone is not a port. Follow the [porting checklist](PORTING.md)
before building or flashing for another phone.

## Credits

This project builds on the work of others:

- [cupid-linux](https://github.com/Toemmsen96/cupid-linux): the device tree this
  one is derived from, and kernel patches 0001 to 0011, which include work by
  the people below
- [postmarketOS-zeus](https://github.com/Blaze414/postmarketOS-zeus): the Xiaomi
  12 Pro port that cupid-linux names as the source of its kernel patches
- Jens Reidel: the display panel driver and SM8450 device tree fixes
- Esteban Urrutia and Nazar Kompanets: mobile data (IPA v5.1)
- Martin Farias: hardware video, from
  [linux-perpetua](https://github.com/denialwm/linux-perpetua/pull/206), with
  encoder findings by Mingxuan Guo and wkai343
- [sm8450-mainline](https://github.com/sm8450-mainline): the device firmware package
- [TheMuppets](https://github.com/TheMuppets/proprietary_vendor_xiaomi_cupid): the
  source of the video firmware download
- [LineageOS](https://github.com/LineageOS/android_kernel_qcom_sm8450-modules):
  the source of the IPA data
- The Linux kernel and Debian projects

## License

The project's own code and documentation are under the [MIT license](LICENSE).
The kernel patches, device tree and configuration in `kernel/` are under
[GPL-2.0](kernel/COPYING), unless a file's own header says otherwise. They
contain work by others, who keep their copyright.

Software and firmware downloaded during the build keep their own licenses.
