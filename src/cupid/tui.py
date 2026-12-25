"""The status screen: status dict in, coloured text lines out."""
import time

RESET, BOLD, DIM = "\033[0m", "\033[1m", "\033[2m"
RED, GREEN, YELLOW, BLUE, CYAN, GREY = ("\033[31m", "\033[32m", "\033[33m", "\033[34m", "\033[36m", "\033[90m")

MODES = {"charge": "charging slowly", "hold": "on USB power, holding", "firmware": "charging (firmware)",
         "battery": "on battery", "unknown": "no battery data"}


def plain_len(s):
    n, i = 0, 0
    while i < len(s):
        if s[i] == "\033":
            i = s.index("m", i) + 1
        else:
            n += 1
            i += 1
    return n


def fit(s, width):
    """Cut to width without breaking colour codes, pad with spaces."""
    out, n, i = [], 0, 0
    while i < len(s) and n < width:
        if s[i] == "\033":
            j = s.index("m", i) + 1
            out.append(s[i:j])
            i = j
        else:
            out.append(s[i])
            n += 1
            i += 1
    return "".join(out) + RESET + " " * (width - n)


def size(n):
    for unit in ("B", "K", "M", "G"):
        if n < 1000:
            return f"{n:.0f}{unit}" if n >= 10 or unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}T"


def duration(s):
    s = int(s)
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return f"{d}d {h}h {m}m" if d else f"{h}h {m}m" if h else f"{m}m {s % 60}s"


def bar(pct, width, colour):
    n = 0 if pct is None else round(max(0, min(100, pct)) / 100 * width)
    return colour + "#" * n + GREY + "-" * (width - n) + RESET


def grade(v, warn, bad):
    return GREY if v is None else RED if v >= bad else YELLOW if v >= warn else GREEN


def num(v, fmt="{:.0f}"):
    return "--" if v is None else fmt.format(v)


def render(s, cfg, width, height):
    """List of exactly `height` strings, each `width` characters wide."""
    out = []

    def head(title):
        out.append("")
        out.append(f"{CYAN}{BOLD}{title}{RESET} {GREY}" + "-" * max(0, width - len(title) - 1))

    def row(label, text):
        out.append(f"{GREY}{label:<8}{RESET}{text}")

    clock = time.strftime("%H:%M", time.localtime(s["time"]))
    name = s["host"][:max(4, width - 7)]
    out.append(f"{BOLD}{name}{RESET}" + " " * max(1, width - len(name) - 5) + clock)

    b, p, left = s["battery"], s["power"], s["power"].get("shutdown_in")
    head("POWER")
    soc = b["soc"]
    col = GREY if soc is None else RED if soc <= cfg["power.emergency_level"] + 5 else \
        YELLOW if soc < cfg["battery.charge_start"] - 5 else GREEN
    row("Battery", f"{col}{BOLD}{num(soc)}%{RESET} " + bar(soc, width - 14, col))
    if p.get("stopping"):
        row("State", f"{RED}{BOLD}SHUTTING DOWN")
    elif left is not None:
        row("State", f"{RED}{BOLD}POWER LOST, off in {left}s")
    else:
        row("State", MODES.get(p.get("mode"), "starting"))
    if b["current_ma"] is not None and b["voltage_mv"] is not None:
        row("Flow", f"{b['current_ma']:+.0f} mA at {b['voltage_mv'] / 1000:.2f} V")
    if b["external"]:
        kind = "wireless" if not b["usb"] else b["input_type"] or "USB"
        row("Input", f"{kind} {num(b['input_mv'] and b['input_mv'] / 1000, '{:.1f}')} V")
    elif b["external"] is False:
        row("Input", f"{YELLOW}none")

    t = s["temps"]
    head("TEMPERATURE")
    cells = []
    for key, label, warn, bad in (("cpu", "CPU", "cpu_throttle", "cpu_shutdown"),
                                  ("pmic", "PMIC", "pmic_throttle", "pmic_shutdown"),
                                  ("battery", "Bat", "battery_throttle", "battery_shutdown")):
        v = t.get(key)
        cells.append(f"{GREY}{label}{RESET} {grade(v, cfg['thermal.' + warn] - 5, cfg['thermal.' + bad] - 5)}"
                     f"{num(v)}C{RESET}")
    out.append("  ".join(cells))
    if p.get("throttle"):
        out.append(f"{YELLOW}throttled {p['throttle'] * 100:.0f} %")

    head("SYSTEM")
    cpu, m, d = s["cpu"], s["memory"], s["disk"]
    w = width - 14
    row("CPU", f"{num(cpu):>3}% " + bar(cpu, w, grade(cpu, 70, 90)))
    mp = 100 * m["used_kb"] / m["total_kb"] if m["total_kb"] else None
    row("Memory", f"{num(mp):>3}% " + bar(mp, w, grade(mp, 75, 90)))
    dp = 100 * d["used"] / d["total"] if d["total"] else None
    row("Storage", f"{num(dp):>3}% " + bar(dp, w, grade(dp, 80, 92)))
    row("", f"{size(d['used'])} of {size(d['total'])} used")
    row("Load", f"{s['load']}   {GREY}up{RESET} {duration(s['uptime'])}")
    if s["drives"]:
        row("Drives", f"{s['drives']} external")

    head("NETWORK")
    nets = [n for n in s["networks"] if n["up"] and (n["ip"] or n["ip6"])]
    if not nets:
        out.append(f"{RED}not connected")
    for n in nets:
        sig = n.get("signal")
        extra = f" {grade(-sig, 68, 78)}{sig} dBm{RESET}" if sig else ""
        out.append(f"{GREEN}*{RESET} {BOLD}{n['name']}{RESET}{extra}")
        if n["ip"]:
            out.append(f"  {n['ip']}")
        if n["ip6"]:
            out += ["  " + part for part in wrap(n["ip6"], width - 2)]
        out.append(f"  {GREY}rx{RESET} {size(n['rx'])}  {GREY}tx{RESET} {size(n['tx'])}")

    foot = []
    if s.get("trial"):
        foot.append(f"{YELLOW}new system on trial")
    foot.append(f"{GREY}slot {s.get('slot') or '?'}   Vol+ and Vol-: help")
    return frame(out, foot, width, height)


