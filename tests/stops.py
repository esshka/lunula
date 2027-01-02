#!/usr/bin/env python3
"""Loops that end with an error: the message must show what the loop did, natively with each backend and as wasm.

tests/stops.lun has the same for effects, where the program goes on.
"""
import os, platform, subprocess, sys, tempfile
from calls import no_calls
L = 'bin/lunula'; fails = 0
BACKENDS = ['own', 'llvm'] if f'{platform.system()}-{platform.machine()}' in ('Darwin-arm64', 'Linux-aarch64') else ['llvm']

def run(*cmd, **env): return subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **env})
def check(ok, what, r):
    global fails
    if not ok: fails += 1; print(f'  FAIL {what}:', (r.stdout + r.stderr)[-600:])

for b in BACKENDS:
    r = run(L, 'test', 'tests/stops.lun', LUNULA_BACKEND=b, LUNULA_CHECK='1'); check(r.returncode == 0, f'tests/stops.lun, {b}', r)

LIBC = '/usr/lib/libSystem.B.dylib' if sys.platform == 'darwin' else 'libc.so.6'
PRE = '''(defstruct C [n i64, k i64])
(defn show [c C, d i64] -> str (if (> d 0) (show c (- d 1)) (str "n=" c.n " k=" c.k)))
(defn up-to [n i64] -> (Vec i64) (def v (new (Vec i64))) (for [i 0 n] (.push v (* i 7))) v)
'''
CASES = [
    ('a function reads the field', 'panic: n=6 k=0', '(defn f [c C, m i64] (while true (+= c.n 1) (when (> c.n m) (panic (show c 2))))) (defn main [] (f (C 0 0) 5))'),
    ('two names', 'panic: 6', '(defn f [p C, q C, m i64] (when (< m 0) (f q p 3)) (while true (+= q.k 1) (when (> q.k m) (panic (str p.k))))) (defn main [] (def c (C 0 0)) (f c c 5))'),
    ('print, then panic', 'n=6 k=0 panic: x', '(defn f [c C, m i64] (while true (+= c.n 1) (when (> c.n m) (println (show c 0)) (panic "x")))) (defn main [] (f (C 0 0) 5))'),
    ('assert', 'n=6 k=0', '(defn f [c C, m i64] (while true (+= c.n 1) (unless (<= c.n m) (core/assert-fail (show c 1))))) (defn main [] (f (C 0 0) 5))'),
    ('an index check', 'p.lun:4:58: index 3 is out of bounds for length 3', '(defn f [c C, v (Vec i64)] (var i 0) (while true (+= c.n (at v i)) (inc! i))) (defn main [] (f (C 0 0) [1 2 3]))'),
    ('an exit hook', 'end n=6 p.lun:4:183: index 3 is out of bounds for length 3', '(extern __cxa_atexit [Ptr Ptr Ptr] -> i32) (var all (C 0 0)) (defn at-end [p Ptr] (println "end n=" all.n) (core/flush-out)) (defn f [c C, v (Vec i64)] (var i 0) (while true (+= c.n (at v i)) (inc! i))) (defn main [] (__cxa_atexit (raw/callback at-end [Ptr]) (raw/null) (raw/null)) (f all [1 2 3]))'),
    ('an exit hook, and the name of the C function has its library', 'end n=6 p.lun:4:' + str(192 + len(LIBC)) + ': index 3 is out of bounds for length 3', '(extern __cxa_atexit [Ptr Ptr Ptr] -> i32 :from "' + LIBC + '") (var all (C 0 0)) (defn at-end [p Ptr] (println "end n=" all.n) (core/flush-out)) (defn f [c C, v (Vec i64)] (var i 0) (while true (+= c.n (at v i)) (inc! i))) (defn main [] (__cxa_atexit (raw/callback at-end [Ptr]) (raw/null) (raw/null)) (f all [1 2 3]))'),
    ('the index of a search, in an outer loop that has two copies', 'p.lun:4:73: index 60 is out of bounds for length 60', '(defn upto [x i64, r (Vec i64), from i64] -> i64 (var q from) (while (< (at r q) x) (inc! q)) q) (defn main [] (def a [1 2 3]) (def r (new (Vec i64))) (for [i 0 60] (.push r 0)) (var s 0) (def n (str/to-i64 "1")) (def x (+ 60 n)) (var h (* n 5)) (def he (+ h 4)) (while (< h he) (when (and (>= h 0) (< h (.len a))) (+= s (at a h))) (for [i 0 n] (+= s (upto x r i))) (inc! h)) (println s))'),
    ('the same, and both copies start at the same place', 'p.lun:4:74: index 60 is out of bounds for length 60', '(defn look [x i64, r (Vec i64), from i64] -> i64 (var q from) (while (<= (at r q) x) (inc! q)) q) (defn main [] (def a [1 2 3]) (def r (new (Vec i64))) (for [i 0 60] (.push r 0)) (var s 0) (def n (str/to-i64 "2")) (def k (str/to-i64 "4")) (def x (+ 60 n)) (var h (* n 0)) (def he (+ h 4)) (while (< h he) (if (>= h (.len a)) (+= s 1) (+= s (at a h))) (for [i 0 n] (+= s (look x r k))) (inc! h)) (println s))'),
    ('a local after the loop', 'panic: 139300 4179', '(defn f [v (Vec i64)] (var s 0) (var last -1) (for [i 0 200] (set! last (* 3 (at v i))) (+= s (at v i))) (panic (str s " " last))) (defn main [] (f (up-to 300)))'),
]
with tempfile.TemporaryDirectory() as d:
    for what, want, code in CASES:
        open(f'{d}/p.lun', 'w').write(PRE + code + '\n')
        for b in BACKENDS + ([] if 'extern' in code else ['wasm']):
            r = run(L, 'build', *(['--target', 'wasm32'] if b == 'wasm' else []), f'{d}/p.lun', '-o', f'{d}/p', LUNULA_BACKEND='' if b == 'wasm' else b)
            if r.returncode == 0: r = run('node', 'tests/run-wasm.mjs', f'{d}/p') if b == 'wasm' else run(f'{d}/p')
            out = (r.stdout + no_calls(r.stderr)).replace(f'{d}/', '')
            check(r.returncode != 0 and ' '.join(out.split()).startswith(want), f'{what}, {b}: expected {want}', r)
sys.exit(fails > 0)
