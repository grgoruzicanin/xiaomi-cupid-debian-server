"""Collects what the status screen, `phonectl status` and reports show."""
import os
import socket
import struct
import time

from . import hw, state

try:
    import fcntl
except ImportError:             # tests on other systems
    fcntl = None

SHOWN_NET = ("wl", "en", "eth", "usb", "ww", "rmnet", "wg", "tailscale")


class CpuMeter:
    def __init__(self):
        self.last = None

    def percent(self):
        v = [int(x) for x in (hw.read("/proc/stat", "") or "cpu 0 0 0 0 0").split("\n")[0].split()[1:]]
        idle, total = v[3] + (v[4] if len(v) > 4 else 0), sum(v[:8])
        last, self.last = self.last, (idle, total)
        if not last or total <= last[1]:
            return None
        return 100.0 * (1 - (idle - last[0]) / (total - last[1]))


def memory():
    m = {}
    for line in (hw.read("/proc/meminfo", "") or "").split("\n"):
        k, _, v = line.partition(":")
        m[k] = int(v.split()[0]) if v.split() else 0
    total = m.get("MemTotal", 0)
    return {"total_kb": total, "used_kb": total - m.get("MemAvailable", total)}


def ipv4(name):
    if fcntl is None:
        return None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            r = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name[:15].encode()))
            return socket.inet_ntoa(r[20:24])
        except OSError:
            return None


def ipv6():
    out = {}
    for line in (hw.read("/proc/net/if_inet6", "") or "").split("\n"):
        f = line.split()
        if len(f) == 6 and f[3] == "00":        # global scope
            addr = socket.inet_ntop(socket.AF_INET6, bytes.fromhex(f[0]))
            if not addr.startswith("fd") or f[5] not in out:
                out[f[5]] = addr
    return out


def networks():
    out, six = [], ipv6()
    for p in hw.paths("/sys/class/net/*"):
        name = os.path.basename(p)
        if not name.startswith(SHOWN_NET):
            continue
        if name.startswith("rmnet_ipa"):        # carrier of the modem links, never has an address
            continue
        up = hw.read(p + "/operstate") in ("up", "unknown")
        addr = ipv4(name) if up else None
        out.append({"name": name, "up": up, "ip": addr, "ip6": six.get(name) if up else None,
                    "rx": hw.read_int(p + "/statistics/rx_bytes", 0),
                    "tx": hw.read_int(p + "/statistics/tx_bytes", 0)})
    return out


def wifi_signal(name):
    for line in (hw.read("/proc/net/wireless", "") or "").split("\n"):
        if line.strip().startswith(name + ":"):
            try:
                return int(float(line.split()[3]))
            except (IndexError, ValueError):
                return None
    return None


def disk(path="/"):
    try:
        s = os.statvfs(path)
        return {"total": s.f_blocks * s.f_frsize, "used": (s.f_blocks - s.f_bfree) * s.f_frsize}
    except (OSError, AttributeError):
        return {"total": 0, "used": 0}


def external_drives():
    n = 0
    for p in hw.paths("/sys/block/sd*"):
        if "/usb" in os.path.realpath(hw.ROOT + p):
            n += 1
    return n


def uptime():
    try:
        return float(hw.read("/proc/uptime", "0").split()[0])
    except (ValueError, IndexError):
        return 0.0


def collect(cpu):
    power = state.get(state.RUN, "power.json")
    nets = networks()
    for n in nets:
        if n["name"].startswith("wl"):
            n["signal"] = wifi_signal(n["name"])
    boot = state.get(state.RUN, "boot.json")
    return {
        "time": time.time(), "host": socket.gethostname(), "uptime": uptime(),
        "battery": hw.battery(), "temps": hw.temperatures(), "power": power, "cpu": cpu.percent(),
        "load": (hw.read("/proc/loadavg", "0") or "0").split()[0], "memory": memory(), "disk": disk(),
        "drives": external_drives(), "networks": nets, "slot": boot.get("slot"), "trial": boot.get("trial", False),
    }
