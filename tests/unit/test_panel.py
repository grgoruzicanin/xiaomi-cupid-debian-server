import pytest
from phonectl import screen, state, status, tui
from phonectl.buttons import DOWN, POWER, UP, Buttons
from phonectl.config import Config
from phonectl.panel import Panel


@pytest.fixture
def cfg(tmp_path):
    return Config(str(tmp_path / "none"))


def play(b, events, until):
    """events: [(time, key, pressed)]; polls every 10 ms like deadlines would"""
    out, ev, t = [], list(events), 0.0
    while t <= until:
        while ev and ev[0][0] <= t + 1e-9:
            _, k, p = ev.pop(0)
            out += [(round(t, 2), g) for g in b.feed(k, p, t)]
        out += [(round(t, 2), g) for g in b.poll(t)]
        t += 0.01
    return out


def names(x):
    return [g for _, g in x]


def test_tap_and_long_press(cfg):
    assert names(play(Buttons(cfg), [(0, POWER, 1), (0.2, POWER, 0)], 5)) == ["tap"]
    r = play(Buttons(cfg), [(0, POWER, 1), (5, POWER, 0)], 6)
    assert names(r) == ["shutdown"] and 2.95 <= r[0][0] <= 3.05     # no tap on release


def test_volume(cfg):
    assert names(play(Buttons(cfg), [(0, UP, 1), (.1, UP, 0), (.5, DOWN, 1), (.6, DOWN, 0)], 2)) == ["up", "down"]


def test_both_volume_buttons(cfg):
    r = play(Buttons(cfg), [(0, UP, 1), (.3, DOWN, 1), (4, UP, 0), (4.1, DOWN, 0)], 6)
    assert names(r) == ["maintenance"] and 3.25 <= r[0][0] <= 3.35
    assert names(play(Buttons(cfg), [(0, UP, 1), (.1, DOWN, 1), (1, DOWN, 0), (1.1, UP, 0)], 6)) == []


def test_bootloader_combinations_do_nothing(cfg):
    for vol in (UP, DOWN):
        ev = [(0, vol, 1), (.1, POWER, 1), (8, POWER, 0), (8.1, vol, 0)]
        assert "shutdown" not in names(play(Buttons(cfg), ev, 9))
        assert "tap" not in names(play(Buttons(cfg), ev, 9))


def test_no_deadline_when_idle(cfg):
    b = Buttons(cfg)
    assert b.next_deadline() is None
    b.feed(POWER, True, 0)
    assert b.next_deadline() == 3


class FakeScreen:
    on, brightness, lines = False, 30, None

    def check(self):
        pass

    def size(self):
        return 33, 37

    def power(self, on):
        self.on = on

    def step(self, d):
        self.brightness += d

    def draw(self, lines):
        self.lines = lines


