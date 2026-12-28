#!/bin/bash
set -euo pipefail
base=mc510-motors-v2
out=$(dirname "$(dirname "$(find output -name "thingino-$CAMERA.bin" -print -quit)")")
full="$out/images/thingino-$CAMERA.bin"
test -f "$full"
mkdir -p logs dist/config
exec > >(tee logs/verification.log) 2>&1
tmp=$(mktemp -d)
root=$tmp/root
unsquashfs -no-xattrs -o 2097152 -d "$root" "$full"
python3 "$base/tests/image.py" "$out" "$root" "$full"
sh -n "$root/etc/init.d/S59motor"
cp "$root"/usr/bin/{motors,motors-daemon} "$root/var/www/onvif/onvif.cgi" dist/
cp "$root"/etc/{thingino.json,onvif.json,fw_env.config,init.d/S59motor} dist/config/
cp "$out/.config" dist/config/buildroot.config
cp "$(dirname "$(find "$out"/build/linux-* -path '*/include/config/kernel.release' -print -quit)")/../../.config" dist/config/kernel.config
cp "$out/build/uboot-2026.10/.config" dist/config/uboot.config
python3 "$base/tests/elf.py" "$root" dist
cp dist/{motors,motors-daemon,onvif.cgi} "$tmp/"
"$out/host/bin/mipsel-linux-gcc" -shared -fPIC -I "$out"/build/spi-tmi8152-* "$base/tests/driver.c" -o "$tmp/mock.so"
python3 "$base/tests/exercise.py" "$tmp" "$root/etc/thingino.json" "$root"
python3 "$base/tests/soap.py" "$tmp" "$root" "$root/var/www/onvif" "$root/etc/thingino.json" "$root/usr/sbin/ptz_presets"
cp "$full" dist/
cp -r "$base" dist/
git rev-parse HEAD >dist/commit.txt
git archive -o dist/source.tar.gz HEAD
(cd dist && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >"$tmp/sums")
mv "$tmp/sums" dist/SHA256SUMS
