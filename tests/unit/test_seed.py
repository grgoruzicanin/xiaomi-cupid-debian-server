import configparser
import copy
import json
import os
import shutil
import subprocess

import pytest
from phonectl import firstboot, health, seed

KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGJ3bW1hZGV1cGtleWZvcnRlc3RpbmdvbmxseHh4 me@pc"
GOOD = {
    "hostname": "Home-Server", "timezone": "Europe/Zagreb",
    "user": {"name": "admin", "password_hash": "$6$abcdefgh$" + "x" * 86},
    "ssh": {"authorized_keys": [KEY]},
    "wifi": {"ssid": "My Wi-Fi; 5G", "password": " p\\ss wörd", "country": "hr"},
    "cellular": {"apn": "internet", "pin": "1234"},
    "settings": {"battery.charge_stop": 65},
}


def with_(path, value):
    s = copy.deepcopy(GOOD)
    d = s
    *head, last = path.split(".")
    for k in head:
        d = d.setdefault(k, {})
    d[last] = value
    return s


def test_good():
    s = seed.check(GOOD)
    assert s["hostname"] == "home-server" and s["wifi"]["country"] == "HR"
    assert seed.check(s) == s


@pytest.mark.parametrize("path, value", [
    ("hostname", "-x"), ("hostname", ""), ("hostname", "a.b"), ("timezone", "../../etc/passwd"),
    ("user.name", "root"), ("user.name", "Admin"), ("user.name", "a b"), ("user.password_hash", "plain"),
    ("user.password_hash", None),
    ("ssh.authorized_keys", []), ("ssh.authorized_keys", ["-----BEGIN OPENSSH PRIVATE KEY-----"]),
    ("ssh.authorized_keys", ["command=\"x\" " + KEY]), ("ssh.authorized_keys", [KEY + "\nssh-rsa AAAA"]),
    ("wifi.password", "short"), ("wifi.password", "good pass\n[ipv4]"), ("wifi.country", "Germany"),
    ("wifi.ssid", "x" * 33), ("address", {"ip": "192.168.1.5", "gateway": "192.168.1.1"}),
    ("address", {"ip": "192.168.1.5/24", "gateway": "192.168.2.1"}), ("cellular.pin", "12ab"),
    ("settings", {"battery.charge_stop": [1]}), ("surprise", 1)])
def test_bad(path, value):
    with pytest.raises(seed.SeedError):
        seed.check(with_(path, value))


def test_record():
    area = seed.pack_seed(GOOD)
    assert len(area) == seed.AREA
    assert json.loads(seed.unpack(area)["seed.json"]) == seed.check(GOOD)
    bad = bytearray(area)
    bad[1200] ^= 1
    assert seed.unpack(bytes(bad)) is None and seed.unpack(bytes(seed.AREA)) is None
    with pytest.raises(seed.SeedError):
        seed.pack({"x": os.urandom(seed.AREA)})
    assert seed.unpack(seed.pack({"x": b"y" * (seed.AREA - 512 - 2048)}))


def test_network_files():
    f = firstboot.network_files(seed.check(with_("address", {"ip": "10.0.0.5/24", "gateway": "10.0.0.1"})))
    c = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    c.read_string(f["wifi"])
    assert c["wifi"]["ssid"] == ";".join(str(b) for b in b"My Wi-Fi; 5G") + ";"
    assert c["wifi-security"]["psk"] == "\\sp\\\\ss wörd"
    assert c["ipv4"]["address1"] == "10.0.0.5/24,10.0.0.1" and c["ipv4"]["dns"] == "10.0.0.1;"
    c.read_string(f["cellular"])
    assert c["gsm"]["apn"] == "internet" and c["gsm"]["pin"] == "1234" and c["gsm"]["home-only"] == "true"


@pytest.mark.skipif(os.name == "nt", reason="needs Unix file permissions")
def test_apply(tmp_path):
    for d in ("etc/ssh", "etc/phonectl", "usr/share/zoneinfo/Europe", "home/admin/.ssh"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "usr/share/zoneinfo/Europe/Zagreb").write_text("")
    (tmp_path / "etc/passwd").write_text("root:x:0:0::/root:/bin/sh\n")
    (tmp_path / "home/admin/.ssh/authorized_keys").write_text("ssh-rsa OLD\n")
    ran = []
    for _ in range(2):          # interrupted and repeated
        firstboot.apply(copy.deepcopy(GOOD), str(tmp_path), lambda *c, **k: ran.append((c, k.get("input"))))
    assert (tmp_path / "home/admin/.ssh/authorized_keys").read_text() == f"ssh-rsa OLD\n{KEY}\n"
    assert os.readlink(tmp_path / "etc/localtime") == "/usr/share/zoneinfo/Europe/Zagreb"
    p = tmp_path / "etc/NetworkManager/system-connections/wifi.nmconnection"
    assert p.stat().st_mode & 0o777 == 0o600
    assert "PasswordAuthentication no" in (tmp_path / "etc/ssh/sshd_config.d/10-phonectl.conf").read_text()
    assert any(c[0] == "useradd" for c, _ in ran)
    assert not any("$6$" in " ".join(c) for c, _ in ran), "password hash visible in the process list"
    assert "charge_stop = 65" in (tmp_path / "etc/phonectl/phonectl.conf.d/90-local.conf").read_text()
    if shutil.which("nmcli") and os.geteuid() == 0:
        assert subprocess.run(["nmcli", "--offline", "connection", "modify", "connection.id", "x"],
                              input=p.read_text(), text=True, capture_output=True, check=False).returncode == 0


