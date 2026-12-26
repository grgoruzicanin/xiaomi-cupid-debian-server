"""The packed installer as a real process: security and input checks."""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

import pytest

from phonectl import device

TOP = os.path.join(os.path.dirname(__file__), "..", "..")
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGJ3bW1hZGV1cGtleWZvcnRlc3RpbmdvbmxseHh4 me@pc"


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    pyz = str(tmp_path_factory.mktemp("i") / "installer.pyz")
    subprocess.run([sys.executable, os.path.join(TOP, "installer", "build.py"), pyz], check=True)
    p = subprocess.Popen([sys.executable, pyz, "--no-browser"], stdout=subprocess.PIPE, text=True,
                         cwd=os.path.dirname(pyz))
    m = re.search(r"(http://127\.0\.0\.1:\d+)/#(\S+)", p.stdout.readline())
    yield m[1], m[2]
    p.kill()
    p.wait()


def call(server, path, body=None, token=None, host=None):
    r = urllib.request.Request(server[0] + "/api/" + path, headers={"X-Token": token or server[1]},
                               data=None if body is None else json.dumps(body).encode())
    if host:
        r.add_header("Host", host)
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)


def test_page_and_token(server):
    page = urllib.request.urlopen(server[0] + "/").read().decode()
    assert f"{device.MODEL} Home Server" in page
    assert "http" not in re.sub(r"</?html[^>]*>", "", page).replace("httpd", "")
    for kw in ({"token": "wrong"}, {"host": "evil.example"}):
        with pytest.raises(urllib.error.HTTPError):
            call(server, "info", **kw)
    assert "problem" in call(server, "info")


def test_settings_are_checked(server):
    good = {"hostname": "srv", "timezone": "Europe/Zagreb", "user": {"name": "admin", "password": "secret1"},
            "ssh": {"authorized_keys": [KEY]}, "wifi": None, "settings": {"battery.charge_start": 50}}
    r = call(server, "check", good)["ok"]
    assert r["user"]["password_hash"].startswith("$6$") and "secret1" not in json.dumps(r)
    for path, value, text in (("hostname", "a b", "Host name"), ("settings", {"battery.charge_stop": 40}, "Battery"),
                              ("settings", {"battery.charge_stop": 101}, "charge_stop"),
                              ("settings", {"no.such": 1}, "unknown"),
                              ("user", {"name": "admin", "password": "x"}, "Password"),
                              ("ssh", {"authorized_keys": []}, "SSH")):
        assert text in call(server, "check", {**good, path: value})["error"]


def test_nothing_starts_without_a_release(server):
    assert "release" in call(server, "phone")["error"].lower()
