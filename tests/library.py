#!/usr/bin/env python3
"""(extern ... :from "library"): calls into a shared library that clang makes here, with both native backends and in a hot build."""
import os, platform, re, signal, subprocess, sys, tempfile, threading, time
D = os.environ['TMPDIR'] = tempfile.mkdtemp(); fails = 0
MAC = sys.platform == 'darwin'; EXT = 'dylib' if MAC else 'so'
OWN = ['own'] if platform.machine() in ('arm64', 'aarch64') else []
PATH = {'DYLD_LIBRARY_PATH' if MAC else 'LD_LIBRARY_PATH': D}

LIB = r'''
#include <stdarg.h>
#include <unistd.h>
__attribute__((constructor)) static void hello(void) { write(2, "LOADED\n", 7); }
int negate(int x) { return -x; }
double half(double x) { return x / 2; }
static long total;
void note(long x) { total += x; }
long noted(void) { return total; }
long many(long a, int b, double c, long d, long e, long f, long g, long h, int i, int j, long k, double l) {
  return a + 2*b + 3*(long)c + 4*d + 5*e + 6*f + 7*g + 8*h + 9*i + 10*j + 11*k + 12*(long)l; }
long sum(int n, ...) { va_list v; long s = 0; va_start(v, n); while (n--) s += va_arg(v, long); va_end(v); return s; }
double fsum(int n, ...) { va_list v; double s = 0; va_start(v, n); while (n--) s += va_arg(v, double); va_end(v); return s; }
/* names that the C library has too: the compiler must not take these for the ones that it knows */
#define NAME2(p, x) #p x
#define NAME(p, x) NAME2(p, x)
#define CALLED(x) __asm__(NAME(__USER_LABEL_PREFIX__, x))
long my_strlen(const char *s) CALLED("strlen");
long my_strlen(const char *s) { return 1000 + s[0]; }
long my_getpid(void) CALLED("getpid");
long my_getpid(void) { return -7; }
void *my_malloc(unsigned long n) CALLED("malloc");
void *my_malloc(unsigned long n) { static long cell[4]; cell[0] = n; return cell; }
void my_free(void *p) CALLED("free");
void my_free(void *p) { ((long *)p)[0] += 1; }
'''

def ok(good, what, out=''):
    global fails
    if not good: fails += 1; print(f'  FAIL {what}\n{out}')

def lunula(src, *cmd, env={}):
    open(f'{D}/p.lun', 'w').write(src)
    r = subprocess.run(['bin/lunula', *[f'{D}/p.lun' if c == '@' else c for c in cmd]], capture_output=True, text=True, env={**os.environ, **env})
    return r.returncode, r.stdout + r.stderr

def run(src, back, *args, env={}):
    """build with one backend; returns (exit status, output)"""
    rc, out = lunula(src, 'build', '@', '-o', f'{D}/p', env={'LUNULA_BACKEND': back, 'LUNULA_CHECK': '1', **env})
    if rc: return 'no build', out
    r = subprocess.run([f'{D}/p', *args], capture_output=True, text=True, env={**os.environ, **PATH})
    return r.returncode, r.stdout + r.stderr

def refused(src, code, words, *cmd):
    rc, out = lunula(src, *(cmd or ('check', '@')))
    ok(rc == 1 and f'error[{code}]' in out and all(w in out for w in words), f'{code} for {src[:90]}', out)

open(f'{D}/lib.c', 'w').write(LIB)
subprocess.run(['clang', '-shared', '-fPIC', '-fno-builtin', '-w', f'{D}/lib.c', '-o', f'{D}/libprobe.{EXT}'], check=True)