@pytest.fixture
def panel(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(state, "RUN", str(tmp_path / "run"))
    monkeypatch.setattr(status, "collect", lambda cpu: SAMPLE)
    now = {"t": 0.0}
    ran = []
    p = Panel(cfg, FakeScreen(), run=lambda *c: ran.append(" ".join(c)), clock=lambda: now["t"])
    p.now, p.ran = now, ran
    return p


def press(p, key, seconds=0.1):
    p.key(key, True)
    end = p.now["t"] + seconds
    while True:
        w = p.tick()
        if w is None or p.now["t"] + w >= end:
            break
        p.now["t"] += max(w, 0.001)
    p.now["t"] = end
    p.key(key, False)
    p.tick()


def test_display_toggles_and_times_out(panel):
    press(panel, POWER)
    assert panel.screen.on and panel.screen.lines
    press(panel, POWER)
    assert not panel.screen.on and panel.tick() is None     # nothing to wake up for
    press(panel, POWER)
    panel.now["t"] += 59
    panel.tick()
    assert panel.screen.on
    panel.now["t"] += 2
    panel.tick()
    assert not panel.screen.on


def test_events_wake_for_a_while_only(panel):
    panel.event(screen.CABLE)
    panel.tick()
    assert panel.screen.on
    panel.now["t"] += 61
    assert panel.tick() is None and not panel.screen.on


def test_loose_cable_does_not_keep_the_display_on(panel):
    lit = 0
    for _ in range(350):            # nearly an hour, every 10 s
        panel.event(screen.CABLE)
        panel.tick()
        lit += panel.screen.on
        panel.now["t"] += 10
    assert lit < 40 and not panel.screen.on
    panel.event(screen.ALERT)       # is shown all the same
    assert panel.screen.on
    panel.now["t"] += 61
    panel.tick()
    panel.event(screen.CABLE)       # and does not lift the limit
    assert not panel.screen.on
    press(panel, POWER)
    press(panel, POWER)
    assert not panel.screen.on
    panel.event(screen.CABLE)
    assert panel.screen.on


def test_alerts_do_not_use_up_the_limit(panel):
    for _ in range(30):
        panel.event(screen.ALERT)
        panel.now["t"] += 61
        panel.tick()
    panel.event(screen.CABLE)
    assert panel.screen.on


def test_wake_message(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "RUN", str(tmp_path))
    screen.wake(screen.ALERT)       # nobody listens
    screen.listen().close()
    with screen.listen() as s:      # also after an unclean end
        for what in (screen.CABLE, screen.ALERT):
            screen.wake(what)
            assert s.recv(16) == what


def test_first_volume_press_only_wakes(panel):
    press(panel, UP)
    assert panel.screen.on and panel.screen.brightness == 30
    press(panel, UP)
    press(panel, DOWN)
    press(panel, DOWN)
    assert panel.screen.brightness == 20


def test_long_press_shuts_down_once(panel):
    press(panel, POWER, 5)
    press(panel, POWER, 5)
    assert panel.ran == ["systemctl --no-block poweroff"]
    assert "SHUTTING DOWN" in "".join(panel.screen.lines)


def test_maintenance_toggles(panel):
    panel.key(UP, True)
    panel.key(DOWN, True)
    panel.now["t"] += 3.1
    panel.tick()
    assert panel.ran == ["systemctl --no-block start phonectl-maintenance.service"] and panel.screen.on


def test_standby_only_starts(panel):
    panel.standby = True
    press(panel, POWER, 5)
    assert panel.ran == []
    press(panel, POWER)
    assert panel.ran == ["systemctl --no-block start phonectl-leave-standby.service"]


SAMPLE = {
    "time": 1766610000, "host": "home-server", "uptime": 93784,
    "battery": {"soc": 62, "status": "Not charging", "current_ma": -12.0, "voltage_mv": 3921.0, "temp": 29.4,
                "cycles": 932, "health": 62, "usb": 1, "wireless": 0, "external": True, "input_mv": 9012.0,
                "input_type": "PD"},
    "temps": {"cpu": 41.2, "pmic": 37.0, "gpu": 38.0, "battery": 29.4},
    "power": {"mode": "hold", "limit_ma": 275, "throttle": 0, "stopping": None, "shutdown_in": None},
    "cpu": 7.3, "load": "0.21", "memory": {"total_kb": 7079000, "used_kb": 1203000},
    "disk": {"total": 236e9, "used": 21e9}, "drives": 1,
    "networks": [
        {"name": "wlp1s0", "up": True, "ip": "192.168.8.104", "ip6": "2001:db8:1234:5678:9abc:def0:1234:5678",
         "rx": 123456789, "tx": 9876543, "signal": -52},
        {"name": "enx001122334455", "up": True, "ip": "192.168.8.105", "ip6": None, "rx": 1, "tx": 2},
        {"name": "wwan0", "up": True, "ip": "10.22.1.9", "ip6": None, "rx": 10000, "tx": 222}],
    "slot": "a", "trial": False}


def test_screen_always_fits(cfg):
    import copy
    empty = copy.deepcopy(SAMPLE)
    empty["battery"] = dict.fromkeys(empty["battery"])
    empty["temps"] = dict.fromkeys(empty["temps"])
    empty.update(power={}, cpu=None, networks=[], memory={"total_kb": 0, "used_kb": 0},
                 disk={"total": 0, "used": 0})
    loss = copy.deepcopy(SAMPLE)
    loss["battery"].update(external=False, usb=0)
    loss["power"].update(shutdown_in=42, mode="battery", throttle=0.5)
    for s in (SAMPLE, empty, loss):
        for w, h in ((33, 37), (67, 75), (24, 20)):
            lines = tui.render(s, cfg, w, h)
            assert len(lines) == h and all(tui.plain_len(x) == w for x in lines)
    assert "POWER LOST, off in 42s" in "".join(tui.render(loss, cfg, 33, 37))
    full = "".join(tui.render(SAMPLE, cfg, 33, 37))
    assert all(x in full for x in ("192.168.8.104", "192.168.8.105", "10.22.1.9", "slot a", "62%"))


def test_maintenance_screen_fits():
    info = {"host": "home-server", "user": "admin", "usb": "172.16.42.1", "remaining": 3500,
            "addresses": [("usb0", "172.16.42.1"), ("wlp1s0", "192.168.8.104")],
            "fingerprint": "SHA256:" + "x" * 43}
    lines = tui.maintenance(info, 33, 37)
    assert len(lines) == 37 and all(tui.plain_len(x) == 33 for x in lines)
    assert "ssh admin@172.16.42.1" in "".join(lines)


def test_font_is_restored_after_a_console_reset(monkeypatch):
    """An update of console-setup once left a status screen in tiny letters."""
    s, size, setups = screen.Screen.__new__(screen.Screen), [(31, 35)], []
    s.cells = size[0]
    monkeypatch.setattr(s, "size", lambda: size[0])
    monkeypatch.setattr(s, "setup", lambda: (setups.append(1), size.__setitem__(0, (31, 35))))
    s.check()
    assert not setups
    size[0] = (133, 148)
    s.check()
    s.check()
    assert len(setups) == 1
