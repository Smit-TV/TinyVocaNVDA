#!/bin/sh
# The Windows (x64) libraries of lib/native and lib/espeakng_loader, built with zig (pip install ziglang).
# Usage: ZIG="python -m ziglang" build.sh <sources> <output folder>. <sources> has: quickjs (quickjs-ng v0.19.0),
# rubberband-4.0.0, sonic (waywardgeek/sonic b93885dc), espeak-ng-1.52.0, arz (espeak-ng-arz.tar.gz unpacked)
HERE=$(cd "$(dirname "$0")" && pwd); S=$(cd "$1" && pwd); O=$(cd "$2" && pwd)
ZIG=${ZIG:-"python3 -m ziglang"}
FLAGS="-target x86_64-windows-gnu -mcpu=x86_64_v2 -shared -s -DNDEBUG -fno-sanitize=undefined -w"
$ZIG cc $FLAGS -O2 -D_GNU_SOURCE -DWIN32_LEAN_AND_MEAN -D_WIN32_WINNT=0x0A00 -I"$S/quickjs" "$HERE/tvfjs.c" \
	"$S/quickjs/quickjs.c" "$S/quickjs/libregexp.c" "$S/quickjs/libunicode.c" "$S/quickjs/dtoa.c" -o "$O/tvfjs.dll" &
$ZIG cc $FLAGS -O2 "$S/sonic/sonic.c" "$HERE/sonic.def" -o "$O/sonic.dll" &
$ZIG c++ $FLAGS -O3 -DNOMINMAX -D_USE_MATH_DEFINES -I"$S/rubberband-4.0.0" \
	"$S/rubberband-4.0.0/single/RubberBandSingle.cpp" "$HERE/rubberband.def" -o "$O/rubberband.dll" &
espeak() { # <source folder> <file name>
	E="$1/src/libespeak-ng"
	(cd "$E" && $ZIG cc $FLAGS -O2 -std=gnu11 -fwrapv -DLIBESPEAK_NG_EXPORT=1 -DPATH_ESPEAK_DATA='"."' -include "$HERE/espeak/utf8files.h" \
		-I"$HERE/espeak" -I"$1/src/include" -I"$1/src/ucd-tools/src/include" \
		$(ls *.c | grep -v "mbrowrap\|compilembrola\|sPlayer\|synth_mbrola\|event.c\|fifo.c\|espeak_command.c") \
		../ucd-tools/src/*.c -ladvapi32 -o "$O/$2")
}
espeak "$S/arz" espeak-arz.dll &
espeak "$S/espeak-ng-1.52.0" espeak-ng.dll &
wait
rm -f "$O"/*.lib "$O"/*.pdb
ls -la "$O"
