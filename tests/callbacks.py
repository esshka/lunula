#!/usr/bin/env python3
"""(raw/callback f [types] -> type): C calls functions of a Lunula program, with both native backends and in a hot build."""
import os, platform, signal, subprocess, sys, tempfile, threading, time
D = os.environ['TMPDIR'] = tempfile.mkdtemp(); fails = 0
EXT = 'dylib' if sys.platform == 'darwin' else 'so'
BACKENDS = (['own'] if platform.machine() in ('arm64', 'aarch64') else []) + ['llvm']
LIB = f'{D}/libcall.{EXT}'

# dirty: the upper half of an `int` in a register has no meaning, so these calls fill it.
# kept: C trusts that a call leaves its stack pointer and the registers that belong to it alone.
C = r'''
typedef long (*mixed)(int, double, void *, long, double, int, int, long, double, double, double, double, double, double);
long call_mixed(mixed f) { return f(-1, 2, (void *)3, 4, 5, -6, 7, 8, 9, 10, 11, 12, 13, 14); }
int dirty(void *f) { return ((int (*)(long, long))f)(0x7777777700000005, 0x12345678fffffffe); }
double twice(double (*f)(double), double x) { return f(f(x)); }
void *pass(void *(*f)(void *), void *p) { return f(p); }
long kept(long (*f)(long), long n) {
  volatile long guard[4] = {1, 2, 3, 4}; long s = 0; double d = 0.5, e = 1.5;
  for (long i = 0; i < n; i++) { long a = i * 3, b = i ^ 5, c = i + 7; s += f(i); s += a - b + c; d += e; }
  return s + (long)d + guard[0] + guard[1] + guard[2] + guard[3]; }
'''
MIXED = '[i32 f64 Ptr i64 f64 i32 i32 i64 f64 f64 f64 f64 f64 f64] -> i64'

def ok(good, what, out=''):
    global fails
    if not good: fails += 1; print(f'  FAIL {what}\n{out}')

def lunula(src, *cmd, env={}):
    open(f'{D}/p.lun', 'w').write(src)
    r = subprocess.run(['bin/lunula', *[f'{D}/p.lun' if c == '@' else c for c in cmd]], capture_output=True, text=True, env={**os.environ, **env})
    return r.returncode, r.stdout + r.stderr

