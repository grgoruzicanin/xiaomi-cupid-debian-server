"""Uses the Wi-Fi firmware, board data and address that Xiaomi stored on the phone.

Debian's generic firmware works, but does not know this phone's antennas: 5 GHz
is almost deaf with it (-82 instead of -30 dBm). The right files are in the
modem partition; they are copied once and never leave the phone. This has to
happen before the driver starts: exchanged later, the card receives but does
not send. If there is no Wi-Fi with them, offline.py removes them again.

The driver does not know the phone's own Wi-Fi address either and would take a
new one at every start; routers would then hand out a new IP address, too.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys

from . import hw, seed, state

DEST = "/usr/lib/firmware/updates/ath11k/WCN6855/hw2.1"
BOARD = ("bus=pci,vendor=17cb,device=1103,subsystem-vendor=17cb,subsystem-device=0108,"
         "qmi-chip-id=18,qmi-board-id=255")
FILES = {"amss.bin": "amss20.bin", "m3.bin": "m3.bin", "regdb.bin": "regdb.bin"}
BDF = "bdwlang.elf"
LINK = "/etc/systemd/network/10-phonectl-wifi.link"
COUNTRY = "/etc/modprobe.d/phonectl-wifi-country.conf"


def board2(name, data):
    """ath11k's container for board files with a single entry."""
    def ie(kind, body):
        return struct.pack("<II", kind, len(body)) + body + b"\0" * (-len(body) % 4)
    magic = b"QCA-ATH11K-BOARD\0"
    return magic + b"\0" * (-len(magic) % 4) + ie(0, ie(0, name.encode()) + ie(1, data))


def collect(source, dest):
    """Copies from a mounted modem partition. Returns False if files are missing."""
    for sub in ("", "qca6490"):         # differs between Xiaomi's releases
        base = os.path.join(source, "image", sub)
        if all(os.path.isfile(os.path.join(base, f)) for f in (*FILES.values(), BDF)):
            break
    else:
        return False
    with open(os.path.join(base, BDF), "rb") as f:
        data = f.read()
    if data[:4] != b"\x7fELF":
        return False
    tmp = dest + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for to, name in FILES.items():
        shutil.copyfile(os.path.join(base, name), os.path.join(tmp, to))
    with open(os.path.join(tmp, "board-2.bin"), "wb") as f:
        f.write(board2(BOARD, data))
    shutil.rmtree(dest, ignore_errors=True)
    os.rename(tmp, dest)
    return True


def factory_address(text):
    """From wlan_mac.bin in the persist partition, None if there is no usable one."""
    m = re.search(r"^(?:wlan0|Intf0MacAddress)\s*=\s*([0-9A-Fa-f]{12})\b", text or "", re.M)
    if not m or m[1].strip("0") == "" or int(m[1][:2], 16) & 1:
        return None
    return bytes.fromhex(m[1])


def fallback_address(serial):
    h = bytearray(hashlib.sha256(b"phonectl-wifi " + serial.encode()).digest()[:6])
    h[0] = h[0] & 0xFC | 0x02
    return bytes(h)


def link_file(addr):
    return ("# The phone's own Wi-Fi address, see phonectl/wifi.py\n[Match]\nDriver=ath11k_pci\nType=wlan\n\n"
            f"[Link]\nNamePolicy=keep kernel database onboard slot path\nMACAddress={addr.hex(':')}\n")


def set_address():
    mnt = "/run/phonectl/persist"
    os.makedirs(mnt, exist_ok=True)
    text = None
    if subprocess.run(["mount", "-t", "ext4", "-o", "ro,noload", "/dev/disk/by-partlabel/persist", mnt],
                      check=False).returncode == 0:
        try:
            text = hw.read(mnt + "/qca6490/wlan_mac.bin")
        finally:
            subprocess.run(["umount", mnt], check=False)
    addr = factory_address(text)
    print("Wi-Fi address: " + ("from the factory" if addr else "derived from the serial number"), flush=True)
    if not addr:
        addr = fallback_address(hw.read("/sys/devices/soc0/serial_number") or hw.read("/etc/machine-id") or "")
    os.makedirs(os.path.dirname(LINK), exist_ok=True)
    with open(LINK, "w") as f:
        f.write(link_file(addr))


def set_country(cc):
    """The card learns the country only when its driver starts."""
    if cc and re.fullmatch("[A-Z]{2}", cc):
        os.makedirs(os.path.dirname(COUNTRY), exist_ok=True)
        with open(COUNTRY, "w") as f:
            f.write(f"options cfg80211 ieee80211_regdom={cc}\n")


def seed_country(device="/dev/disk/by-partlabel/userdata"):
    """On the very first start the installer's settings are not applied yet. A
    reinstallation over SSH leaves them in a file, one over USB on the partition."""
    try:
        s = state.get(state.VAR, "seed.json")
        if not s:
            with open(device, "rb") as f:
                s = json.loads((seed.unpack(f.read(seed.AREA)) or {})["seed.json"])
        return s["wifi"]["country"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def main():
    set_country(seed_country())
    set_address()
    slot = "b" if "androidboot.slot_suffix=_b" in hw.read("/proc/cmdline", "") else "a"
    mnt, ok = "/run/phonectl/modem", False
    os.makedirs(mnt, exist_ok=True)
    for s in (slot, "a" if slot == "b" else "b"):
        if subprocess.run(["mount", "-t", "vfat", "-o", "ro", f"/dev/disk/by-partlabel/modem_{s}", mnt],
                          check=False).returncode:
            continue
        try:
            ok = collect(mnt, DEST)
        finally:
            subprocess.run(["umount", mnt], check=False)
        if ok:
            break
    result = "in use" if ok else "not found, using Debian's"
    print("Vendor Wi-Fi firmware: " + result, flush=True)
    if ok:                              # otherwise try again at the next start
        state.put(state.VAR, "wifi-firmware", {"result": result})
    return 0


def fall_back():
    """Called when there is no Wi-Fi device long after the start."""
    if not os.path.isdir(DEST):
        return False
    print("Wi-Fi does not start with vendor firmware: using Debian's", flush=True)
    shutil.rmtree(DEST, ignore_errors=True)
    state.put(state.VAR, "wifi-firmware", {"result": "did not work, using Debian's"})
    subprocess.run(["modprobe", "-r", "ath11k_pci"], check=False)
    subprocess.run(["modprobe", "ath11k_pci"], check=False)
    return True


if __name__ == "__main__":
    sys.exit(main())
