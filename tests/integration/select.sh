#!/bin/sh
# Root selection in the initramfs against prepared boot states.
# usage: select.sh [shell]   e.g. "busybox sh" or dash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
if [ -z "${INNER:-}" ]; then
	for s in "${1:-sh}" "busybox sh"; do INNER=1 $s "$0"; done
	exit
fi
. "$here/../../src/overlay/usr/share/cupid/initramfs/cupid-select.sh"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
CUPID_TOP=$T CUPID_BOOT_CUR=$T/cur CUPID_BOOT_ALT=$T/alt
n=0
expect() { # what got want
	n=$((n + 1))
	[ "$2" = "$3" ] || { echo "FAIL $1: got '$2', expected '$3'"; exit 1; }
}
setup() { printf "$1" >"$T/boot-state"; }

rm -f "$T/boot-state"; select_root x; expect "no state file" "$CUPID_ACTION $CUPID_ROOT" "boot @a"
setup 'active=@b\ntrial=\n'; select_root x; expect "no trial" "$CUPID_ACTION $CUPID_ROOT" "boot @b"
setup 'active=@a\ntrial=@b\ntrial_image=new\ntries=2\n'
select_root old; expect "bootloader went back" "$CUPID_ACTION $CUPID_ROOT $(state_get tries)" "boot @a 2"
select_root new; expect "try 1" "$CUPID_ROOT $(state_get tries)" "@b 1"
select_root new; expect "try 2" "$CUPID_ROOT $(state_get tries)" "@b 0"

head -c 409600 /dev/urandom >"$T/alt"; head -c 819200 /dev/urandom >"$T/cur"
cp "$T/cur" "$T/before"
len=204800 sha=$(head -c 204800 "$T/alt" | sha256sum | cut -d' ' -f1)
echo "good_len=$len" >>"$T/boot-state"; echo "good_sha=$sha" >>"$T/boot-state"
select_root new >/dev/null
expect "exhausted" "$CUPID_ACTION $(state_get failed)-$(state_get trial)-$(state_get active)" "reboot new--@a"
expect "image restored" "$(head -c $len "$T/cur" | sha256sum | cut -d' ' -f1)" "$sha"
expect "rest untouched" "$(tail -c +$((len + 1)) "$T/cur" | cksum)" "$(tail -c +$((len + 1)) "$T/before" | cksum)"

setup "active=@a\ntrial=@b\ntrial_image=new\ntries=0\ngood_len=$len\ngood_sha=wrong\n"
cp "$T/before" "$T/cur"
select_root new >/dev/null; expect "damaged copy" "$CUPID_ACTION $CUPID_ROOT" "boot @a"
expect "damaged copy not used" "$(cksum <"$T/cur")" "$(cksum <"$T/before")"
setup 'active=@a\ntrial=@b\ntrial_image=new\ntries=junk\n'
select_root new >/dev/null; expect "damaged state" "$CUPID_ACTION $CUPID_ROOT" "boot @a"
echo "ok: $n checks"
