"""Emergency maintenance mode: network over the USB cable and instructions.

Starts when both volume buttons are held, with `phonectl maintenance`, or by
itself when the phone has had no network for a while after boot. It adds a way
in and never stops anything else.
"""
import signal
import subprocess
import sys
import time

from . import hw, state
from .config import Config

ADDRESS = "172.16.42.1"
FILE = "maintenance.json"


def log(msg):
    print(msg, flush=True)


def usbnet(what):
    return subprocess.run(["/usr/lib/phonectl/usb-net", what], capture_output=True, text=True, check=False)


def fingerprint():
    r = subprocess.run(["ssh-keygen", "-lf", "/etc/ssh/ssh_host_ed25519_key.pub"], capture_output=True, text=True,
                       check=False)
    w = r.stdout.split()
    return w[1] if len(w) > 1 else "not available"


def ensure_ssh():
    """This is the last way in, so do not rely on the normal start of SSH."""
    subprocess.run(["ssh-keygen", "-A"], check=False, stdout=subprocess.DEVNULL)
    r = subprocess.run(["systemctl", "start", "ssh.socket"], capture_output=True, text=True, check=False)
    return None if r.returncode == 0 else "SSH does not start"


def main():
    cfg = Config()
    r = usbnet("start")
    error = None if r.returncode == 0 else (r.stderr.strip().split("\n")[-1] or "USB network failed")
    error = error or ensure_ssh()
    if error:
        log(error)
    limit = cfg["maintenance.timeout"]
    user = state.get(state.VAR, "seed.json").get("user", {}).get("name", "USER")
    state.put(state.RUN, FILE, {
        "user": user, "usb": None if error else ADDRESS, "fingerprint": fingerprint(), "error": error,
        "until": time.time() + limit if limit else None})
    subprocess.run(["systemctl", "kill", "-s", "USR1", "phonectl-panel.service"], check=False)
    log("maintenance mode on")
    try:
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT})
        signal.sigtimedwait({signal.SIGTERM, signal.SIGINT}, limit or 10 ** 8)
    finally:
        state.drop(state.RUN, FILE)
        if cfg["maintenance.usb_network"] != "always":
            # a login over the cable would be cut off: wait until it has ended
            while session_over_usb():
                time.sleep(10)
            usbnet("stop")
        subprocess.run(["systemctl", "kill", "-s", "USR1", "phonectl-panel.service"], check=False)
        log("maintenance mode off")
    return 0


def session_over_usb():
    r = subprocess.run(["ss", "-Htn", "state", "established", "src", ADDRESS], capture_output=True, text=True,
                       check=False)
    return bool(r.stdout.strip()) and hw.read("/sys/class/net/usb0/carrier") == "1"


if __name__ == "__main__":
    sys.exit(main())
