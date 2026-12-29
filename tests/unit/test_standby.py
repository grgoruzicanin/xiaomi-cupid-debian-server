"""Was the phone started by the cable? Values seen on the phone: 0x80010 cable
after a shutdown, 0x80001 restart."""
import os
import shutil
import subprocess

import pytest

GEN = os.path.join(os.path.dirname(__file__), "../../src/overlay/usr/lib/systemd/system-generators/phonectl-standby")


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a shell")
@pytest.mark.parametrize("cmdline,cable", [
    ("ro bootinfo.pureason=0x80010 x=y", True), ("bootinfo.pureason=0x80020", True),
    ("androidboot.mode=charger", True), ("bootinfo.pureason=0x80080 ro", False),
    ("bootinfo.pureason=0x80001", False), ("bootinfo.pureason=0x80090", False), ("quiet ro", False)])
def test_start_by_cable(tmp_path, cmdline, cable):
    f = tmp_path / "cmdline"
    f.write_text(cmdline + "\n")
    r = subprocess.run(["sh", GEN, "--check"], env={**os.environ, "PHONECTL_CMDLINE": f.as_posix()},
                       capture_output=True, text=True, check=True)
    assert (r.stdout.strip() == "external power") is cable


@pytest.mark.parametrize("unit", ["phonectl-usb-reconnect.service", "phonectl-bluetooth-address@.service"])
def test_leaving_off_mode_does_not_stop(unit):
    path = os.path.join(os.path.dirname(GEN), "../system", unit)
    with open(path, encoding="utf-8") as f:
        assert "\nIgnoreOnIsolate=yes\n" in f.read()
