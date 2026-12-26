"""Recover a stalled Xiaomi 12 USB network gadget after a Type-C reconnect."""
import time
from contextlib import ExitStack

from . import hw

UDC = "a600000.usb"
BIND = "/sys/kernel/config/usb_gadget/phonectl/UDC"
STATE = f"/sys/class/udc/{UDC}/state"
ROLE = f"/sys/class/usb_role/{UDC}-role-switch/role"
POWER = f"/sys/bus/platform/devices/{UDC}/power/"
DELAY = POWER + "autosuspend_delay_ms"
CONTROL = POWER + "control"


def stalled():
    return (hw.read(BIND) == UDC and hw.read(STATE) == "not attached"
            and hw.read(ROLE) == "device"
            and "[device]" in hw.read("/sys/class/typec/port0/data_role", "")
            and hw.read("/sys/class/typec/port0/orientation") in ("normal", "reverse")
            and hw.read_int(hw.USB + "online") == 1)


def rebind():
    if hw.read(BIND) == "" and hw.read(ROLE) == "device":
        hw.write(BIND, UDC)


def recover():
    # Give PD role swaps and normal USB enumeration a chance to finish.
    if hw.read(BIND) != UDC:
        return
    time.sleep(1)
    if not stalled():
        return
    delay = hw.read_int(DELAY)
    control = hw.read(CONTROL)
    if delay is None or control not in ("on", "auto"):
        return

    # The bound NCM gadget keeps DWC3 awake. Runtime suspend/resume
    # reinitializes the PHY without removing the Type-C role switch.
    with ExitStack() as restore:
        hw.write(BIND, "\n")
        restore.callback(rebind)
        hw.write(DELAY, 0)
        restore.callback(hw.write, DELAY, delay)
        hw.write(CONTROL, "auto")
        restore.callback(hw.write, CONTROL, control)
        for _ in range(25):
            if hw.read(POWER + "runtime_status") == "suspended":
                break
            time.sleep(0.02)


if __name__ == "__main__":
    recover()
