"""Boot image from the installed kernel, and installing a complete new system."""
import hashlib
import json
import os
import shutil
import subprocess
import zipfile

from . import bootimg, device, firstboot, hw, slots, state

CMDLINE = "/etc/phonectl/cmdline"
DTB = "/usr/lib/linux-image-{}/" + device.DTB
KEEP = 1 << 30              # bytes that have to stay free


def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def make_image(version, root="/"):
    """Boot image for an installed kernel. Its id is part of the command line."""
    kernel = read(os.path.join(root, f"boot/vmlinuz-{version}"))
    initrd = read(os.path.join(root, f"boot/initrd.img-{version}"))
    dtb = read(root.rstrip("/") + DTB.format(version))
    lines = read(root.rstrip("/") + CMDLINE).decode().split("\n")
    cmd = " ".join(" ".join(x.split()) for x in lines if x.strip() and not x.lstrip().startswith("#"))
    tag = hashlib.sha256(b"".join(hashlib.sha256(x).digest() for x in (kernel, initrd, dtb, cmd.encode()))).hexdigest()
    return bootimg.build(kernel, initrd, dtb, f"{cmd} phonectl.image={version}.{tag[:8]}")


def online():
    r = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True, check=False)
    return bool(r.stdout.strip())


def install_kernel(version):
    """Called after every initramfs update on the phone."""
    img = make_image(version)
    with slots.opened() as s:
        if s.start_trial(img, s.running_root(), need_net=online()):
            print(f"phonectl: kernel {version} is installed for a trial at the next boot")


class Bundle:
    """The release archive: manifest.json plus the files it lists."""

    def __init__(self, path):
        self.zip = zipfile.ZipFile(path)
        self.manifest = json.loads(self.zip.read("manifest.json"))
        if self.manifest.get("format") != 1 or self.manifest.get("device") != device.PRODUCT:
            raise ValueError(f"this archive is not for the {device.MODEL} ({device.PRODUCT})")

    def copy(self, name, write):
        """Feeds a file through write() and checks it afterwards."""
        want, h = self.manifest["files"][name], hashlib.sha256()
        size = 0
        with self.zip.open(name) as f:
            while chunk := f.read(1 << 20):
                h.update(chunk)
                size += len(chunk)
                write(chunk)
        if h.hexdigest() != want["sha256"] or size != want["size"]:
            raise ValueError(f"checksum of {name} is wrong")

    def bytes(self, name):
        out = []
        self.copy(name, out.append)
        return b"".join(out)


def carry_over(old, new):
    """Identity of the machine that a reinstalled system keeps."""
    for p in hw.paths(old + "/etc/ssh/ssh_host_*"):
        shutil.copy2(p, os.path.join(new, "etc/ssh"))


def install_system(path, seed=None, log=print):
    """Unpack a bundle into the unused root subvolume and boot it on trial."""
    b = Bundle(path)
    log(f"bundle {b.manifest['version']}, checking")
    image = b.bytes("boot.img")
    with slots.opened() as s:
        st = s.load()
        if st["trial"]:
            raise slots.SlotError("another update is on trial; reboot or run 'phonectl rollback' first")
        if s.running_root() != st["active"]:
            raise slots.SlotError("the running system is not the active one; reboot first")
        root = "@b" if st["active"] == "@a" else "@a"
        dest = os.path.join(s.top, root)
        remove_subvolume(dest)
        need = b.manifest["files"]["rootfs.tar.zst"].get("unpacked", 0) + KEEP
        if shutil.disk_usage(s.top).free < need:
            raise slots.SlotError(f"not enough free space, {need >> 20} MiB are needed")
        try:
            run("btrfs", "-q", "subvolume", "create", dest)
            log(f"unpacking the system into {root}")
            p = subprocess.Popen(["tar", "--zstd", "-xpf", "-", "--numeric-owner", "--xattrs",
                                  "--xattrs-include=*", "-C", dest], stdin=subprocess.PIPE)
            try:
                b.copy("rootfs.tar.zst", p.stdin.write)
            finally:
                p.stdin.close()
                code = p.wait()
            if code:
                raise ValueError("unpacking failed")
            carry_over("/", dest)
            state.put(os.path.join(dest, "var/lib/phonectl"), "seed.json", seed or firstboot.current_seed())
            run("sync", "-f", s.top)
        except BaseException:
            remove_subvolume(dest)
            raise
        log("installing the boot image")
        s.start_trial(image, root, need_net=online())
    log(f"done: {b.manifest['version']} starts at the next boot and replaces this system if it is healthy")


def remove_subvolume(path):
    if os.path.isdir(path):
        # systemd creates nested subvolumes, e.g. /var/lib/portables
        r = run("btrfs", "subvolume", "list", "-o", path, capture_output=True, text=True).stdout
        top = os.path.dirname(path)
        for line in sorted((x.split(" path ", 1)[1] for x in r.splitlines()), reverse=True):
            run("btrfs", "-q", "subvolume", "delete", os.path.join(top, line))
        run("btrfs", "-q", "subvolume", "delete", path)
