"""Access to the hardware through sysfs. PHONECTL_SYSROOT redirects it for tests."""
import glob
import os

from . import device

ROOT = os.environ.get("PHONECTL_SYSROOT", "")
PSY = "/sys/class/power_supply/"
BAT = PSY + "qcom-battmgr-bat/"
USB = PSY + "qcom-battmgr-usb/"
WLS = PSY + "qcom-battmgr-wls/"
CPUFREQ = "/sys/devices/system/cpu/cpufreq/"
PMIC_ZONES = ("pm8350-thermal", "pm8350b-thermal", "pm8350c-thermal", "pm8450-thermal", "pmr735a-thermal")


def read(path, default=None):
    # Dozens of these files are read every few seconds: without Python's file
    # objects that takes a fraction of the processor time.
    try:
        fd = os.open(ROOT + path, os.O_RDONLY | os.O_CLOEXEC)
        try:
            data = b""
            while chunk := os.read(fd, 65536):
                data += chunk
        finally:
            os.close(fd)
    except OSError:
        return default
    return data.decode("utf-8", "replace").strip("\x00\n ")


def read_int(path, default=None):
    try:
        return int(read(path))
    except (TypeError, ValueError):
        return default


def write(path, value):
    with open(ROOT + path, "w", encoding="ascii") as f:
        f.write(str(value))


def paths(pattern):
    return [p[len(ROOT):] for p in sorted(glob.glob(ROOT + pattern))]


def _scaled(path, div):
    v = read_int(path)
    return None if v is None else v / div


def battery():
    """Battery and external power. Currents in mA, positive = charging."""
    usb = read_int(USB + "online")
    wls = read_int(WLS + "online")
    return {
        "soc": read_int(BAT + "capacity"),
        "status": read(BAT + "status"),
        "current_ma": _scaled(BAT + "current_now", 1000),
        "voltage_mv": _scaled(BAT + "voltage_now", 1000),
        "temp": _scaled(BAT + "temp", 10),
        "cycles": read_int(BAT + "cycle_count"),
        "health": read_int(BAT + "state_of_health"),
        "usb": usb,
        "wireless": wls,
        # None = unknown: the charger firmware is not answering (yet)
        "external": None if usb is None and wls is None else bool(usb or wls),
        "input_mv": _scaled(USB + "voltage_now", 1000),
        "input_type": _selected(read(USB + "usb_type", "")),
    }


def cable():
    """What is connected: USB power, wireless power, anything in the USB port.
    None while the charger firmware is not answering."""
    usb, wls = read_int(USB + "online"), read_int(WLS + "online")
    if usb is None and wls is None:
        return None
    return bool(usb), bool(wls), os.path.exists(ROOT + "/sys/class/typec/port0-partner")


def _selected(text):
    for w in text.split():
        if w.startswith("["):
            return w.strip("[]")
    return ""


def set_input_limit(ma):
    """USB input current limit; 0 gives control back to the firmware."""
    write(USB + "input_current_limit", int(ma) * 1000)


def set_charging(on):
    """Off: the battery is not charged, the system keeps running from USB."""
    want = "auto" if on else "inhibit-charge"
    write(USB + "charge_behaviour", want)
    if ROOT == "" and _selected(read(USB + "charge_behaviour", "")) != want:
        raise OSError(f"the charger did not accept {want}")


def set_night_charging(on):
    write(USB + "night_charging", int(on))


_zones = {}


def temperatures(*, battery_temp=None):
    """Hottest CPU and PMIC sensor and the battery, in degrees Celsius."""
    if not _zones:
        for z in paths("/sys/class/thermal/thermal_zone*"):
            name = read(z + "/type", "")
            if name.startswith("cpu"):
                _zones.setdefault("cpu", []).append(z)
            elif name in PMIC_ZONES:
                _zones.setdefault("pmic", []).append(z)
            elif name.startswith("gpu"):
                _zones.setdefault("gpu", []).append(z)
    out = {}
    for part in ("cpu", "pmic", "gpu"):
        vals = [read_int(z + "/temp") for z in _zones.get(part, [])]
        vals = [v / 1000 for v in vals if v is not None and -40000 < v < 200000]
        out[part] = max(vals) if vals else None
    out["battery"] = _scaled(BAT + "temp", 10) if battery_temp is None else battery_temp
    return out


def cpu_policies():
    """{policy path: available frequencies ascending}"""
    out = {}
    for p in paths(CPUFREQ + "policy*"):
        freqs = read(p + "/scaling_available_frequencies", "")
        freqs = sorted(int(f) for f in freqs.split())
        if freqs:
            out[p] = freqs
    return out


def cap_cpus(level, policies):
    """Limit CPU clocks. level 0 = no limit, 1.0 = lowest useful clock."""
    for p, freqs in policies.items():
        if not read(p + "/affected_cpus", ""):
            continue                    # its cores are asleep (off mode): empty or not readable
        idx = round((len(freqs) - 1) * (1 - min(max(level, 0.0), 1.0) * 0.85))
        write(p + "/scaling_max_freq", freqs[idx])


def machine_matches():
    return device.COMPATIBLE in (read("/proc/device-tree/compatible", "") or "").split("\x00")
