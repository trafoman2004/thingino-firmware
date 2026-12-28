#!/bin/sh
set -eu
base=$(pwd)/mc510-motors-v2
profile=$(pwd)/configs/cameras/mercusys_mc510_t23n_sc3332_wq9001/thingino.json
dir=$(mktemp -d)
cd "$dir"
fetch() {
	mkdir "$1"
	curl -fsSL --retry 3 "https://codeload.github.com/$2/tar.gz/$3" -o "$1.tar.gz"
	tar xf "$1.tar.gz" --strip-components=1 -C "$1"
}
fetch motors thingino/thingino-motors c43ccb36408587ddad3fa726d11f5d62fdedd503
fetch driver sstepansky/tmi8152-spi-dev 4d5a666b77bc2af57cd00af20a088107c60d017e
fetch jct themactep/jct refs/tags/v1.2.1
make -C jct static
cd motors
make test
make sim INCLUDE_DIRS="-I$dir/jct/src" LIB_DIRS="-L$dir/jct"
sh tests/e2e.sh
patch -p1 --fuzz=0 <"$base/patches/thingino-motors.patch"
make test
make BACKENDS=vendor INCLUDE_DIRS="-I$dir/jct/src -I$dir/driver" LIB_DIRS="-L$dir/jct"
cc -fPIC -shared -I"$dir/driver" "$base/tests/driver.c" -o mock.so
python3 "$base/tests/exercise.py" "$dir/motors" "$profile"
