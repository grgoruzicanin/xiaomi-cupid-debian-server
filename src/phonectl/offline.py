"""Keeps an unattended server reachable.

- NetworkManager gives up for good after one failed Wi-Fi login (it wants to
  ask somebody for a new password). A router that restarts at the wrong moment
  is enough for that, so saved Wi-Fi networks are tried again here.
- When there is no network for a while after boot, maintenance mode opens once.
"""
import subprocess
import sys
import time

from . import status, update, wifi
from .config import Config

INTERVAL = 60


def nmcli(*args):
    r = subprocess.run(["nmcli", *args], capture_output=True, text=True, check=False)
    return r.stdout if r.returncode == 0 else ""


def rows(text):
    return [line.split(":") for line in text.splitlines() if line]


def idle_wifi(devices):
    """Wi-Fi devices that are ready but not connected."""
    return [r[0] for r in rows(devices) if len(r) == 3 and r[1] == "wifi" and r[2] == "disconnected"]


def candidates(connections):
    """Saved Wi-Fi networks that should connect by themselves, best first."""
    found = [r for r in rows(connections) if len(r) == 4 and r[1] == "802-11-wireless" and r[2] == "yes"]
    return [r[0] for r in sorted(found, key=lambda r: -int(r[3]))]


def retry():
    for dev in idle_wifi(nmcli("-t", "-f", "DEVICE,TYPE,STATE", "device")):
        # "nmcli device disconnect" switches this off: then it is on purpose
        if nmcli("-g", "GENERAL.AUTOCONNECT", "device", "show", dev).strip() != "yes":
            continue
        for uuid in candidates(nmcli("-t", "-f", "UUID,TYPE,AUTOCONNECT,AUTOCONNECT-PRIORITY", "connection")):
            if nmcli("--wait", "40", "connection", "up", uuid, "ifname", dev):
                print(f"{dev}: connected again", flush=True)
                break


def online():
    return update.online() or any(n["ip"] and not n["name"].startswith("usb") for n in status.networks())


def main():
    start, rescue = time.monotonic(), Config()["maintenance.offline_rescue"]
    checked_card = False
    while True:
        time.sleep(INTERVAL)
        if online():
            rescue = 0
        elif rescue and time.monotonic() - start >= rescue:
            print(f"no network for {rescue} s after boot: starting maintenance mode", flush=True)
            subprocess.run(["systemctl", "--no-block", "start", "phonectl-maintenance.service"], check=False)
            rescue = 0
        if not checked_card:
            checked_card = True
            if not any(r[1] == "wifi" for r in rows(nmcli("-t", "-f", "DEVICE,TYPE", "device")) if len(r) == 2):
                wifi.fall_back()
        retry()


if __name__ == "__main__":
    sys.exit(main())
