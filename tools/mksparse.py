#!/usr/bin/env python3
"""Raw image to Android sparse image: mksparse.py INPUT OUTPUT

The first chunk always holds exactly the first 64 KiB as raw data at file
offset 40. The installer replaces it with the settings (see phonectl/seed.py).

Zero blocks are written as zeros ("fill"), never skipped: the phone's storage
still holds the previous system, and file systems rely on their zeros.
"""
import os
import struct
import sys

BLOCK = 4096
FIRST = 16                  # blocks in the first chunk
RAW, FILL = 0xCAC1, 0xCAC2
MAX = 16384                 # blocks per raw chunk (64 MiB)


def convert(src, dst):
    size = os.path.getsize(src)
    if size % BLOCK:
        raise SystemExit("image size is not a multiple of 4096")
    zero, chunks = bytes(BLOCK), 0
    with open(src, "rb") as i, open(dst, "wb") as o:
        o.write(bytes(28))

        def raw(data):
            nonlocal chunks
            o.write(struct.pack("<HHII", RAW, 0, len(data) // BLOCK, 12 + len(data)))
            o.write(data)
            chunks += 1

        def zeros(n):
            nonlocal chunks
            o.write(struct.pack("<HHIII", FILL, 0, n, 16, 0))
            chunks += 1
        raw(i.read(FIRST * BLOCK))
        run, gap = [], 0
        while block := i.read(BLOCK):
            if block == zero:
                if run:
                    raw(b"".join(run))
                    run = []
                gap += 1
                continue
            if gap:
                zeros(gap)
                gap = 0
            run.append(block)
            if len(run) == MAX:
                raw(b"".join(run))
                run = []
        if run:
            raw(b"".join(run))
        if gap:
            zeros(gap)
        o.seek(0)
        o.write(struct.pack("<IHHHHIIII", 0xED26FF3A, 1, 0, 28, 12, BLOCK, size // BLOCK, chunks, 0))


if __name__ == "__main__":
    convert(*sys.argv[1:3])
