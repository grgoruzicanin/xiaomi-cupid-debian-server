# Chooses the root subvolume. No side effects besides the boot state file and,
# when an update has used up its tries, the boot partition.
# The rules are explained in cupid/slots.py; tests/integration/select.sh runs
# this file against prepared states.

state_get() { sed -n "s/^$1=//p" "$CUPID_TOP/boot-state" 2>/dev/null | head -n1; }

# state_set key value [key value ...]
state_set() {
	cp "$CUPID_TOP/boot-state" "$CUPID_TOP/boot-state.new" || return 1
	while [ $# -ge 2 ]; do
		if grep -q "^$1=" "$CUPID_TOP/boot-state.new"; then
			sed -i "s/^$1=.*/$1=$2/" "$CUPID_TOP/boot-state.new" || return 1
		else
			echo "$1=$2" >>"$CUPID_TOP/boot-state.new" || return 1
		fi
		shift 2
	done
	sync
	mv "$CUPID_TOP/boot-state.new" "$CUPID_TOP/boot-state" && sync
}

# $1 = image id of the running kernel
# sets CUPID_ROOT, or CUPID_ACTION=reboot
select_root() {
	CUPID_ACTION=boot
	CUPID_ROOT=$(state_get active)
	CUPID_ROOT=${CUPID_ROOT:-@a}
	trial=$(state_get trial)
	if [ -z "$trial" ] || [ "$(state_get trial_image)" != "$1" ]; then
		return 0
	fi
	tries=$(state_get tries)
	if [ "${tries:-0}" -gt 0 ] 2>/dev/null; then
		state_set tries $((tries - 1)) && CUPID_ROOT=$trial
		return 0
	fi
	echo "The update failed to start. Restoring the previous system."
	len=$(state_get good_len)
	sha=$(state_get good_sha)
	if [ "${len:-0}" -gt 0 ] && [ "$(head -c "$len" "$CUPID_BOOT_ALT" | sha256sum | cut -d' ' -f1)" = "$sha" ]; then
		# header last, so that a half-written image is never started
		dd if="$CUPID_BOOT_ALT" of="$CUPID_BOOT_CUR" bs=4096 skip=1 seek=1 count=$((len / 4096 - 1)) conv=notrunc 2>/dev/null &&
			sync && dd if="$CUPID_BOOT_ALT" of="$CUPID_BOOT_CUR" bs=4096 count=1 conv=notrunc 2>/dev/null && sync &&
			[ "$(head -c "$len" "$CUPID_BOOT_CUR" | sha256sum | cut -d' ' -f1)" = "$sha" ] &&
			state_set failed "$1" trial "" trial_image "" trial_net "" tries "" &&
			CUPID_ACTION=reboot && return 0
	fi
	echo "The saved boot image is not usable; continuing with the previous system."
}
