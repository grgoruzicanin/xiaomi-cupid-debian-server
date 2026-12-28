"""Decisions about charging, power loss and heat. No I/O: see powerd.py.

The PMIC charger feeds the system from the USB input first. Between the
thresholds charging is switched off in the charger: the battery rests and only
helps out when the server needs more than the input gives.

While charging the firmware accepts no charging current, only an input limit.
Whatever that limit leaves over charges the battery, so it is steered until the
battery current is what we want. A kernel or phone without the switch is held
the same way, at a battery current of zero.
"""

CHARGE, HOLD, FIRMWARE, BATTERY, UNKNOWN = "charge", "hold", "firmware", "battery", "unknown"
LIMIT_MIN, LIMIT_STEP = 100, 25
SETTLE = 600        # s: load pulls the voltage and the estimated charge down, a rested battery recovers
LEAK_MA, LEAK_SECONDS = 100, 90     # charged this long although switched off: the switch does not work


class ChargeControl:
    """step() returns the input limit in mA to set, 0 = firmware default,
    None = leave it alone. `inhibit` tells whether charging is to be switched off."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.mode = UNKNOWN
        self.charging = False       # between the thresholds: which way we came
        self.rested = 0.0           # seconds on external power
        self.switch = True          # charging can be switched off
        self.leak = 0.0             # seconds charged although switched off
        self.limit = None           # what the loop wants, float
        self.sent = None
        self.avg = None
        self.drift_mah = 0.0        # charge moved since the hold began

    @property
    def inhibit(self):
        return self.mode == HOLD and self.switch

    def step(self, b, dt):
        cfg = self.cfg
        soc, ma, mv = b["soc"], b["current_ma"], b["voltage_mv"]
        if b["external"] is None or soc is None or ma is None:
            return self._enter(UNKNOWN)
        if not b["external"]:
            self.charging, self.rested, self.switch = False, 0.0, True
            return self._enter(BATTERY)
        self.rested += dt
        # Nearly empty: let the firmware charge as it sees fit
        if soc <= cfg["power.emergency_level"] + 2 or (mv and mv < cfg["power.emergency_voltage_mv"] + 150):
            self.charging = True
            return self._enter(FIRMWARE, 0)

        if soc <= cfg["battery.charge_start"] and self.rested >= SETTLE:
            self.charging = True
        elif soc >= cfg["battery.charge_stop"]:
            self.charging = False
        temp = b["temp"]
        hot = temp is not None and temp >= cfg["battery.charge_max_temp"]
        cold = temp is not None and temp < cfg["battery.charge_min_temp"]
        mode = CHARGE if self.charging and not hot and not cold else HOLD
        if mode != self.mode:
            self.drift_mah = self.leak = 0.0
            self.avg = None
            if self.limit is None:
                self.limit = 500.0
            self.mode = mode
        if self.inhibit:
            self.leak = self.leak + dt if ma > LEAK_MA else 0.0
            if self.leak < LEAK_SECONDS:
                self.limit = None   # start gently when charging begins
                return self._send(cfg["battery.input_limit_max_ma"])
            self.switch = False
            self.limit = 500.0
        elif self.limit is None:
            self.limit = 500.0

        self.avg = ma if self.avg is None else self.avg + 0.5 * (ma - self.avg)
        if mode == CHARGE:
            goal, slack = float(cfg["battery.charge_current_ma"]), 60
        else:
            # Aim at zero and give back what drifted in or out, so that a
            # small measuring error cannot fill or drain the battery over days
            self.drift_mah += ma * dt / 3600
            self.drift_mah = max(-100.0, min(100.0, self.drift_mah))
            goal, slack = max(-60.0, min(60.0, -self.drift_mah * 6)), 40
        err = goal - self.avg
        if abs(err) > slack:
            vin = b["input_mv"] or 5000
            per_ma = max(0.8, vin * 0.9 / max(mv or 3800, 3000))
            # Load rises faster than it may drain the battery: catch up quickly
            gain = 0.8 if err > 200 else 0.45
            self.limit += gain * err / per_ma
        self.limit = max(LIMIT_MIN, min(cfg["battery.input_limit_max_ma"], self.limit))
        return self._send(int(round(self.limit / LIMIT_STEP) * LIMIT_STEP))

    def refresh(self):
        """Forget what was sent: the firmware may have dropped it."""
        self.sent = None

    def _enter(self, mode, limit=None):
        if mode != self.mode:
            self.mode, self.limit, self.avg, self.drift_mah = mode, None, None, 0.0
            self.sent = None
        return None if limit is None else self._send(limit)

    def _send(self, limit):
        if limit == self.sent:
            return None
        self.sent = limit
        return limit


class PowerGuard:
    """Decides when to shut down. step() returns None or a reason."""

    EMPTY_READINGS, EMPTY_SECONDS = 3, 4    # both: cable changes cause extra readings at once

    def __init__(self, cfg, *, armed=False, lost_at=None):
        self.cfg = cfg
        self.armed = armed
        self.lost_at = lost_at
        self.low = 0                # readings in a row with an empty battery
        self.low_since = None

    def connected(self):
        self.armed = True
        self.lost_at = None

    def run_on_battery(self):
        """Cancel the countdown, as if started on battery: the next one needs
        external power first. Returns whether there was one."""
        if self.lost_at is None:
            return False
        self.armed, self.lost_at = False, None
        return True

    def step(self, b, now):
        cfg, ext = self.cfg, b["external"]
        soc, ma, mv = b["soc"], b["current_ma"], b["voltage_mv"]

        # An empty battery ends it regardless of any timer. On external power
        # only when the supply is too weak and the battery still drains.
        draining = ext is False or (ma is not None and ma < -20)
        empty = (soc is not None and soc <= cfg["power.emergency_level"]) or \
                (mv is not None and mv < cfg["power.emergency_voltage_mv"])
        if empty and draining:
            self.low += 1
            if self.low_since is None:
                self.low_since = now
            # not a single bad reading or a short dip
            if self.low >= self.EMPTY_READINGS and now - self.low_since >= self.EMPTY_SECONDS:
                return "battery-empty"
        else:
            self.low, self.low_since = 0, None

        if cfg["power.shutdown_delay"] == "never":
            self.lost_at = None     # a delay set later counts from then on
            if ext:
                self.connected()
            return None
        if ext is None:             # firmware silent: keep a running timer
            return self._expired(now)
        if ext:
            self.connected()
            return None
        # Starting on battery is not a power failure.
        if self.armed and self.lost_at is None:
            self.lost_at = now
        return self._expired(now)

    def _expired(self, now):
        left = self.remaining(now)
        return "power-loss" if left is not None and left <= 0 else None

    def remaining(self, now):
        if self.lost_at is None or self.cfg["power.shutdown_delay"] == "never":
            return None
        return max(0.0, self.lost_at + self.cfg["power.shutdown_delay"] - now)


def last_seconds(left, cfg):
    """Is the shutdown so close that the display shows nothing but the countdown?"""
    return left is not None and cfg["display.countdown"] > 0 and left <= cfg["display.countdown"]


class ThermalGuard:
    """Throttle level 0..1 and, if heat stays dangerous, a shutdown."""

    PARTS = ("cpu", "pmic", "battery")

    def __init__(self, cfg):
        self.cfg = cfg
        self.level = 0.0
        self.over_since = {}

    def step(self, temps, now):
        worst = -100.0
        for part in self.PARTS:
            t = temps.get(part)
            if t is None:
                self.over_since.pop(part, None)
                continue
            worst = max(worst, t - self.cfg[f"thermal.{part}_throttle"])
            if t >= self.cfg[f"thermal.{part}_shutdown"]:
                since = self.over_since.setdefault(part, now)
                if now - since >= self.cfg["thermal.shutdown_after"]:
                    return "overheat"
            else:
                self.over_since.pop(part, None)
        # Quick to slow down, slow to speed up again, and never resting below a
        # limit: load that lasts ends up close to the limit, not far under it.
        if worst > 0:
            self.level = min(1.0, self.level + 0.02 + 0.02 * min(worst, 10))
        else:
            self.level = max(0.0, self.level - 0.004 * min(-worst, 10))
        return None


def cool_enough(temps, limit):
    """After an overheat shutdown: may the server start again?"""
    known = [temps.get(p) for p in ("cpu", "pmic", "battery")]
    known = [t for t in known if t is not None]
    return bool(known) and max(known) < limit


def charged_enough(b, cfg):
    """After an empty battery: is there a reserve again, so that a weak supply
    does not lead to an endless series of starts and shutdowns?"""
    return b["soc"] is not None and b["soc"] >= cfg["power.emergency_level"] + 5
