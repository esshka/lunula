#!/bin/bash
# Linux only. Keep the harness, LLVM oracle and programs under test separate from the compiler.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/tools" "$tmp/src"
# Programs under test run commands, including node in soundness.lun. Only
# generated run/test programs get these tools. Compiler shells keep the empty PATH.
for tool in base64 cat chmod grep kill ln node printf rm sh sha256sum sleep sort tail tee touch tr true wc; do
  ln -s "$(type -P "$tool")" "$tmp/tools/$tool"
done
cp -R bin boot compiler std tools tests docs bench examples web Makefile README.md CHANGELOG.md "$tmp/src/"
cd "$tmp/src"
mkdir build
mv bin/lunula bin/compiler
# Apply the test environment only when the loader starts a generated program.
# The wrapper resets PATH again for nested invocations of bin/lunula.
clang -shared -fPIC -o "$tmp/path.so" -x c - <<'C'
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
__attribute__((constructor)) static void test_path(void) {
    char path[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", path, sizeof(path)-1);
    if (n < 0) _exit(125);
    path[n] = 0;
    const char *name = strrchr(path, '/') + 1;
    if ((strncmp(name, "lunula-", 7) == 0 && n >= 4 && !strcmp(path+n-4, "-run")) ||
        (strstr(path, "/lunula-") && strstr(path, "-test/t"))) {
        if (setenv("PATH", getenv("TEST_TOOLS"), 1)) _exit(125);
        unsetenv("LD_PRELOAD");
    }
}
C
cat >bin/lunula <<'SH'
#!/bin/bash
if [[ ${LUNULA_BACKEND:-} != llvm ]]; then
  export PATH=/nonexistent LD_PRELOAD="$TEST_LIBRARY"
fi
exec -a "$0" "$TEST_COMPILER" "$@"
SH
chmod +x bin/lunula
export TEST_COMPILER="$PWD/bin/compiler" TEST_TOOLS="$tmp/tools" TEST_LIBRARY="$tmp/path.so"
tests/all.sh "$@"
