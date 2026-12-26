import pytest

from phonectl import hw, usb_reconnect as usb


@pytest.fixture
def port(monkeypatch):
    files = {
        usb.BIND: usb.UDC, usb.STATE: "not attached", usb.ROLE: "device",
        "/sys/class/typec/port0/data_role": "host [device]",
        "/sys/class/typec/port0/orientation": "reverse",
        hw.USB + "online": "1", usb.CONTROL: "on", usb.DELAY: "3200",
        usb.POWER + "runtime_status": "suspended",
    }
    writes = []

    def write(path, value):
        writes.append((path, value))
        files[path] = str(value).strip()

    monkeypatch.setattr(hw, "read", files.get)
    monkeypatch.setattr(hw, "write", write)
    monkeypatch.setattr(usb.time, "sleep", lambda delay: None)
    return files, writes


@pytest.mark.parametrize("path,value", [
    (usb.ROLE, "host"), ("/sys/class/typec/port0/data_role", "[host] device"),
    (usb.BIND, ""), (usb.BIND, "other"), (usb.STATE, "configured"),
    (usb.STATE, "addressed"), (hw.USB + "online", "0"),
    ("/sys/class/typec/port0/orientation", "unknown"), (usb.DELAY, None),
])
def test_leave_other_connections_alone(port, path, value):
    files, writes = port
    files[path] = value
    usb.recover()
    assert not writes


def test_restore_controller_before_rebinding(port):
    files, writes = port
    original = files.copy()
    usb.recover()
    assert writes == [(usb.BIND, "\n"), (usb.DELAY, 0), (usb.CONTROL, "auto"),
                      (usb.CONTROL, "on"), (usb.DELAY, 3200), (usb.BIND, usb.UDC)]
    assert files == original


def test_restore_after_failed_suspend(port, monkeypatch):
    files, _ = port
    original = files.copy()
    write = hw.write

    def fail_suspend(path, value):
        if path == usb.CONTROL and value == "auto":
            raise OSError("suspend failed")
        write(path, value)

    monkeypatch.setattr(hw, "write", fail_suspend)
    with pytest.raises(OSError):
        usb.recover()
    assert files == original
