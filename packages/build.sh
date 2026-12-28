#!/bin/bash
# Builds phonectl-server_*.deb (software) and phonectl-firmware_*.deb (firmware)
# usage: packages/build.sh WORKDIR
set -euo pipefail
top=$(cd "$(dirname "$0")/.." && pwd)
work=$(mkdir -p "$1" && cd "$1" && pwd)
. "$top/versions.env"
SOURCE_DATE_EPOCH=$(date -u -d "${DEBIAN_SNAPSHOT:0:8}" +%s)
export SOURCE_DATE_EPOCH
version=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$top/src/phonectl/__init__.py")
out=${work:?}/debs
dl=${work:?}/dl
mkdir -p "$out" "$dl"

fetch() { # url sha256 file
	if [ -f "$dl/$3" ] && echo "$2  $dl/$3" | sha256sum -c --quiet 2>/dev/null; then return; fi
	curl -fsSL --retry 3 -o "$dl/$3.part" "$1"
	echo "$2  $dl/$3.part" | sha256sum -c --quiet
	mv "$dl/$3.part" "$dl/$3"
}

# Every package tree is assembled in a fresh temporary directory
tmp=$(mktemp -d "$work/pkg.XXXXXX")
trap 'rm -r -- "${tmp:?}"' EXIT

pack() { # tree
	find "$1" -type d -exec chmod 755 {} +
	(cd "$1" && find . -path ./DEBIAN -prune -o -type f -printf '%P\n' | LC_ALL=C sort | tr '\n' '\0' | xargs -0r md5sum >DEBIAN/md5sums)
	find "$1" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
	dpkg-deb --root-owner-group -Zxz -b "$1" "$out/"
}

# --- software ---------------------------------------------------------------
t=$tmp/server
mkdir -p "$t/DEBIAN" "$t/usr/lib/python3/dist-packages/phonectl"
cp -r "$top/src/overlay/." "$t/"
find "$t" -type d -name __pycache__ -prune -exec rm -r -- {} +
cp "$top"/src/phonectl/*.py "$t/usr/lib/python3/dist-packages/phonectl/"
find "$t" -type f -exec chmod 644 {} +
chmod 755 "$t"/usr/bin/* "$t"/usr/lib/phonectl/* "$t"/usr/lib/systemd/system-{generators,shutdown}/* \
	"$t"/usr/share/initramfs-tools/hooks/* "$t"/etc/initramfs/post-update.d/* \
	"$t"/usr/share/phonectl/initramfs/phonectl-mount
sed "s/@VERSION@/$version/" "$top/packages/server.control" >"$t/DEBIAN/control"
(cd "$t" && find etc -type f | LC_ALL=C sort | sed 's|^|/|') >"$t/DEBIAN/conffiles"
for s in postinst prerm postrm; do install -m755 "$top/packages/server.$s" "$t/DEBIAN/$s"; done
pack "$t"

# --- firmware ---------------------------------------------------------------
fetch "$FW_DEVICE_URL" "$FW_DEVICE_SHA256" firmware-device.tar.gz
fetch "$FW_LINUX_URL/a730_sqe.fw" "$FW_SQE_SHA256" a730_sqe.fw
fetch "$FW_LINUX_URL/gmu_gen70000.bin" "$FW_GMU_SHA256" gmu_gen70000.bin
fetch "$FW_VENDOR_URL/vpu20_4v.mbn" "$FW_VPU_SHA256" vpu20_4v.mbn
mkdir "$tmp/fw"
tar -xzf "$dl/firmware-device.tar.gz" -C "$tmp/fw" --strip-components=1
t=$tmp/firmware
fwdir=$(PYTHONPATH=$top/src python3 -c 'from phonectl.device import FIRMWARE_DIR; print(FIRMWARE_DIR)')
d=$t/usr/lib/firmware/$fwdir
mkdir -p "$t/DEBIAN" "$d"
# left out: camera lens, sensor hub and compute coprocessors, unused by a server
for f in adsp.mbn adspr.jsn adspua.jsn ipa_fws.mbn modem.mbn modemr.jsn modem_pr; do
	cp -r "$tmp/fw/$f" "$d/"
done
cp "$dl/vpu20_4v.mbn" "$d/"
cp "$tmp/fw/a730_zap.mbn" "$dl/a730_sqe.fw" "$dl/gmu_gen70000.bin" "$t/usr/lib/firmware/qcom/"
find "$t" -type f -exec chmod 644 {} +
sed "s/@VERSION@/1.0+git${FW_DEVICE_COMMIT:0:8}/" "$top/packages/firmware.control" >"$t/DEBIAN/control"
pack "$t"
ls -l "$out"
