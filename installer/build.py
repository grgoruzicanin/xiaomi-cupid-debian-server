#!/usr/bin/env python3
"""Packs the installer into one file: installer/build.py OUTPUT.pyz"""
import os
import sys
import zipfile

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = [("installer", n) for n in ("__main__.py", "core.py", "passwd.py", "ui.html")] \
    + [("src", "phonectl/" + n) for n in ("__init__.py", "bootimg.py", "config.py", "device.py", "seed.py")]

with open(sys.argv[1], "wb") as f:
    f.write(b"#!/usr/bin/env python3\n")
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, name in FILES:
            with open(os.path.join(TOP, folder, name), "rb") as s:
                z.writestr(zipfile.ZipInfo(name), s.read(), zipfile.ZIP_DEFLATED)
os.chmod(sys.argv[1], 0o755)