ALL = f'''(use std/effect [defeffect handle resume])
(extern negate [i32] -> i32 :from "libprobe")
(extern half [f64] -> f64 :from "libprobe")
(extern note [i64] :from "libprobe")
(extern noted [] -> i64 :from "libprobe")
(extern many [i64 i32 f64 i64 i64 i64 i64 i64 i32 i32 i64 f64] -> i64 :from "libprobe.{EXT}")
(extern (add-all "sum") [i32 &] -> i64 :from "{D}/libprobe.{EXT}")
(extern fsum [i32 &] -> f64 :from "libprobe")
(extern (len "strlen") [Ptr] -> i64 :from "libprobe")
(extern (cell "malloc") [i64] -> Ptr :from "libprobe")
(extern (drop-cell "free") [Ptr] :from "libprobe")
(extern (their-pid "getpid") [] -> i64 :from "libprobe")
(extern getpid [] -> i32)
(defeffect Ask (ask [n i64] -> i64))
(defn twice [x i64] -> i64 (negate (negate x)))
(defn main []
  (eprintln "START")
  (when (= (sys/argc) 1) (return))
  (eprintln (negate 5) " " (twice -9))
  (eprintln (half 5.0))
  (for [i 0 100000] (note i))
  (eprintln (noted))
  (eprintln (many 1 -2 3.5 4 5 6 7 8 -9 10 11 12.5))
  (eprintln (add-all 3 10 -20 30) " " (add-all 0) " " (add-all 9 1 2 3 4 5 6 7 8 9))
  (eprintln (fsum 2 1.5 2.25))
  (eprintln (len (core/cstr "A")))
  (def p (cell 41))
  (drop-cell p)
  (eprintln (raw/load i64 p 0))
  (def f (fn [x i64] -> i64 (negate x)))
  (eprintln (f 3))
  (eprintln (handle (+ (negate (ask 4)) 1) (ask [n] k (resume k (negate n)))))
  (eprintln (their-pid) " " (= (getpid) (sys/pid))))
'''
WANT = '''START
LOADED
-5 -9
2.5
4999950000
%d
20 0 45
3.75
1065
42
-3
5
-7 true
''' % (1 - 4 + 9 + 16 + 25 + 36 + 49 + 64 - 81 + 100 + 121 + 144)

for b in OWN + ['llvm']:
    for env in ({}, {'LUNULA_HEAP': 'check'}) if b == 'own' else ({},):
        r = run(ALL, b, 'go', env=env); ok(r == (0, WANT), f'calls, with {b} {env}', r)
    r = run(ALL, b); ok(r == (0, 'START\n'), f'no call, no library, with {b}', r)

    r = run('(extern (g "far_away") [i64] -> i64 :from "libnowhere")\n(defn main [] (println "first") (println (g 1)) (println "no"))', b)
    ok(r[0] == 1 and r[1].startswith('first\n') and 'p.lun:2:' in r[1] and f'libnowhere.{EXT}' in r[1] and 'far_away' in r[1] and '\nno' not in r[1], f'a missing library, with {b}', r)
    r = run('(extern (g "far_away") [i64] -> i64 :from "libprobe")\n(defn main [] (println "first") (println (g 1)) (println "no"))', b)
    ok(r[0] == 1 and 'first\n' in r[1] and f'`libprobe.{EXT}` has no function `far_away`' in r[1] and '\nno' not in r[1], f'a missing function, with {b}', r)
    if b == 'own': ok([l.split(' in ')[1] for l in r[1].split('\n') if l.startswith('  at ')] == ['main'], 'the calls start at the user of the library', r)
    for lib, f in (f'{D}/libprobe.{EXT}\\0x', 'negate'), (f'{D}/libprobe.{EXT}', 'negate\\0x'):   # C would end the name at the byte 0
        r = run(f'(defn main [] (core/library-function "{lib}" "{f}" "here") (println "no"))', b)
        ok(r[0] == 1 and r[1].startswith('here: cannot load ') and '\n  the name has a byte 0\n' in r[1] and 'no\n' not in r[1] and 'LOADED' not in r[1], f'a byte 0 in {(lib, f)}, with {b}', r)

    # a library of the system, by the name that a user would write
    lib, f = ('libz', 'zlibVersion') if MAC else ('libm.so.6', 'cos')
    src = f'(extern {f} [] -> Ptr :from "{lib}") (defn main [] (println (sys/from-c ({f}))))' if MAC else f'(extern {f} [f64] -> f64 :from "{lib}") (defn main [] (println ({f} 0.0)))'
    r = run(src, b); ok(r[0] == 0 and re.match(r'1\.\d' if MAC else r'1\b', r[1]), f'{f} of {lib}, with {b}', r)

rc, out = lunula(ALL, 'audit', '@')
ok(rc == 0 and '\nlibraries (loaded at the first call):\n  libprobe: negate, half, note, noted, fsum, strlen, malloc, free, getpid\n' in out
   and f'\n  libprobe.{EXT}: many\n' in out and f'\n  {D}/libprobe.{EXT}: sum\n' in out, 'audit names the libraries', out)
