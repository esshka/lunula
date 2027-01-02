#!/bin/sh
# Build bin/lunula from source. Needs python3 and a C compiler, only for stage 0.
#   seed.py   translates the compiler to C          -> stage 0
#   stage 0   compiles the compiler with itself     -> stage 1
#   stage 1   compiles the compiler with itself     -> must equal stage 1
# On a system that our own code generator does not know, stages 1 and 2 are LLVM IR and need clang.
set -e
cd "$(dirname "$0")/.."
export LUNULA_HOME="$PWD"
CC=${CC:-clang}; command -v "$CC" > /dev/null || CC=cc
case "$(uname -s)-$(uname -m)" in Darwin-arm64|Linux-aarch64|Linux-x86_64) own=${LUNULA_BACKEND:-own} ;; *) own=llvm ;; esac
export LUNULA_BACKEND="$own"
mkdir -p build bin
python3 boot/seed.py compiler/main.lun build/seed.c
$CC -O1 -fwrapv -w build/seed.c -o build/stage0
if [ "$own" = own ]; then
  build/stage0 build compiler/main.lun -o build/stage1
  build/stage1 build compiler/main.lun -o build/stage2
  a=build/stage1; b=build/stage2; what="bytes, no LLVM"
else
  build/stage0 emit-llvm compiler/main.lun build/stage1.ll
  $CC -O2 -Wno-override-module build/stage1.ll -o build/stage1 -lm
  build/stage1 emit-llvm compiler/main.lun build/stage2.ll
  a=build/stage1.ll; b=build/stage2.ll; what="bytes of LLVM IR"
fi
cmp "$a" "$b" || { echo "bootstrap: stage 1 and stage 2 differ" >&2; exit 1; }
rm -f bin/lunula; cp build/stage1 bin/lunula
bin/lunula build tools/lisp.lun -o bin/lisp
bin/lunula build tools/hot.lun -o bin/lunula-hot
bin/lunula build tools/lsp.lun -o bin/lunula-lsp
echo "fixed point: stage 1 == stage 2 ($(wc -c < "$a" | tr -d ' ') $what)"
echo "built bin/lunula, bin/lisp, bin/lunula-hot and bin/lunula-lsp"
