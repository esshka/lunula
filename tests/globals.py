#!/usr/bin/env python3
"""Globals that code uses while their first value is calculated: no pass may read through the null before the test in the program.

Each case is a program of its own, because one type that can be null makes the optimizer careful with that type everywhere.
"""
import os, platform, re, subprocess, sys, tempfile
L = 'bin/lunula'; fails = 0
OWN = f'{platform.system()}-{platform.machine()}' in ('Darwin-arm64', 'Linux-aarch64')

def run(*cmd, **env): return subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **env})
def use(type, body, before=''):                            # it calls itself one time, so it is not copied to a place where the value is known
    return f'''(defstruct P [x i64, y i64])
(var ready false)
(defn use-it [p {type}, n i64, again bool] -> i64
  (when again (return (use-it p n false)))
  {before}(var s 0)
  (for [i 0 n] (+= s i) {body})
  s)
'''
FIELD = use('P', '(when (and ready (= (% i 2) 0)) (+= s p.x) (+= p.y 1))')
MAIN = '(defn main [] (set! ready true) (println (use-it g 10 true)))\n'
CASES = [
    ('a struct', 'first 45 50 7', FIELD + '(defn make [] -> P (println "first " (use-it g 10 true)) (P 1 2)) (var g (make)) (defn main [] (set! ready true) (println (use-it g 10 true) " " g.y))'),
    ('a test of the address', 'first 45 55', use('P', '(when has (+= s p.x))', '(def has (!= (as Ptr p) (raw/null))) ') + '(defn make [] -> P (println "first " (use-it g 10 true)) (P 1 2)) (var g (make)) ' + MAIN),
    ('an Option', 'first 45 65', use('(Option i64)', '(when ready (match p ((Some x) (+= s x)) (None (+= s 7))))') + '(defn make [] -> (Option i64) (println "first " (use-it g 10 true)) (Some 2)) (var g (make)) ' + MAIN),
    ('a closure', 'first 45 135', use('(fn [i64] i64)', '(when ready (+= s (p i)))') + '(defn make [] -> (fn [i64] i64) (println "first " (use-it g 10 true)) (fn [x i64] -> i64 (* x 2))) (var g (make)) ' + MAIN),
    ('a Vec', 'first 45 75', use('(Vec i64)', '(when ready (+= s (.len p)) (+= s (at p 0)))') + '(defn make [] -> (Vec i64) (println "first " (use-it g 10 true)) [1 2]) (var g (make)) ' + MAIN),
    ('a str', 'first 45 1035', use('str', '(when ready (+= s (str/len p)) (+= s (at p 0)))') + '(defn make [] -> str (println "first " (use-it g 10 true)) (str "a" "b")) (var g (make)) ' + MAIN),
    ('the value of a different global reached the function first', 'first 45 50 7 0', FIELD + '''(defn look [deep bool] -> i64 (if deep (use-it g 10 true) 0))
(defn make-a [] -> i64 (look false)) (defn make-g [] -> P (println "first " (look true)) (P 1 2))
(var a (make-a)) (var g (make-g)) (defn main [] (set! ready true) (println (use-it g 10 true) " " g.y " " a))'''),
    ('a circle of two globals', 'first 45 50 2', FIELD + '''(defn make-b [] -> i64 (use-it g 10 true)) (defn make-g [] -> P (println "first " b) (P 1 2))
(var g (make-g)) (var b (make-b)) (defn main [] (set! ready true) (println (use-it g 10 true) " " (- g.y 5)))'''),
    ('the hook of a release', 'drop 45 1 50 7', FIELD + '''(defstruct D [n i64]) (impl D (defn drop [self] (println "drop " (use-it g 10 true))))
(defn make [] -> P (let [d (D 1)] (when (> d.n 5) (println d.n))) (P 1 2)) (var g (make)) (defn main [] (set! ready true) (println g.x " " (use-it g 10 true) " " g.y))'''),
    ('a stored closure', 'first 45 50 7', FIELD + '''(defn call [fs (Vec (fn [] i64))] -> i64 (var s 0) (each [f fs] (+= s (f))) s)
(defn make [] -> P (def fs (new (Vec (fn [] i64)))) (.push fs (fn [] -> i64 (use-it g 10 true))) (println "first " (call fs)) (P 1 2))
(var g (make)) (defn main [] (set! ready true) (println (use-it g 10 true) " " g.y))'''),
]
SAFE = '''(defstruct St [n i64]) (defstruct P [x i64])
(defn early [] -> i64 (if (= (as Ptr g) (raw/null)) 7 g.x)) (var g (P (early)))
(defn make [] -> St (St 0)) (var st (make)) (defn add [s St, v (Vec i64)] (for [i 0 (.len v)] (+= s.n (at v i))))
(defn main [] (def v (new (Vec i64))) (for [i 0 1000] (.push v i)) (for [r 0 9] (add st v)) (println st.n " " g.x))
'''
with tempfile.TemporaryDirectory() as d:
    for what, want, code in CASES:
        open(f'{d}/p.lun', 'w').write(code + '\n')
        for b in (['own'] if OWN else []) + ['llvm']:      # not wasm: there, nothing can print before all globals have a value
            r = run(L, 'build', f'{d}/p.lun', '-o', f'{d}/p', LUNULA_BACKEND=b, LUNULA_CHECK='1')
            if r.returncode == 0: r = run(f'{d}/p')
            if r.returncode != 0 or ' '.join(r.stdout.split()) != want: fails += 1; print(f'  FAIL {what}, {b}: expected {want}, status {r.returncode}:', (r.stdout + r.stderr)[-600:])
    if OWN:                                                # one global that is used too early does not make the others slow
        open(f'{d}/p.lun', 'w').write(SAFE)
        r = run(L, 'build', '--emit-mir-opt', f'{d}/p.lun', '-o', f'{d}/p.mir')
        if r.returncode != 0 or 'load128' not in open(f'{d}/p.mir').read(): fails += 1; print('  FAIL a loop over a field of a safe global does not do several trips at once', r.stderr[-600:])
sys.exit(fails > 0)
