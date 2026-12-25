#!/usr/bin/env python3
"""mkbundle.py RELEASEDIR VERSION UNPACKED_SIZE: manifest and release archive"""
import hashlib
import json
import os
import sys
import zipfile

FILES = ("boot.img", "validate.img", "vbmeta.img", "userdata.simg", "rootfs.tar.zst")
# What the installer insists on before it writes anything
DEVICE = {
    "product": ["cupid"], "soc_id": 457, "block_size": 4096,
    "partitions": {"boot_a": 201326592, "boot_b": 201326592, "vendor_boot_a": 100663296, "vendor_boot_b": 100663296,
                   "dtbo_a": 25165824, "dtbo_b": 25165824},
    "min_userdata": 100 << 30,
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def main():
    out, version, unpacked = sys.argv[1:4]
    files = {n: {"size": os.path.getsize(os.path.join(out, n)), "sha256": sha256(os.path.join(out, n))} for n in FILES}
    files["rootfs.tar.zst"]["unpacked"] = int(unpacked)
    m = {"format": 1, "device": "cupid", "version": version, "requires": DEVICE, "files": files}
    name = os.path.join(out, f"cupid-server-{version}.zip")
    with zipfile.ZipFile(name, "w", zipfile.ZIP_STORED) as z:
        for n, data in [("manifest.json", json.dumps(m, indent=1).encode())]:
            z.writestr(zipfile.ZipInfo(n), data)
        for n in FILES:
            i = zipfile.ZipInfo(n)
            i.file_size = files[n]["size"]
            with open(os.path.join(out, n), "rb") as f, z.open(i, "w") as o:
                while b := f.read(1 << 20):
                    o.write(b)
    with open(os.path.join(out, "SHA256SUMS"), "w", newline="\n") as f:
        f.write(f"{sha256(name)}  {os.path.basename(name)}\n")


if __name__ == "__main__":
    main()