def test_missing_host_keys_are_created(tmp_path, monkeypatch):
    """Without them SSH gives up after five attempts and the server is out of reach."""
    ran = []
    monkeypatch.setattr(firstboot, "run", lambda *c, **k: ran.append(c))
    firstboot.host_keys(str(tmp_path))
    assert ran == [("ssh-keygen", "-A")]
    (tmp_path / "ssh_host_ed25519_key").write_text("key")
    firstboot.host_keys(str(tmp_path))
    assert len(ran) == 1


def test_host_keys_also_on_a_configured_system(monkeypatch):
    calls = []
    monkeypatch.setattr(firstboot, "host_keys", lambda: calls.append("keys"))
    monkeypatch.setattr(firstboot, "sync_rescue", lambda: calls.append("rescue"))
    monkeypatch.setattr(firstboot.state, "get", lambda *a: {"by": "installer"})
    assert firstboot.main() == 0 and calls == ["keys", "rescue"]


@pytest.mark.parametrize("code, wrong", [(0, False), (255, True)])
def test_health_notices_an_ssh_service_that_cannot_start(monkeypatch, code, wrong):
    class Done:
        stdout = "running\n"

        def __init__(self, returncode):
            self.returncode = returncode
    monkeypatch.setattr(health.os, "makedirs", lambda *a, **k: None)
    monkeypatch.setattr(health.subprocess, "run", lambda c, **k: Done(code if "sshd" in c[0] else 0))
    monkeypatch.setattr(health.state, "get", lambda *a: {"by": "installer"})
    assert (health.problems(False) == ["SSH cannot start"]) is wrong


@pytest.mark.parametrize("allowed", [True, False])
def test_rescue_login_with_the_password(monkeypatch, tmp_path, allowed):
    """Whoever chose password login may have no key and must get in all the same."""
    real, key = open, tmp_path / "key"
    key.write_bytes(b"k")
    monkeypatch.setattr(firstboot.hw, "read", lambda p, d=None: {
        "/etc/hostname": "s1", "/etc/shadow": "root:*:1::::::\nme:$y$j9T$abc$def:1:0:99999:7:::"}.get(p, d))
    monkeypatch.setattr(firstboot, "rescue_host_key", lambda: b"host")
    monkeypatch.setattr(firstboot, "open", lambda p, m: real(key, m), raising=False)
    files = seed.unpack(firstboot.rescue_record("me", allowed))
    assert files["authorized_keys"] == b"k" and files["host_key"] == b"host"
    assert files["fingerprint"].startswith(b"SHA256:")
    assert files.get("shadow") == (b"root:$y$j9T$abc$def:1:0:99999:7:::\n" if allowed else None)


@pytest.fixture
def key_folder(monkeypatch, tmp_path):
    real = firstboot.tempfile.TemporaryDirectory
    monkeypatch.setattr(firstboot.tempfile, "TemporaryDirectory", lambda dir: real(dir=tmp_path))
    return tmp_path


@pytest.mark.skipif(not all(map(shutil.which, ("ssh-keygen", "dropbearconvert", "dropbearkey"))),
                    reason="needs OpenSSH and dropbear")
def test_rescue_system_has_the_host_key_of_the_server(key_folder):
    source, spare, out = (str(key_folder / x) for x in ("source", "spare", "out"))
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", source], check=True)
    key = firstboot.rescue_host_key(source, spare)
    assert key == firstboot.rescue_host_key(source, spare), "would be written again at every start"
    assert not os.path.exists(spare)
    with open(out, "wb") as f:
        f.write(key)
    shown = subprocess.run(["dropbearkey", "-y", "-f", out], capture_output=True, text=True, check=True).stdout
    with open(source + ".pub", encoding="utf-8") as f:
        assert f.read().split()[1] in shown
    shown = subprocess.run(["ssh-keygen", "-lf", source + ".pub"], capture_output=True, text=True, check=True).stdout
    assert firstboot.fingerprint(key) == shown.split()[1]


@pytest.mark.parametrize("error", [FileNotFoundError("dropbearconvert"), subprocess.CalledProcessError(1, "x")])
def test_rescue_login_survives_a_failed_conversion(monkeypatch, key_folder, error):
    spare, ran = key_folder / "spare", []

    def run(*cmd, **kw):
        ran.append(cmd[0])
        if cmd[0] == "dropbearconvert":
            raise error
        spare.write_bytes(b"spare")
    monkeypatch.setattr(firstboot, "run", run)
    for _ in range(2):          # the spare key stays the same
        assert firstboot.rescue_host_key("source", str(spare)) == b"spare"
    assert ran == ["dropbearconvert", "dropbearkey", "dropbearconvert"]
