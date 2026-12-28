"""phonectl-powerd: battery as UPS, charging, shutdown on power loss, heat."""
import signal
import socket
import subprocess
import sys
import time
import os

from . import hw, state
from .config import Config
from .power import CHARGE, FIRMWARE, ChargeControl, PowerGuard, ThermalGuard, last_seconds
from .screen import ALERT, CABLE, wake

try:
    import fcntl
except ImportError:             # tests on other systems
    fcntl = None


def log(msg):
    print(msg, flush=True)


def notify(msg):
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        try:
            s.sendto(msg.encode(), "\0" + addr[1:] if addr[0] == "@" else addr)
        except OSError:
            pass


class Uevents:
    """Kernel messages about chargers and the USB port, announced by SIGIO."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15)     # NETLINK_KOBJECT_UEVENT
        self.sock.bind((0, 1))
        fcntl.fcntl(self.sock, fcntl.F_SETOWN, os.getpid())
        fcntl.fcntl(self.sock, fcntl.F_SETFL, os.O_NONBLOCK | os.O_ASYNC)

    def relevant(self):
        """Read all that is waiting: was any of it about power or the port?"""
        found = False
        while True:
            try:
                fields = self.sock.recv(16384).split(b"\0")
            except BlockingIOError:
                return found
            except OSError:             # messages were lost
                return True
            found = found or b"SUBSYSTEM=power_supply" in fields or b"SUBSYSTEM=typec" in fields


class Daemon:
    REFRESH = 60        # repeat the input limit this often
    SETTLE = 10         # without power for this long: not just a loose cable

    def __init__(self, cfg, shutdown=None, clock=time.monotonic, wake=wake):
        self.cfg = cfg
        self.wake = wake
        self.clock = clock
        self.charge = ChargeControl(cfg)
        # /run survives daemon restarts but not a new boot.
        previous = state.get(state.RUN, "power.json")
        self.power = PowerGuard(cfg, armed=previous.get("armed", False), lost_at=previous.get("lost_at"))
        self.heat = ThermalGuard(cfg)
        self.shutdown = shutdown or self.poweroff
        self.policies = hw.cpu_policies()
        self.level = 0.0
        self.stopping = None
        self.last = None
        self.refreshed = 0.0
        self.external = None
        self.cable = None
        self.unplugged = None       # since when there is no external power
        self.warned = set()         # alerts shown since then
        self.backstop = None
        self.inhibit = None         # charging is switched off; None = not told yet
        self.no_switch = False      # and that failed

    def replugged(self):
        cable = hw.cable()
        return cable is not None and cable != self.cable

    def run_on_battery(self):
        """Asked for with the volume button or `phonectl run-on-battery`."""
        if not self.stopping and self.power.run_on_battery():
            log("countdown cancelled: running on battery until external power returns")

    def firmware_ready(self):
        external = hw.battery()["external"]
        if external:
            # Power may disappear before the first tick. A reconnect also
            # cancels any countdown restored after a daemon restart.
            self.power.connected()
        return external is not None

    def tick(self):
        """One round. Returns the seconds to wait before the next one."""
        now = self.clock()
        dt = 0.0 if self.last is None else min(now - self.last, 30.0)
        self.last = now
        cable = hw.cable()              # first: a change after this is seen next time
        b, temps = hw.battery(), hw.temperatures()
        show = None                     # turn the display on: CABLE or ALERT
        if cable is not None:
            if self.cable is not None and cable != self.cable:
                show = CABLE
            self.cable = cable

        if b["external"] is not None and b["external"] != self.external:
            if self.external is not None or (self.power.armed and not b["external"]):
                log(f"external power {'connected' if b['external'] else 'lost'} at {b['soc']} %")
                show = CABLE
            self.external = b["external"]
            self.charge.refresh()
            self.backstop = self.inhibit = None
        if now - self.refreshed > self.REFRESH:
            self.charge.refresh()
            self.refreshed = now
            self.backstop = self.inhibit = None

        mode, switch = self.charge.mode, self.charge.switch
        limit = self.charge.step(b, dt)
        if switch and b["external"] and not self.charge.switch:
            log("the battery is charged although charging is off: holding it with the input limit")
        if self.charge.mode != mode:
            log(f"battery: {self.charge.mode} (was {mode}), {b['soc']} %, {b['temp']} C")
        # Off before the input limit rises, on after it has been lowered
        if self.charge.inhibit and not self.charging(False):
            limit = self.charge.step(b, 0.0)
        if limit is not None and b["usb"]:
            self._try("input limit", hw.set_input_limit, limit) or self.charge.refresh()
        want = self.cfg["battery.firmware_backstop"] and self.cfg["battery.charge_stop"] <= 80
        if b["usb"] and self.backstop != want:
            if self._try("firmware charge stop", hw.set_night_charging, want):
                self.backstop = want
        if b["external"] and not self.charge.inhibit:
            self.charging(True)

        reason = self.power.step(b, now) or self.heat.step(temps, now)
        if self.alerts(b, now):
            show = ALERT
        if self.heat.level != self.level:
            if not self.level or not self.heat.level:
                log(f"thermal throttling {'off' if self.level else 'on'}: {temps}")
            self.level = self.heat.level
            self._try("cpu limit", hw.cap_cpus, self.level, self.policies)
        stop = reason and not self.stopping
        if stop:
            self.stopping = reason
            show = ALERT
            log(f"shutting down: {reason} (battery {b['soc']} %, {b['voltage_mv']} mV, {temps})")

        left = self.power.remaining(now)
        state.put(state.RUN, "power.json", {
            "mode": self.charge.mode, "limit_ma": self.charge.sent, "battery": b, "temps": temps,
            "throttle": round(self.level, 2), "stopping": self.stopping,
            "armed": self.power.armed, "lost_at": self.power.lost_at,
            "shutdown_in": None if left is None else int(left),
            "shutdown_at": None if left is None else now + left})
        if show:                        # after the state, so that the display shows it
            self.wake(show)
        if stop:
            self.shutdown(reason)
        return self.pace(b, left)

    def pace(self, b, left):
        """Seconds until the next round."""
        wait = self.interval(b)
        if left is not None and left > self.cfg["display.countdown"]:     # turn the display on in time
            wait = min(wait, max(0.1, left - self.cfg["display.countdown"]))
        return wait

    def interval(self, b):
        if self.charge.mode in (CHARGE, FIRMWARE) and self.level == 0:
            return 4.0
        if self.charge.inhibit and self.level == 0:
            return 5.0
        steady = self.charge.avg is not None and abs(self.charge.avg) < 80 and self.level == 0
        return 5.0 if steady else 2.0

    def alerts(self, b, now):
        """Is there a warning to show? Each comes once per outage, and only when
        the outage lasts: a loose cable must not keep the display on."""
        if b["external"]:
            self.unplugged = None
            self.warned.clear()
        elif b["external"] is False and self.unplugged is None:
            self.unplugged = now
        if self.unplugged is None or now - self.unplugged < self.SETTLE:
            return False
        due = set()
        if self.power.lost_at is not None:
            due.add("countdown")
            if last_seconds(self.power.remaining(now), self.cfg):
                due.add("last seconds")
        if b["soc"] is not None and b["soc"] <= self.cfg["power.emergency_level"] + 5:
            due.add("low")              # last chance to connect a charger
        new = due - self.warned
        self.warned |= new
        return bool(new)

    def _try(self, what, func, *args):
        try:
            func(*args)
            return True
        except OSError as e:
            log(f"{what}: {e}")
            return False

    def charging(self, on):
        """Switch charging on or off. Without that switch the input limit has to do."""
        if self.inhibit == (not on):
            return True
        self.inhibit = not on           # failed or not: the next attempt comes with the next refresh
        try:
            hw.set_charging(on)
        except OSError as e:
            if not self.no_switch:
                log(f"charging cannot be switched off, holding with the input limit: {e}")
            self.no_switch, self.charge.switch = True, False
            return False
        self.no_switch = False
        return True

    def release(self):
        """Leave a phone that runs from USB when we stop. A resting battery stays at
        rest, or every restart would charge it a little; the kernel switches charging
        on again when the system goes down."""
        if self.charge.mode != FIRMWARE:
            self._try("charging", hw.set_charging, False)
        self._try("input limit", hw.set_input_limit, 0)
        self._try("cpu limit", hw.cap_cpus, 0.0, self.policies)

    def poweroff(self, reason):
        state.put(state.VAR, state.REASON, {"reason": reason}, sync=True)
        state.put(state.RUN, state.REASON, {"reason": reason})
        subprocess.run(["systemctl", "--no-block", "poweroff"], check=False)


def pause(d, events, signals, seconds):
    """Wait for the next round: a signal, or None when it is time or the cable changed."""
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        got = signal.sigtimedwait(signals | {signal.SIGIO}, left)
        if not got or got.si_signo != signal.SIGIO:
            return got
        if events.relevant() and d.replugged():
            return None
    return None


def main():
    cfg = Config()
    for p in cfg.problems:
        log(f"configuration: {p}")
    d = Daemon(cfg)
    # Signals are waited for instead of handled: they end the pause between two
    # rounds at once. In between only messages from the kernel wake us up.
    signals = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGUSR1}
    signal.pthread_sigmask(signal.SIG_BLOCK, signals | {signal.SIGIO})
    stop = False
    # The charger firmware needs a few seconds after boot
    for _ in range(60):
        if d.firmware_ready():
            break
        notify("STATUS=waiting for the battery firmware")
        got = signal.sigtimedwait(signals, 1)
        if got and got.si_signo in (signal.SIGTERM, signal.SIGINT):
            return 0
    else:
        log("the battery firmware does not answer; charging stays with the firmware")
    notify("READY=1")
    log(f"charging between {cfg['battery.charge_start']} and {cfg['battery.charge_stop']} %"
        f" at {cfg['battery.charge_current_ma']} mA")
    try:
        events = Uevents()
    except OSError as e:
        events = None           # then no SIGIO either: cable changes are seen in the next round
        log(f"kernel events: {e}")
    try:
        while not stop:
            wait = d.tick()
            notify("WATCHDOG=1")
            got = pause(d, events, signals, wait)
            if got and got.si_signo == signal.SIGHUP:
                new = Config()
                for p in new.problems:
                    log(f"configuration: {p}")
                cfg.clear()
                cfg.update(new)
                log("configuration reloaded")
            elif got and got.si_signo == signal.SIGUSR1:
                d.run_on_battery()
            elif got:
                stop = True
    finally:
        d.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
