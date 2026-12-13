#!/bin/sh
set -eu
export LC_ALL=C
mode=${1:-all}
case "$mode" in
	all | daemon) ;;
	*) exit 2 ;;
esac
src=$(pwd -P)
work=${BUILD_DIR:-"$src/build"}
mkdir -p "$work"
cd "$work"
work=$(pwd -P)
dest=$work/dist
mkdir -p "$dest"
test ! -e base || {
	echo "Use an empty BUILD_DIR" >&2
	exit 1
}
fetch() {
	if [ ! -f "$1" ]; then
		curl -fLsS --retry 3 "$2" -o "$1.part"
		mv "$1.part" "$1"
	fi
}
asset=thingino-mercusys_mc510_t23n_sc3332_wq9001.bin
tag=https://github.com/WLTB-Gino/thingino-firmware/releases/download/mc510-profile-test
fetch base.bin "$tag/$asset"
fetch toolchain.tgz https://github.com/themactep/thingino-firmware/releases/download/toolchain-x86_64/thingino-toolchain-x86_64_xburst1_uclibc_gcc16-linux-mipsel.tar.gz
fetch motors.tgz "https://codeload.github.com/$MOTORS_FORK/thingino-motors/tar.gz/$MOTORS_REV"
fetch driver.tgz https://codeload.github.com/sstepansky/tmi8152-spi-dev/tar.gz/4d5a666b77bc2af57cd00af20a088107c60d017e
fetch jct.tgz https://codeload.github.com/themactep/jct/tar.gz/refs/tags/v1.2.1
archives="toolchain motors jct driver"
if [ "$mode" = daemon ]; then
	grep -E '  (base\.bin|(toolchain|motors|jct|driver)\.tgz)$' "$src/sources.sha256" >daemon.inputs
	test "$(wc -l <daemon.inputs)" -eq 5
	sha256sum -c daemon.inputs
else
	fetch onvif.tgz "https://codeload.github.com/themactep/thingino-onvif/tar.gz/$ONVIF_REV"
	fetch mbed.tgz https://codeload.github.com/Mbed-TLS/mbedtls/tar.gz/refs/tags/mbedtls-3.6.7
	fetch mxml.tgz https://github.com/michaelrsweet/mxml/releases/download/v4.0.4/mxml-4.0.4.tar.gz
	sha256sum -c "$src/sources.sha256"
	archives="$archives onvif mbed mxml"
fi
unsquashfs -no-xattrs -o 1966080 -d base base.bin
grep -F 'gino/mercusys-mc510-profile+add644e,' base/etc/os-release
for name in $archives; do
	mkdir "$name"
	tar xzf "$name.tgz" --strip-components=1 -C "$name"
done
patch -d motors -p1 --fuzz=0 <"$src/patches/motors.patch"
cross=$work/toolchain/bin/mipsel-linux-
inc="-I$work/jct/src -I$src/src"
libs="-L$work/base/lib -Wl,-rpath-link,$work/base/lib -Wl,-z,max-page-size=4096 -Wl,--gc-sections"
ram=$dest/ram
motor_target=all
if [ "$mode" = daemon ]; then
	motor_target=motor-daemon
	mkdir "$ram"
else
	cp -R "$src/ram" "$dest/"
fi
make -C motors -j2 "$motor_target" WS="$WS" WS_TLS="$WS_TLS" MC510_RAM=1 CROSS_COMPILE="$cross" \
	CFLAGS="-Os -Wall -Wextra -Werror -ffunction-sections -fdata-sections -DMOTORS_BUILD_VERSION='\"c257c2d-mc510-ram\"' $inc" LDFLAGS="$libs -s"
install -m 755 motors/motor-daemon "$ram/motors-daemon"
"${cross}gcc" -Wall -Wextra -Werror -fPIC -shared -Idriver "$src/tests/driver.c" -o mock.so
if [ "$mode" = daemon ]; then
	python3 "$src/tests/elf.py" base "$ram" --daemon
	python3 -u "$src/tests/age.py" base "$ram/motors-daemon" mock.so
	(cd "$ram" && sha256sum motors-daemon)
	exit 0
fi

patch -d onvif -p1 --fuzz=0 <"$src/patches/onvif.patch"
inc="$inc -I$work/mbed/include"
(
	cd mxml
	CC="${cross}gcc" AR="${cross}ar" RANLIB="${cross}ranlib" ./configure --host=mipsel-linux --disable-shared --enable-static
	make -j2 libmxml4.a
)
make -C onvif -j2 onvif_simple_server HAVE_MBEDTLS=y CC="${cross}gcc $inc $libs" STRIP="${cross}strip" MXML_CFLAGS="-I$work/mxml" MXML_LIBS="$work/mxml/libmxml4.a -lm"
chmod 700 "$ram"
chmod 755 "$ram"/*.sh
install -m 755 motors/motor "$ram/motors"
install -m 755 onvif/onvif_simple_server "$ram/onvif.cgi"
(
	cd base
	sha256sum usr/bin/motors usr/bin/motors-daemon usr/bin/jct.real var/www/onvif/onvif.cgi lib/modules/*/extra/motor.ko lib/libjct.so.1 lib/libmbedcrypto.so.16 lib/libc.so.0 lib/ld-uClibc.so.0 >"$work/orig"
	sed 's|  |  /|' "$work/orig" >"$ram/base.sha256"
)
(
	cd "$ram"
	sha256sum motors motors-daemon onvif.cgi >../SHA256SUMS
	sha256sum motors motors-daemon onvif.cgi ptz.sh session.sh ptz.json base.sha256 >SHA256SUMS
)
python3 "$src/tests/elf.py" base "$ram" >"$dest/ELF.txt"
cat "$dest/ELF.txt"
if ! python3 -u "$src/tests/exercise.py" base "$ram" mock.so >"$dest/QEMU.txt" 2>&1; then
	cat "$dest/QEMU.txt"
	exit 1
fi
cat "$dest/QEMU.txt"
cp "$src/README.md" "$src/RELATORIO.md" "$dest/"
mkdir -p "$dest/source"
cp -R "$src/Makefile" "$src/build.sh" "$src/sources.sha256" "$src/tests" "$src/patches" "$src/src" "$src/ram" "$src/"*.md "$dest/source/"
cp onvif/LICENSE "$dest/source/LICENSE-ONVIF"
cp mxml/LICENSE "$dest/source/LICENSE-MXML"
cp motors.tgz onvif.tgz mxml.tgz jct.tgz "$dest/source/"
(cd "$dest" && tar --owner=0 --group=0 -cf mc510-ptz-ram.tar -C ram . && sha256sum mc510-ptz-ram.tar >mc510-ptz-ram.tar.sha256)
mkdir -m 700 "$work/unpack"
(
	cd "$work/unpack"
	qemu-mipsel -L "$work/base" "$work/base/bin/busybox" tar xf "$dest/mc510-ptz-ram.tar"
	test "$(stat -c %a .)" = 700
	test -x session.sh && test -x ptz.sh && test -x motors && test -x motors-daemon && test -x onvif.cgi
	qemu-mipsel -L "$work/base" "$work/base/bin/busybox" sha256sum -c SHA256SUMS
)
cat "$dest/SHA256SUMS"