def wrap(text, width):
    return [text[i:i + width] for i in range(0, len(text), width)] or [""]


def frame(body, foot, width, height):
    body = body[:max(0, height - len(foot) - 1)]
    body += [""] * (height - len(body) - len(foot))
    return [fit(x, width) for x in body + foot][:height]


def maintenance(info, width, height):
    """info: host, user, addresses [(name, ip)], fingerprint, remaining, usb"""
    out = [f"{YELLOW}{BOLD}MAINTENANCE MODE{RESET}", ""]
    if info.get("error"):
        out += [f"{RED}{x}" for x in wrap_words(info["error"], width)] + [""]
    if info["usb"]:
        out += [f"{BOLD}1.{RESET} Connect the USB cable to", "   a computer.",
                f"{BOLD}2.{RESET} Wait 10 seconds, then run:", "",
                f"{GREEN}ssh {info['user']}@{info['usb']}", ""]
    others = [a for a in info["addresses"] if a[1] != info["usb"]]
    if others:
        out += ["Also reachable at:"] + [f"  {ip} {GREY}{name}" for name, ip in others] + [""]
    out += [f"{GREY}Host key (ED25519):"] + wrap(info["fingerprint"], width) + [""]
    out += [f"{BOLD}Reinstall{RESET} from that computer:", "run the installer, choose", "'Reinstall over SSH'.", ""]
    foot = [f"{GREY}Hold Vol+ and Vol- to leave"]
    if info.get("remaining") is not None:
        foot.append(f"{GREY}Ends by itself in {duration(info['remaining'])}")
    return frame(out, foot, width, height)


def wrap_words(text, width):
    lines, cur = [], ""
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + [cur]


def message(title, lines, width, height, colour=YELLOW):
    pad = max(0, (height - len(lines) - 2) // 2)
    body = [""] * pad + [(colour + BOLD + title).center(width + len(colour + BOLD)), ""]
    return frame(body + [x.center(width) for x in lines], [], width, height)
