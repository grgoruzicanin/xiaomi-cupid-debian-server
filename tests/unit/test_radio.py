"""Wi-Fi and Bluetooth: addresses and the firmware taken from the phone."""
import os
import struct
import subprocess

from phonectl import bluetooth, offline, wifi


def test_factory_address():
    good = bytes.fromhex("fc0296aabbcc")
    assert wifi.factory_address("wlan0=fc0296aabbcc") == good
    assert wifi.factory_address("Intf0MacAddress=FC0296AABBCC\nIntf1MacAddress=FC0296AABBCD\nEND\n") == good
    for bad in (None, "", "wlan0=", "wlan0=000000000000", "wlan0=01aabbccddee", "wlan0=ffffffffffff", "wlan0=fc0296aabb"):
        assert wifi.factory_address(bad) is None
    assert "MACAddress=fc:02:96:aa:bb:cc\n" in wifi.link_file(good)


def test_derived_addresses_are_stable_local_and_different():
    a, b = wifi.fallback_address("123"), bluetooth.address("123")
    assert a == wifi.fallback_address("123") and a != b and a != wifi.fallback_address("124")
    assert all(x[0] & 3 == 2 and len(x) == 6 for x in (a, b))


def test_firmware_in_both_layouts(tmp_path):
    for sub in ("image", "image/qca6490"):
        src = tmp_path / sub.replace("/", "-")
        d = src / sub
        os.makedirs(d)
        for n in wifi.FILES.values():
            (d / n).write_bytes(n.encode())
        dest = str(tmp_path / "fw")
        assert not wifi.collect(str(src), dest)         # the board file is missing
        (d / wifi.BDF).write_bytes(b"\x7fELFboard")
        assert wifi.collect(str(src), dest)
        assert (tmp_path / "fw" / "amss.bin").read_bytes() == b"amss20.bin"
        assert b"ELFboard" in (tmp_path / "fw" / "board-2.bin").read_bytes()


def test_missing_firmware_is_tried_again(monkeypatch):
    saved = []
    monkeypatch.setattr(wifi, "set_country", lambda cc: None)
    monkeypatch.setattr(wifi, "seed_country", lambda: None)
    monkeypatch.setattr(wifi, "set_address", lambda: None)
    monkeypatch.setattr(wifi.os, "makedirs", lambda *a, **k: None)
    monkeypatch.setattr(wifi.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0))
    monkeypatch.setattr(wifi.state, "put", lambda *a: saved.append(a[1:]))
    for found in (False, True):
        monkeypatch.setattr(wifi, "collect", lambda *a, found=found: found)
        assert wifi.main() == 0 and bool(saved) == found


def test_bluetooth_messages():
    r = bluetooth.request(0, bytes.fromhex("020304050607"))
    assert r == bytes.fromhex("3900" "0000" "0600" "070605040302")
    done = struct.pack("<HHHHB", 1, 0, 3, 0x39, 0)
    assert bluetooth.answer(done, 0) == 0 and bluetooth.answer(done, 1) is None
    assert bluetooth.answer(struct.pack("<HHHHB", 2, 0, 3, 0x39, 0x11), 0) == 0x11
    assert bluetooth.answer(struct.pack("<HHH", 6, 0, 0), 0) is None


def test_wifi_that_gave_up_is_tried_again(monkeypatch):
    calls = []
    devices = "wlp1s0:wifi:disconnected\nlo:loopback:connected (externally)\np2p-dev-wlp1s0:wifi-p2p:disconnected\n"
    saved = "u1:802-11-wireless:yes:0\nu2:802-11-wireless:no:5\nu3:gsm:yes:0\nu4:802-11-wireless:yes:10\n"
    auto = ["yes"]

    def nmcli(*a):
        if a[-1] == "device":
            return devices
        if a[-1] == "connection":
            return saved
        if a[0] == "-g":
            return auto[0] + "\n"
        calls.append(a[4])
        return "done" if a[4] == "u1" else ""
    monkeypatch.setattr(offline, "nmcli", nmcli)
    offline.retry()
    assert calls == ["u4", "u1"]
    auto[0] = "no"                  # disconnected on purpose
    offline.retry()
    devices = devices.replace("wifi:disconnected", "wifi:connected")
    auto[0] = "yes"
    offline.retry()
    assert calls == ["u4", "u1"]


def test_country_is_known_before_the_first_start_is_configured(tmp_path, monkeypatch):
    """The Wi-Fi driver reads it only once, when it is loaded."""
    disk = tmp_path / "userdata"
    monkeypatch.setattr(wifi.state, "VAR", str(tmp_path))
    disk.write_bytes(wifi.seed.pack({"hostname": b"server"}))       # login of the rescue system, no settings
    assert wifi.seed_country(disk) is None
    disk.write_bytes(wifi.seed.pack({"seed.json": b'{"wifi": {"country": "DE"}}'}))
    assert wifi.seed_country(disk) == "DE"                          # installed over USB
    (tmp_path / "seed.json").write_text('{"wifi": {"country": "HR"}}')
    assert wifi.seed_country(disk) == "HR"                          # reinstalled over SSH
    (tmp_path / "seed.json").write_text('{"wifi": null}')
    assert wifi.seed_country(disk) is None