def run(src, back, env={}):
    rc, out = lunula(src, 'build', '@', '-o', f'{D}/p', env={'LUNULA_BACKEND': back, 'LUNULA_CHECK': '1', **env})
    if rc: return 'no build', out
    r = subprocess.run([f'{D}/p'], capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout + r.stderr

def refused(src, code, words, *cmd):
    rc, out = lunula(src, *(cmd or ('check', '@')))
    ok(rc == 1 and f'error[{code}]' in out and all(w in out for w in words), f'{code} for {src[:110]}', out)

open(f'{D}/lib.c', 'w').write(C)
subprocess.run(['clang', '-O2', '-shared', '-fPIC', '-w', f'{D}/lib.c', '-o', LIB], check=True)

SIGNAL = '''(extern signal [i32 Ptr] -> Ptr)
(extern raise [i32] -> i32)
(var seen 0)
(defn on-signal [n i64] (set! seen (+ seen n)))
(defn main []
  (signal 14 (raw/callback on-signal [i32]))
  (for [i 0 1000] (raise 14))
  (println "alive " seen))
'''
QSORT = '''(extern qsort [Ptr i64 i64 Ptr])
(var calls 0)
(defn order [a i64, b i64] -> i64 (cond ((< a b) -1) ((> a b) 1) (else 0)))
(defn up [a Ptr, b Ptr] -> i64 (inc! calls) (order (raw/load i64 a 0) (raw/load i64 b 0)))
(defn down [a Ptr, b Ptr] -> i64 (become (up b a)))
(defn show [v (Vec i64)] (each [x v] (print x " ")) (println ""))
(defn main []
  (def v (new (Vec i64)))
  (for [i 0 12] (.push v (- (% (* i 7) 12) 4)))
  (qsort v.data (.len v) 8 (raw/callback up [Ptr Ptr] -> i32)) (show v)
  (qsort v.data (.len v) 8 (raw/callback down [Ptr Ptr] -> i32)) (show v)
  (println (> calls 20)))
'''
TYPES = f'''(extern (call-mixed "call_mixed") [Ptr] -> i64 :from "{LIB}")
(extern dirty [Ptr] -> i32 :from "{LIB}")
(extern twice [Ptr f64] -> f64 :from "{LIB}")
(extern pass [Ptr Ptr] -> Ptr :from "{LIB}")
(extern kept [Ptr i64] -> i64 :from "{LIB}")
(defn mixed [a i64, b f64, c Ptr, d i64, e f64, f i64, g i64, h i64, i f64, j f64, k f64, l f64, m f64, n f64] -> i64
  (println a " " b " " (as i64 c) " " d " " e " " f " " g " " h " " i " " j " " k " " l " " m " " n) 99)
(defn add [a i64, b i64] -> i64 (println a " " b) (+ a b))
(defn half [x f64] -> f64 (/ x 2.0))
(defn next [p Ptr] -> Ptr (raw/add p 8))
(defn many [a i64, b i64, c i64, d i64, e i64, f i64, g i64, h i64, i i64, j i64] -> i64 (if (> a 1000000) (many b c d e f g h i j a) (+ a (* 2 j))))
(defn busy [n i64] -> i64 (def s (str "n" n)) (+ (.len s) (many n 1 2 3 4 5 6 7 8 9)))
(defn main []
  (println (dirty (raw/callback add [i32 i32] -> i32)))
  (println (twice (raw/callback half [f64] -> f64) 10.0))
  (println (as i64 (pass (raw/callback next [Ptr] -> Ptr) (as Ptr 32))))
  (println (kept (raw/callback busy [i64] -> i64) 1000)))
'''
WANT = '5 -2\n3\n2.5\n40\n'
kept = sum(len(f'n{i}') + i + 18 + i * 3 - (i ^ 5) + i + 7 for i in range(1000)) + 1500 + 10
WANT += f'{kept}\n'

# what C does through a callback, the compiler must expect after each call of C
CHANGES = '''(extern qsort [Ptr i64 i64 Ptr])
(var list [1 2 3])
(var n 1)
(defn cut [a Ptr, b Ptr] -> i64 (.clear list) (set! n 7) 0)
(defn main []
  (def two [1 2])
  (def before n)
  (when (> (.len list) 2)
    (qsort two.data 2 8 (raw/callback cut [Ptr Ptr] -> i32))
    (println before " " n)
    (println (at list 2))))
'''
STOPS = '''(extern qsort [Ptr i64 i64 Ptr])
(defn sure [x i64] -> i64 :requires (> x 100) x)
(defn cmp [a Ptr, b Ptr] -> i64 (def v [1 2]) (at v (raw/load i64 a 0)))
(defn main [] (def two [50 51]) (println "first") (qsort two.data 2 8 (raw/callback cmp [Ptr Ptr] -> i32)) (println "no"))
'''
CONTRACT = '''(extern qsort [Ptr i64 i64 Ptr])
(var v [1 2 3])
(defn get [x i64, y i64] -> i64 :requires (< x (.len v)) :requires (>= x 0) (at v x))
(defn main [] (def two [1 2]) (println "first") (qsort two.data 2 8 (raw/callback get [i64 i64] -> i32)) (println "no"))
'''
FIRST = '''(extern qsort [Ptr i64 i64 Ptr])
(defn sorted [] -> (Vec i64) (def v [3 1 2]) (qsort v.data 3 8 (raw/callback by [Ptr Ptr] -> i32)) v)
(def SIGN [1])
(def ALL (sorted))
(defn by [a Ptr, b Ptr] -> i64 (* (at SIGN 0) (- (raw/load i64 a 0) (raw/load i64 b 0))))
(defn main [] (each [x ALL] (print x " ")) (println ""))
'''

for b in BACKENDS:
    for env in ({}, {'LUNULA_HEAP': 'check'}) if b == 'own' else ({},):
        r = run(SIGNAL, b, env); ok(r == (0, 'alive 14000\n'), f'a handler for a signal, with {b} {env}', r)
        r = run(QSORT, b, env); ok(r == (0, ''.join(' '.join(map(str, s)) + ' \n' for s in (range(-4, 8), range(7, -5, -1))) + 'true\n'), f'qsort, with {b} {env}', r)
        r = run(TYPES, b, env); ok(r == (0, WANT), f'each type, with {b} {env}, wanted {WANT}', r)
        r = run(FIRST, b, env); ok(r == (0, '1 2 3 \n'), f'globals that only a callback reads, with {b} {env}', r)
    r = run(CHANGES, b); ok(r[0] == 1 and r[1].startswith('1 7\n') and 'p.lun:11:' in r[1] and 'out of bounds' in r[1], f'a callback changes globals, with {b}', r)
    r = run(STOPS, b); ok(r[0] == 1 and r[1].startswith('first\n') and 'p.lun:3:' in r[1] and '\nno' not in r[1], f'an error in a callback, with {b}', r)
    r = run(CONTRACT, b); ok(r[0] == 1 and r[1].startswith('first\n') and 'p.lun:3:' in r[1] and 'out of bounds' in r[1] and '\nno' not in r[1], f'a contract of a callback, with {b}', r)

F = '(extern signal [i32 Ptr] -> Ptr) (defn f [n i64]) (defn g [s str]) (defn h [a i64, b i64, c i64, d i64, e i64, f i64, g i64]) '
def form(text): return f'{F}(defn main [] (signal 14 (raw/callback {text})))'
rc, out = lunula(form('f [i32]'), 'check', '@'); ok(rc == 0, 'a callback is fine', out)
for text, code, words in [('f', 'syntax', ['raw/callback']), ('f [i32] i32', 'syntax', ['raw/callback']), ('f i32', 'syntax', ['raw/callback']),
                          ('f [f64]', 'type_mismatch', []), ('f [i32] -> i32', 'type_mismatch', []), ('f [i32 i32]', 'type_mismatch', []),
                          ('g [str]', 'type_mismatch', ['str', 'Ptr']), ('f [bool]', 'type_mismatch', ['bool']),
                          ('(fn [n i64] (ignore n)) [i32]', 'type_mismatch', ['name of a function']),
                          ('h [i64 i64 i64 i64 i64 i64 i64]', 'arity_mismatch', ['6'])]:
    refused(form(text), code, words)
refused(f'{F}(defn main [] (def k f) (signal 14 (raw/callback k [i32])))', 'type_mismatch', ['name of a function'])
refused(f'{F}(defn k [] -> Ptr :with [] (raw/callback f [i32])) (defn main [] (signal 14 (k)))', 'capability_violation', ['ffi/Raw'])
refused('(extern signal [i32 Ptr] -> Ptr) (defn f [n i64] (ignore (fs/read-text "x"))) (defn k [] -> Ptr :with [ffi/Raw] (raw/callback f [i32])) (defn main [] (signal 14 (k)))', 'capability_violation', ['fs/Read'])
refused(form('f [i32]'), 'wasm_unsupported', ['raw/callback'], 'build', '--target', 'wasm32', '@', '-o', f'{D}/p.wasm')
rc, out = lunula(f'{F}(defn main [] (println (if-target wasm32 1 (do (signal 14 (raw/callback f [i32])) 2))))', 'build', '--target', 'wasm32', '@', '-o', f'{D}/p.wasm')
ok(rc == 0, 'if-target keeps the callback out of wasm', out)

# hot build: C has the address from before the edit, and runs the new code
for b in BACKENDS:
    HOT = '''(extern signal [i32 Ptr] -> Ptr) (extern raise [i32] -> i32)
(defn on-signal [n i64] (println "one " n))
(defn main [] (signal 14 (raw/callback on-signal [i32])) (do)) (defn tick [] (raise 14) (do))'''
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
    wait('one 14')
    open(f'{D}/hot.lun', 'w').write(HOT.replace('"one " n', '"two " (+ n 1)'))
    wait('two 15')
    os.killpg(p.pid, signal.SIGKILL)

print(f'callbacks: {fails} failed')
sys.exit(fails != 0)
