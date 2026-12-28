"""A phone made of numbers: NVDC charger, battery, load, adapter."""


class Phone:
    def __init__(self, soc=60.0, load_mw=1500, adapter_mw=18000, vin=9000, capacity_mah=3231, offset_ma=0, switch=True,
                 leaks=False):
        self.soc, self.load_mw, self.adapter_mw, self.vin = soc, load_mw, adapter_mw, vin
        self.cap = capacity_mah
        self.limit = 0              # 0: firmware default, fast charging
        self.switch = switch        # charging can be switched off
        self.leaks = leaks          # that is accepted, but it does not help
        self.inhibit = False
        self.external = True
        self.temp = 30.0
        self.offset = offset_ma     # error of the current sensor
        self.ma = 0.0

    @property
    def mv(self):
        return 3450 + 8.5 * self.soc

    def run(self, dt):
        if self.external:
            lim = self.limit or 1950
            lim = max(100, lim // 50 * 50)          # hardware step
            p_in = min(lim * self.vin / 1000, self.adapter_mw) * 0.9
        else:
            p_in = 0
        ma = (p_in - self.load_mw) / self.mv * 1000
        if self.soc >= 100 or self.inhibit and not self.leaks:
            ma = min(ma, 0)
        self.ma = ma
        self.soc = max(0.0, min(100.0, self.soc + ma * dt / 3600 / self.cap * 100))

    def reading(self):
        return {"soc": int(self.soc), "status": "", "current_ma": self.ma + self.offset, "voltage_mv": self.mv,
                "temp": self.temp, "external": self.external, "usb": int(self.external), "input_mv": self.vin}


def simulate(phone, control, hours, dt=4.0, each=None):
    log = []
    t = 0.0
    while t < hours * 3600:
        phone.run(dt)
        if each:
            each(phone, t)
        out = control.step(phone.reading(), dt)
        if control.inhibit and not phone.switch:        # as powerd does when switching fails
            control.switch = False
            out = control.step(phone.reading(), 0.0)
        phone.inhibit = control.inhibit
        if out is not None and phone.external:
            phone.limit = out
        log.append((t, phone.soc, phone.ma, control.mode))
        t += dt
    return log
