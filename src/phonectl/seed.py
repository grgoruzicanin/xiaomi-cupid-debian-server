"""The settings chosen in the installer: checked there and again on the phone.

This module is shared with the installer and must run on any Python 3.9+.
"""
import hashlib
import io
import ipaddress
import json
import re
import tarfile

AREA = 64 * 1024            # Btrfs leaves the first 64 KiB of a volume unused
MAGIC = b"PHONECTLSEED1"


class SeedError(ValueError):
    pass


def need(ok, msg):
    if not ok:
        raise SeedError(msg)


KEY_TYPES = ("ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521",
             "sk-ssh-ed25519@openssh.com", "sk-ecdsa-sha2-nistp256@openssh.com")
RESERVED = {"root", "daemon", "bin", "sys", "sync", "games", "man", "lp", "mail", "news", "uucp", "proxy", "backup",
            "list", "irc", "nobody", "messagebus", "sshd", "syslog", "adm", "sudo", "users", "input", "tty", "disk"}


def text(v, name, limit, required=False):
    need(isinstance(v, str), f"{name}: text expected")
    need(len(v.encode()) <= limit, f"{name}: too long")
    need(not any(ord(c) < 32 or ord(c) == 127 for c in v), f"{name}: contains control characters")
    need(v or not required, f"{name}: missing")
    return v


def check(s):
    """Validates and returns a cleaned copy. Raises SeedError with a readable message."""
    need(isinstance(s, dict), "settings: object expected")
    known = {"hostname", "timezone", "user", "ssh", "wifi", "address", "cellular", "settings", "erase_data"}
    need(set(s) <= known, "unknown settings: " + ", ".join(sorted(set(s) - known)))
    out = {}
    h = text(s.get("hostname", ""), "Host name", 63, True).lower()
    need(re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", h), "Host name: only letters, digits and hyphens")
    out["hostname"] = h
    tz = text(s.get("timezone", "Etc/UTC"), "Time zone", 64, True)
    need(re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*", tz), "Time zone: use a name such as Europe/Berlin")
    out["timezone"] = tz

    u = s.get("user") or {}
    name = text(u.get("name", ""), "User name", 32, True)
    need(re.fullmatch(r"[a-z_][a-z0-9_-]*", name), "User name: lower-case letters, digits, - and _ only")
    need(name not in RESERVED, f"User name: {name} is reserved")
    ph = u.get("password_hash") or None
    need(ph is None or re.fullmatch(r"\$(6|y)\$[./A-Za-z0-9$=]{20,200}", ph), "Password: invalid hash")
    out["user"] = {"name": name, "password_hash": ph, "sudo_without_password": bool(u.get("sudo_without_password"))}

    ssh = s.get("ssh") or {}
    keys = []
    for k in ssh.get("authorized_keys") or []:
        k = " ".join(text(k, "SSH key", 8192).split())
        if not k:
            continue
        f = k.split(" ")
        need("PRIVATE" not in k, "SSH key: this is a private key. Use the .pub file")
        need(f[0] in KEY_TYPES and len(f) >= 2 and re.fullmatch(r"[A-Za-z0-9+/]{40,}={0,2}", f[1]),
             "SSH key: not a public key in OpenSSH format")
        keys.append(k)
    pw_login = bool(ssh.get("password_login"))
    need(keys or pw_login, "SSH: give a public key or allow password login")
    need(ph or not pw_login, "SSH: password login needs a password")
    need(ph or out["user"]["sudo_without_password"], "sudo: set a password or allow sudo without one")
    out["ssh"] = {"authorized_keys": keys, "password_login": pw_login}

    w = s.get("wifi") or None
    if w:
        ssid = text(w.get("ssid", ""), "Wi-Fi name", 32, True)
        psk = text(w.get("password", ""), "Wi-Fi password", 64)
        need(not psk or 8 <= len(psk) <= 63 or re.fullmatch(r"[0-9a-fA-F]{64}", psk),
             "Wi-Fi password: 8 to 63 characters")
        cc = text(w.get("country", ""), "Wi-Fi country", 2, True).upper()
        need(re.fullmatch(r"[A-Z]{2}", cc), "Wi-Fi country: two letters, for example DE")
        w = {"ssid": ssid, "password": psk, "country": cc, "hidden": bool(w.get("hidden"))}
    out["wifi"] = w

    a = s.get("address") or None
    if a:
        try:
            ip = ipaddress.IPv4Interface(a.get("ip", ""))
            gw = ipaddress.IPv4Address(a.get("gateway", ""))
            dns = [str(ipaddress.ip_address(x)) for x in a.get("dns") or []]
        except ValueError as e:
            raise SeedError(f"Fixed address: {e}") from None
        need("/" in a["ip"] and ip.network.prefixlen <= 30, "Fixed address: write it like 192.168.1.10/24")
        need(gw in ip.network and gw != ip.ip, "Fixed address: the gateway is not in this network")
        a = {"ip": str(ip), "gateway": str(gw), "dns": dns or [str(gw)]}
    out["address"] = a

    c = s.get("cellular") or None
    if c:
        pin = text(c.get("pin", ""), "SIM PIN", 8)
        need(not pin or re.fullmatch(r"[0-9]{4,8}", pin), "SIM PIN: 4 to 8 digits")
        c = {"apn": text(c.get("apn", ""), "APN", 100), "username": text(c.get("username", ""), "APN user", 100),
             "password": text(c.get("password", ""), "APN password", 100), "pin": pin, "roaming": bool(c.get("roaming"))}
    out["cellular"] = c
    st = s.get("settings") or {}
    need(isinstance(st, dict) and all(re.fullmatch(r"[a-z]+\.[a-z_]+", k) and isinstance(v, (int, float, str))
                                      for k, v in st.items()), "settings: name/value pairs expected")
    out["settings"] = st
    out["erase_data"] = bool(s.get("erase_data"))
    return out


def pack(files):
    """{name: bytes} -> exactly AREA bytes: magic, length, checksum and a tar,
    a form that the initramfs can read with a shell as well."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for name, data in sorted(files.items()):
            i = tarfile.TarInfo(name)
            i.size, i.mode = len(data), 0o600
            t.addfile(i, io.BytesIO(data))
    tar = buf.getvalue()
    if len(tar) > AREA - 512:           # drop tar's own padding before giving up
        tar = tar.rstrip(b"\0") + b"\0" * 1024
        tar += b"\0" * (-len(tar) % 512)
    need(len(tar) <= AREA - 512, "settings are too large (too many SSH keys?)")
    head = MAGIC + b" %d %s\n" % (len(tar), hashlib.sha256(tar).hexdigest().encode())
    return (head.ljust(512, b"\0") + tar).ljust(AREA, b"\0")


def unpack(area):
    """{name: bytes} or None if there is no valid record."""
    if not area.startswith(MAGIC + b" "):
        return None
    try:
        _, n, digest = area[:512].split(b"\n")[0].split(b" ")
        tar = area[512:512 + int(n)]
    except ValueError:
        return None
    if len(tar) != int(n) or hashlib.sha256(tar).hexdigest().encode() != digest:
        return None
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        return {m.name: t.extractfile(m).read() for m in t if m.isfile()}


def pack_seed(s):
    return pack({"seed.json": json.dumps(check(s)).encode()})
