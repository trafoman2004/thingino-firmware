#!/bin/sh
set -eu
export LC_ALL=C
motor=${0%/*}/motors
case "${1:-}" in
	stop)
		exec "$motor" -d s
		;;
	vector)
		[ "$#" = 3 ] || exit 2
		mode=v
		x=$2
		y=$3
		;;
	absolute)
		[ "$#" = 5 ] && [ "$4" = 0 ] || exit 2
		mode=h
		tx=$2
		ty=$3
		x=$5
		y=0
		;;
	*) exit 2 ;;
esac
values=$(awk -v x="$x" -v y="$y" '
function speed(v,  n) {
 if (v !~ /^[-+]?([0-9]+([.][0-9]*)?|[.][0-9]+)$/ || v+0 < -1 || v+0 > 1) exit 2
 if (v+0 == 0) return 0
 n=int((v < 0 ? -v : v)*1000 + 0.5)
 return (v < 0 ? -1 : 1)*(n < 50 ? 50 : n)
}
BEGIN { sx=speed(x); sy=speed(y); print sx,sy }')
read -r sx sy <<END
$values
END
if [ "$mode" = h ]; then
	[ "$sx" -ge 0 ] || exit 2
	[ "$sx" -ne 0 ] || sx=50
	exec "$motor" -d h -x "$tx" -y "$ty" -s "$sx"
fi
if [ "$sx" = 0 ] && [ "$sy" = 0 ]; then
	exec "$motor" -d s
fi
exec "$motor" -d v -x "$sx" -y "$sy"
