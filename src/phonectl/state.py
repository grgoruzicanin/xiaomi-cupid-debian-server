"""Small files that carry state between processes and boots."""
import json
import os

RUN = os.environ.get("PHONECTL_RUN", "/run/phonectl")
VAR = os.environ.get("PHONECTL_VAR", "/var/lib/phonectl")
REASON = "shutdown-reason"


def put(directory, name, data, sync=False):
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
        if sync:
            f.flush()
            os.fsync(f.fileno())
    os.replace(tmp, path)
    if sync and hasattr(os, "O_DIRECTORY"):
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        os.fsync(fd)
        os.close(fd)


def get(directory, name):
    try:
        with open(os.path.join(directory, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def drop(directory, name):
    try:
        os.unlink(os.path.join(directory, name))
    except OSError:
        pass
