#!/usr/bin/env python3
"""Writes an empty vbmeta image with verification and hashtree disabled.

The unlocked bootloader needs a vbmeta header; flags 3 tell it that the boot
partitions are not covered by signatures.
"""
import struct
import sys

h = struct.pack(">4sII QQIQQQQQQQQQQQII", b"AVB0", 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0)
h = (h + b"avbtool 1.2.0".ljust(48, b"\0")).ljust(256, b"\0")
with open(sys.argv[1], "wb") as f:
    f.write(h.ljust(4096, b"\0"))
