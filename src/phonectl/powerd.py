"""phonectl-powerd: battery as UPS, charging, shutdown on power loss, heat."""
import signal
import socket
import subprocess
import sys
import time
import os

from . import hw, state
from .config import Config
from .power import CHARGE, FIRMWARE, ChargeControl, PowerGuard, ThermalGuard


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


class Daemon:
    REFRESH = 60        # repeat the input limit this often

    def __init__(self, cfg, shutdown=None, clock=time.monotonic):
        self.cfg = cfg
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
        self.backstop = None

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
        b, temps = hw.battery(), hw.temperatures()

        if b["external"] is not None and b["external"] != self.external:
            if self.external is not None or (self.power.armed and not b["external"]):
                log(f"external power {'connected' if b['external'] else 'lost'} at {b['soc']} %")
            self.external = b["external"]
            self.charge.refresh()
            self.backstop = None
        if now - self.refreshed > self.REFRESH:
            self.charge.refresh()
            self.refreshed = now
            self.backstop = None

        mode = self.charge.mode
        limit = self.charge.step(b, dt)
        if self.charge.mode != mode:
            log(f"battery: {self.charge.mode} (was {mode}), {b['soc']} %, {b['temp']} C")
        if limit is not None and b["usb"]:
            self._try("input limit", hw.set_input_limit, limit) or self.charge.refresh()
        want = self.cfg["battery.firmware_backstop"] and self.cfg["battery.charge_stop"] <= 80
        if b["usb"] and self.backstop != want:
            if self._try("firmware charge stop", hw.set_night_charging, want):
                self.backstop = want

        reason = self.power.step(b, now) or self.heat.step(temps, now)
        if self.heat.level != self.level:
            if not self.level or not self.heat.level:
                log(f"thermal throttling {'off' if self.level else 'on'}: {temps}")
            self.level = self.heat.level
            self._try("cpu limit", hw.cap_cpus, self.level, self.policies)
        if reason and not self.stopping:
            self.stopping = reason
            log(f"shutting down: {reason} (battery {b['soc']} %, {b['voltage_mv']} mV, {temps})")
            self.shutdown(reason)

        left = self.power.remaining(now)
        state.put(state.RUN, "power.json", {
            "mode": self.charge.mode, "limit_ma": self.charge.sent, "battery": b, "temps": temps,
            "throttle": round(self.level, 2), "stopping": self.stopping,
            "armed": self.power.armed, "lost_at": self.power.lost_at,
            "shutdown_in": None if left is None else int(left)})
        if self.charge.mode in (CHARGE, FIRMWARE) and self.level == 0:
            return 4.0
        steady = self.charge.avg is not None and abs(self.charge.avg) < 80 and self.level == 0
        return 5.0 if steady else 2.0

    def _try(self, what, func, *args):
        try:
            func(*args)
            return True
        except OSError as e:
            log(f"{what}: {e}")
            return False

    def release(self):
        """Give the charger and the clocks back when we stop."""
        self._try("input limit", hw.set_input_limit, 0)
        self._try("cpu limit", hw.cap_cpus, 0.0, self.policies)

    def poweroff(self, reason):
        state.put(state.VAR, state.REASON, {"reason": reason}, sync=True)
        state.put(state.RUN, state.REASON, {"reason": reason})
        subprocess.run(["systemctl", "--no-block", "poweroff"], check=False)


def main():
    cfg = Config()
    for p in cfg.problems:
        log(f"configuration: {p}")
    d = Daemon(cfg)
    # Signals are waited for instead of handled: they end the pause between two
    # rounds at once, and there are no wake-ups in between.
    signals = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}
    signal.pthread_sigmask(signal.SIG_BLOCK, signals)
    stop = False
    # The charger firmware needs a few seconds after boot
    for _ in range(60):
        if d.firmware_ready():
            break
        notify("STATUS=waiting for the battery firmware")
        got = signal.sigtimedwait(signals, 1)
        if got and got.si_signo != signal.SIGHUP:
            return 0
    else:
        log("the battery firmware does not answer; charging stays with the firmware")
    notify("READY=1")
    log(f"charging between {cfg['battery.charge_start']} and {cfg['battery.charge_stop']} %"
        f" at {cfg['battery.charge_current_ma']} mA")
    try:
        while not stop:
            wait = d.tick()
            notify("WATCHDOG=1")
            got = signal.sigtimedwait(signals, wait)
            if got and got.si_signo == signal.SIGHUP:
                new = Config()
                for p in new.problems:
                    log(f"configuration: {p}")
                cfg.clear()
                cfg.update(new)
                log("configuration reloaded")
            elif got:
                stop = True
    finally:
        d.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
