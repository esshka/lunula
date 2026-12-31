#!/bin/sh
# Compile a program and run it under AddressSanitizer. usage: tests/asan.sh file.lun
set -e
t=$(mktemp -d); here=$(dirname "$0")
"$here/../bin/lunula" build --emit-ir "$1" -o "$t/a.ll"
sed -E 's/^(define .*)nounwind/\1nounwind sanitize_address/' "$t/a.ll" > "$t/b.ll"
${CC:-clang} -Wno-override-module -O1 -fsanitize=address -c "$t/b.ll" -o "$t/b.o"
${CC:-clang} -fsanitize=address "$t/b.o" -o "$t/b" -lm 2>/dev/null || gcc -fsanitize=address "$t/b.o" -o "$t/b" -lm
ASAN_OPTIONS=detect_leaks=${LEAKS:-0} "$t/b"; rc=$?
rm -rf "$t"; exit $rc
