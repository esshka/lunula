#!/usr/bin/env python3
"""crypto/random-bytes gives what the system gives. It, and a program with a Map, stop if the system fails."""
import os, subprocess, sys, tempfile
FAKE = '''#include <stddef.h>
#include <stdlib.h>
#include <string.h>
int fake(void *p, size_t n) {
  if (n > 256 || (n == 8 && getenv("FAIL_8")) || (n == 88 && getenv("FAIL_LAST"))) return -1;   /* 600 = 256 + 256 + 88 */
  memset(p, 0xa5, n); return 0;
}
#ifdef __APPLE__
int getentropy(void *, size_t);
__attribute__((used, section("__DATA,__interpose"))) static void *pair[] = { (void *)fake, (void *)getentropy };
#else
int getentropy(void *p, size_t n) { return fake(p, n); }
#endif
'''
fails = 0
def check(ok, what, r):
    global fails
    if not ok: fails += 1; print(f'  FAIL {what}: status {r.returncode}\n{r.stdout[:200]}\n{r.stderr[:200]}')

with tempfile.TemporaryDirectory() as d:
    open(f'{d}/fake.c', 'w').write(FAKE)
    subprocess.run(['clang', '-shared', '-fPIC', f'{d}/fake.c', '-o', f'{d}/fake.so'], check=True)
    # A dynamic executable lets the loader interpose getentropy. Test direct Linux failures in standalone.py.
    def dynamic(source):
        open(f'{d}/m.lun', 'w').write(source.replace('(defn main []', '(defn main [] (ignore (sys/pid))'))
        subprocess.run(['bin/lunula', 'build', f'{d}/m.lun', '-o', f'{d}/p'], check=True)
    dynamic(open('tests/secrets.lun').read())
    fake = {**os.environ, 'DYLD_INSERT_LIBRARIES' if sys.platform == 'darwin' else 'LD_PRELOAD': f'{d}/fake.so'}
    run = lambda env: subprocess.run([f'{d}/p'], env=env, capture_output=True, text=True)
    r = run(os.environ); check(r.returncode == 0 and len(r.stdout) == 1201 and 'a5a5a5a5' not in r.stdout, 'the real source', r)
    r = run(fake); check(r.stdout == 'a5' * 600 + '\n', 'each byte is from the system', r)
    r = run({**fake, 'FAIL_LAST': '1'})
    check(r.returncode == 1 and r.stdout == '' and 'the system gives no random bytes' in r.stderr, 'a system that fails', r)
    dynamic('(defn main [] (def m (new (Map i64 i64))) (.put m 1 2) (println (.get-or m 1 0)))')
    fake.pop('LUNULA_HASH_SEED', None)
    r = run(fake); check(r.stdout == '2\n', 'a Map', r)
    r = run({**fake, 'FAIL_8': '1'}); check(r.returncode == 1 and r.stdout == '' and 'the system gives no random bytes' in r.stderr, 'no secret for a Map', r)
sys.exit(fails != 0)