rc, out = lunula('(defn main [] (println 1))', 'audit', '@'); ok(rc == 0 and 'librar' not in out, 'audit without libraries', out)

E = '(extern half [f64] -> f64 :from "libprobe") '
refused(E + '(defn f [] -> f64 :with [] (half 1.0)) (defn main [] (println (f)))', 'capability_violation', ['ffi/Raw'])
rc, out = lunula(E + '(defn h [] -> f64 :performs [fs/Read] (half 1.0)) (defn f [] -> f64 :with [fs/Read] (h)) (defn main [] (println (f)))', 'check', '@')
ok(rc == 0, ':performs is trusted', out)
refused('(extern f [] -> i64 :form "libprobe") (defn main [] (println (f)))', 'syntax', [':from'])
rc, out = lunula('(extern f) (defn main [] (println (f)))', 'check', '@'); ok(rc == 1 and 'incomplete (extern)' in out and 'out of bounds' not in out, 'an extern without types', out)
refused('(extern f [] :from "") (defn main [] (f))', 'syntax', [':from'])
refused('(extern f [] -> i64 :from lib) (defn main [] (println (f)))', 'syntax', [':from'])
for form, col in (('(extern foo [] -> i64 :from "li\\0b")', 29), ('(extern (foo "fo\\0o") [] -> i64 :from "libprobe")', 14),
                  ('(extern (foo "getpid\\0x") [] -> i64)', 14), ('(extern (foo "fo\\0o") [])', 14)):   # C would end the name at the byte 0
    for main in '(defn main [] (ignore (foo)))' if '->' in form else '(defn main [] (foo))', '(defn main [] (println 1))':   # called, and not called
        for b in OWN + ['llvm', 'wasm']:
            target = ('--target', 'wasm32') if b == 'wasm' else ()
            rc, out = lunula(f'{form}\n{main}', 'build', *target, '@', '-o', f'{D}/nul', env={} if b == 'wasm' else {'LUNULA_BACKEND': b})
            ok(rc == 1 and f'p.lun:1:{col}: error[syntax]' in out and 'byte 0' in out and out.count('error') == 1, f'a byte 0 in {form}, {main}, with {b}', out)
        refused(f'{form}\n{main}', 'syntax', [f'p.lun:1:{col}:', 'byte 0'])
refused(E + '(defn main [] (println (half 1.0)))', 'wasm_unsupported', ['half', 'libprobe'], 'build', '--target', 'wasm32', '@', '-o', f'{D}/p.wasm')
rc, out = lunula(E + '(defn main [] (println (if-target wasm32 0.5 (half 1.0))))', 'build', '--target', 'wasm32', '@', '-o', f'{D}/p.wasm')
ok(rc == 0, 'if-target keeps the library out of wasm', out)

# hot build: the library is there before and after an edit, and a new function of it can be used
for b in OWN + ['llvm']:
    HOT = f'(extern negate [i32] -> i32 :from "{D}/libprobe.{EXT}") (extern half [f64] -> f64 :from "{D}/libprobe.{EXT}")\n(defn show [] (println "one " (negate 5)))\n(defn main [] (do)) (defn tick [] (show))'
    open(f'{D}/hot.lun', 'w').write(HOT)
    p = subprocess.Popen(['bin/lunula', 'watch', f'{D}/hot.lun'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, preexec_fn=os.setsid,
                         env={**os.environ, 'LUNULA_BACKEND': b})
    lines = []; threading.Thread(target=lambda: [lines.append(l.rstrip()) for l in p.stdout], daemon=True).start()
    def wait(want):
        end = time.time() + 20
        while time.time() < end:
            if want in lines: return
            time.sleep(.01)
        ok(False, f'hot build with {b}: wanted {want}', lines[-5:])
    wait('one -5')
    open(f'{D}/hot.lun', 'w').write(HOT.replace('"one " (negate 5)', '"two " (negate 6) " " (half 3.0)'))
    wait('two -6 1.5')
    os.killpg(p.pid, signal.SIGKILL)

print(f'libraries: {fails} failed')
sys.exit(fails != 0)
