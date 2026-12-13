#!/bin/sh
set -eu
umask 077
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
D=/run/mc510-ptz
W=/var/www/onvif
M=/sys/module/motor/parameters
OLD=/usr/bin/motors-daemon
state=$D/session
die() {
	echo "$*" >&2
	exit 1
}
tmpfs() {
	awk -v p="$1" '$2==p && $3=="tmpfs" && $4 !~ /noexec/ {found=1} END {exit !found}' /proc/mounts
}
tmpfs /run || die "/run must be executable tmpfs"
[ "$(id -u)" = 0 ] || die "root required"
cd "$D"
[ "$(pwd -P)" = "$D" ] || die "unexpected directory"
[ "$(stat -c '%d' .)" = "$(stat -c '%d' /run)" ] || die "unsafe staging path"
[ "$(stat -c '%a:%u' .)" = 700:0 ] || die "staging directory must be root:0700"
cfg() { /usr/bin/jct.real /etc/thingino.json get "motors.$1"; }
expect() { [ "$2" = "$3" ] || die "$1: found $2, expected $3. No changes to hardware."; }
is_pid() {
	case "$1" in '' | *[!0-9]* | 0 | 1) return 1 ;; esac
	[ "$(readlink "/proc/$1/exe" 2>/dev/null)" = "$2" ]
}
wait_exit() {
	count=0
	while is_pid "$1" "$2"; do
		count=$((count + 1))
		[ "$count" -lt 50 ] || die "PID $1 still alive. No forced kill or second daemon."
		sleep 0.1
	done
}
stock_pid() {
	p=$(cat /run/motors-daemon 2>/dev/null) || return 1
	is_pid "$p" "$OLD" || return 1
	printf '%s\n' "$p"
}
stock_idle() {
	b=$(timeout 2 /usr/bin/motors -b) || return 1
	[ "$b" = 0 ] && [ ! -e /run/motors-active ]
}
mounted() { awk -v w="$W" '$2==w {found=1} END {exit !found}' /proc/mounts; }
preflight() {
	[ ! -e "$state" ] || die "session already exists; use rollback"
	if mounted; then die "ONVIF directory already mounted"; fi
	sha256sum -c SHA256SUMS
	sha256sum -c base.sha256
	grep -Fq 'gino/mercusys-mc510-profile+add644e,' /etc/os-release || die "release mismatch"
	[ -c /dev/motor ] || die "missing motor device"
	[ -x /usr/bin/jct.real ] || die "missing device or jct.real"
	expect ptz_service "$(readlink "$W/ptz_service")" onvif.cgi
	expect hmaxstep "$(cat "$M/hmaxstep")" 7850
	expect vmaxstep "$(cat "$M/vmaxstep")" 4200
	expect max_speed "$(cat "$M/max_speed")" 1000
	expect is_spi "$(cfg is_spi)" true
	expect steps_pan "$(cfg steps_pan)" 7850
	expect steps_tilt "$(cfg steps_tilt)" 4200
	echo "Driver timeout (ms) $(cat "$M/move_timeout_ms"). Original limits $(cfg speed_pan)/$(cfg speed_tilt)."
	for key in debug nolimits; do [ ! -e "$M/$key" ] || die "unexpected module option $key"; done
	original=$(stock_pid) || die "cannot verify original daemon"
	expect process "$(pidof motors-daemon)" "$original"
	stock_idle || die "stock daemon busy or unavailable"
	echo "Original daemon $original idle"
}
rollback() {
	[ -d "$state" ] || {
		echo "No active session"
		return
	}
	if [ -f "$state/pid" ]; then
		pid=$(cat "$state/pid")
		if is_pid "$pid" "$D/motors-daemon"; then
			"$D/motors" -d q || die "Stop not confirmed. Keep isolated and check the motor."
			kill -TERM "$pid"
			wait_exit "$pid" "$D/motors-daemon"
		elif [ -e "$state/ready" ] && [ ! -e "$state/parked" ]; then
			die "test daemon vanished; stop unconfirmed, do not start another daemon"
		fi
		: >"$state/parked"
	fi
	if mounted; then
		expect mount "$(stat -c '%d:%i' "$W")" "$(stat -c '%d:%i' "$state/www")"
		umount "$W"
	fi
	if ! stock_pid >/dev/null; then
		if pidof motors-daemon >/dev/null; then die "unknown daemon still running"; fi
		"$OLD" -p </dev/null >"$state/restore.log" 2>&1
		n=0
		until stock_pid >/dev/null && stock_idle; do
			n=$((n + 1))
			[ "$n" -le 40 ] || die "stock daemon not ready"
			sleep 0.1
		done
	fi
	stock_idle || die "original daemon not idle"
	expect ptz_service "$(readlink "$W/ptz_service")" onvif.cgi
	sha256sum -c base.sha256
	mv "$state" "$(mktemp -d "$D/closed.XXXXXX")/"
	echo "Stock daemon running with -p; original ONVIF restored"
}
on_failure() {
	rc=$?
	trap - EXIT HUP INT TERM
	rollback
	exit "$rc"
}
install_ram() {
	preflight
	# Greater than the original 5 s wait-before-move window.
	n=0
	while [ "$n" -lt 30 ]; do
		sleep 0.2
		stock_idle || die "late movement or failed status"
		n=$((n + 1))
	done
	mkdir "$state"
	trap on_failure EXIT
	trap 'exit 1' HUP INT TERM
	cp /etc/onvif.json "$D/onvif.json"
	/usr/bin/jct.real "$D/onvif.json" import "$D/ptz.json"
	for key in move_x_speed move_y_speed move_both_speed move_stop jump_to_abs jump_to_abs_speed; do
		expect "$key" "$(/usr/bin/jct.real "$D/onvif.json" get "ptz.$key")" "$(/usr/bin/jct.real "$D/ptz.json" get "ptz.$key")"
	done
	cp -a "$W" "$state/www"
	mv "$state/www/ptz_service" "$state/stock-ptz-link"
	cp "$D/onvif.cgi" "$state/www/ptz_service"
	chmod 755 "$state/www/ptz_service"
	for f in "$state"/www/ptz_service_files/Get*on*.xml; do
		sed -i -e 's/PT00H00M05S/PT0.75S/g' -e 's/PT00H01M40S/PT0.75S/g' -e 's/PT00H00M01S/PT0.1S/g' "$f"
	done
	expect pid "$(stock_pid)" "$original"
	stock_idle || die "motor not idle"
	kill -TERM "$original"
	wait_exit "$original" "$OLD"
	if pidof motors-daemon >/dev/null; then die "unexpected daemon"; fi
	"$D/motors-daemon" -p </dev/null >"$state/test.log" 2>&1 &
	pid=$!
	echo "$pid" >"$state/pid"
	n=0
	until "$D/motors" -i 2>/dev/null; do
		n=$((n + 1))
		[ "$n" -le 30 ] || die "test daemon not ready"
		sleep 0.1
	done
	is_pid "$pid" "$D/motors-daemon" || die "wrong test PID"
	: >"$state/ready"
	mount -n -o bind "$state/www" "$W"
	mounted || die "bind failed"
	expect overlay "$(stat -c '%d:%i' "$W")" "$(stat -c '%d:%i' "$state/www")"
	trap - EXIT HUP INT TERM
	echo "RAM session active. Roll back with $D/session.sh rollback"
}
case "${1:-}" in
	check) preflight ;;
	install) install_ram ;;
	rollback) rollback ;;
	*) die "usage: session.sh check|install|rollback" ;;
esac
