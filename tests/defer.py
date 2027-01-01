#!/usr/bin/env python3
"""`defer` with each backend and heap, as wasm, and the programs that must not compile."""
import os, platform, subprocess, sys, tempfile
L = 'bin/lunula'; fails = 0
own = (platform.system(), platform.machine()) in (('Darwin', 'arm64'), ('Linux', 'aarch64'))

def run(args, **env):
    return subprocess.run(args, capture_output=True, text=True, env={**os.environ, **env}) if os.path.exists(args[0]) or '/' not in args[0] else subprocess.CompletedProcess(args, 127, '', 'no program')
def check(ok, what, r=None):
    global fails
    if not ok: fails += 1; print(f'  FAIL {what[-300:]}', (r.stdout + r.stderr)[-600:] if r else '')

for b in ['own', 'llvm'] if own else ['llvm']:
    for env in [{}, {'LUNULA_HEAP': 'check'}, {'LUNULA_COUNT': '1'}, {'LUNULA_CHECK': '1'}]:
        if own or 'LUNULA_HEAP' not in env:
            r = run([L, 'test', 'tests/defer.lun'], LUNULA_BACKEND=b, **env); check(r.returncode == 0, f'tests/defer.lun, {b} {env}', r)

T = tempfile.mkdtemp(); F = f'{T}/f.lun'
def src(s): open(F, 'w').write(s)
def rejects(code, s, *words):
    src(s); r = run([L, 'check', F]); check(r.returncode != 0 and all(w in r.stderr for w in (f'error[{code}]', *words)), f'{s}: expected {code} {words}', r)
def passes(s): src(s); r = run([L, 'check', F]); check(r.returncode == 0, s, r)
def prints(s, want, wasm=True):
    src(s); r = run([L, 'run', F]); check(r.stdout.split() == want.split(), f'{s}: expected {want}', r)
    r = run([L, 'build', '--paranoid', F, '-o', f'{T}/p']); r = run([f'{T}/p']); check(r.stdout.split() == want.split(), f'--paranoid {s}', r)
    if wasm:
        r = run([L, 'build', '--target', 'wasm32', F, '-o', f'{T}/f.wasm']); r = run(['node', 'tests/run-wasm.mjs', f'{T}/f.wasm'])
        check(r.stdout.split() == want.split(), f'wasm32 {s}', r)

# all the tests as one program, natively and as wasm
text = open('tests/defer.lun').read(); n = text.count('(deftest "'); names = []
while '(deftest "' in text:
    a = text.index('(deftest "'); z = text.index('"', a + 10); names.append(f't{len(names)}'); text = f'{text[:a]}(defn {names[-1]} []{text[z + 1:]}'
prints(text + '(defn main [] ' + ' '.join(f'({t}) (println {i})' for i, t in enumerate(names)) + ')', ' '.join(map(str, range(n))))

# a value that a loop borrows from outside stays, although `break` or `continue` runs code that releases its owner.
# One program for each: more code makes the compiler more careful, and hides the error
KEEPS = '''(var names (new (Vec str)))
(defstruct Wipe [n i64]) (impl Wipe (defn drop [self] (.clear names)))
(defn main [] (var i 0) (.push names (str "n" 1)) (def a (at names 0)) %s (println (str "other" 1) a))'''
for end in ('(defer (.clear names))', '(def w (Wipe 1))'):
    for loop in ('(while true %s (break))', '(while (< i 1) (inc! i) %s (continue))', '(while true (match (Some 1) ((Some _) %s (break)) (None (break))))'):
        src(KEEPS % (loop % end))
        for b in ['own', 'llvm'] if own else ['llvm']: r = run([L, 'run', F], LUNULA_HEAP='check' if own else '', LUNULA_BACKEND=b); check(r.stdout == 'other1n1\n', f'{b} {loop} {end}', r)
        r = run([L, 'build', '--target', 'wasm32', F, '-o', f'{T}/f.wasm'], LUNULA_HEAP='check'); r = run(['node', 'tests/run-wasm.mjs', f'{T}/f.wasm']); check(r.stdout == 'other1n1\n', f'wasm32 {loop} {end}', r)

# the same in the middle of an expression: the operands that wait go away before the next line, or before the result is used
WAITS = '''(var names (new (Vec str)))
(defstruct Wipe [n i64]) (impl Wipe (defn drop [self] (.clear names)))
(defstruct Pair [w Wipe, n i64])
(var all (new (Vec Wipe)))
(defn mk [] -> Wipe (Wipe 1)) (defn id [s str] -> str s)
(defn look [w Wipe, n i64] -> i64 (+ w.n n)) (defn keep [w Wipe, n i64] -> i64 (.push all w) n)
(defn f [o (Option i64)] -> str %s "x")
(defn main [] (.push names (str "n" 1)) (println (str "other" 1) (f None)))'''
for body in ['(def a (at names 0)) (while true (ignore (look (mk) (do (break) 1)))) (ignore (str "z" 1)) (return a)'] + \
        [f'(println ({g} (mk) (match o ((Some v) v) (None ({e} {x})))){z}' for g, z in (('look', ')'), ('keep', ')'), ('.n (Pair', '))')) for e, x in (('return', '(at names 0)'), ('become', '(id (at names 0))'))]:
    src(WAITS % body)
    for b in ['own', 'llvm'] if own else ['llvm']: r = run([L, 'run', F], LUNULA_HEAP='check' if own else '', LUNULA_BACKEND=b); check(r.stdout == 'other1n1\n', f'{b} {body}', r)
    r = run([L, 'build', '--target', 'wasm32', F, '-o', f'{T}/f.wasm'], LUNULA_HEAP='check'); r = run(['node', 'tests/run-wasm.mjs', f'{T}/f.wasm']); check(r.stdout == 'other1n1\n', f'wasm32 {body}', r)

V = '(defn use [v (Vec i64)] (println (.len v)))\n'
rejects('use_after_move', V + '(defn main [] (def v [1]) (take v) (defer (use v)))', 'moved by take')
rejects('use_after_move', V + '(defn main [] (def v [1]) (defer (use v)) (use (take v)))', '`v`', 'defer', ':2:48')
rejects('use_after_move', V + '(defn main [] (def v [1]) (defer (use v)) (when (= (.len v) 1) (use (take v))))')
rejects('use_after_move', V + '(defn main [] (def v [1]) (defer (println (.len ((fn [] (Vec i64) v))))) (use (take v)))'.replace('(fn [] (Vec i64) v)', '(fn [] -> (Vec i64) v)'))
passes(V + '(defn main [] (def v [1]) (do (defer (use v))) (use (take v)))')
passes(V + '(defn main [] (for [i 0 3] (def v [1]) (when (= i 1) (take v) (continue)) (defer (use v))))')
# only the macro can make the hidden value: another one could run any function in a pure one
for s in ('(defn f [g (fn [] void)] :with [pure] (def d (new defer/Defer g)) (println 1)) (defn main [] (f (fn [] (println 2))))',
          '(use std/defer [Defer]) (defn f [d Defer] :with [pure] (def x d) (println 1)) (defn main [])', '(use std/defer :as z) (defn main [] (def d (new z/Defer (fn [] (println 1)))))',
          '(impl defer/Defer (defn again [self] self)) (defn main [])', '(defstruct Box [d defer/Defer]) (defn main [])'): rejects('undefined_type', s)
for s in ('(defn f [g (fn [] void)] :with [pure] (def d (defer/Defer.new g)) (println 1)) (defn main [] (f (fn [] (println 2))))',
          '(use std/defer [Defer.new]) (defn f [g (fn [] void)] :with [pure] (ignore (Defer.new g))) (defn main [] (f (fn [] (println 2))))',
          '(use std/defer :as z) (defn f [g (fn [] void)] :with [pure] (ignore ((inst z/Defer.new) g))) (defn main [])'): rejects('undefined_function', s)
for use in ('(def v (do (defer (println 1)) [(hid)]))', '(defer (println 1)) (def a (take (hid)))', '(defer (println 1)) ((.run (hid)))', '(defer (println 1)) (set! (hid) (hid))'):
    rejects('undefined_variable', '(defmacro hid [] (symbol "")) (defn main [] ' + use + ' (println 2))')
rejects('undefined_variable', '(defn main [] (defer (println 1)) ' + ' '.join(f'(def x{i} end__{i})' for i in range(1, 9)) + ')')
# a module and a type of the program can have these names
open(f'{T}/defer.lun', 'w').write('(defstruct Defer [n i64])\n(defn hi [] -> str "mine")\n')
prints('(use defer) (def G (defer/Defer 3)) (defn main [] (defer (println "end")) (println G.n (defer/hi)))', '3mine end')
os.remove(f'{T}/defer.lun')
prints('(defstruct Defer [n i64]) (defn main [] (def d (Defer 4)) (defer (println "end")) (println d.n))', '4 end')
rejects('syntax', '(defer (println 1)) (defn main [])', 'defer')
rejects('syntax', '(defn main [] (if true (defer (println 1)) (println 2)))')
rejects('syntax', '(defn main [] (while true (defer (break))))')
rejects('unused_result', '(defn f [] -> (Result i64 str) (Ok 1)) (defn main [] (defer (f)))')
rejects('type_mismatch', '(defn f [] -> (Result i64 str) (Ok 1)) (defn g [] -> (Result i64 str) (defer (println (try! (f)))) (Ok 1)) (defn main [] (ignore (g)))')
rejects('immutable_assign', '(defn main [] (var n 0) (defer (set! n 1)))')
rejects('undefined_variable', '(defn main [] (defer (println x)) (def x 1))')

NET = '(defn f [fd i64] :with [%s] (defer (net/close fd)) (println fd))\n(defn main [] (f 1))'
rejects('capability_violation', NET % 'pure', 'net/Connect'); passes(NET % 'net/Connect')
rejects('capability_violation', '(defn f [g (fn [] void)] :with [pure] (defer (g))) (defn main [] (f (fn [] (println 1))))', 'indirect')
# a release counts what this code holds, and not what the code of another `defer` holds
DROPS = '(defstruct File [n i64]) (impl File (defn drop [self] (ignore (fs/write-text "/dev/null" "")))) (defn g [] (def f (File 1)) (defer (println f.n)) (println 0)) '
passes(DROPS + '(defn f [] :with [pure] (defer (println 1)) (println 2)) (defn main [] (g) (f))')
rejects('capability_violation', DROPS + '(defn f [x File] :with [pure] (defer (println x.n)) (println 2)) (defn main [] (g) (f (File 2)))', 'fs/Write')
passes('(defn f [v (Vec i64)] :with [pure] (defer (.push v 1)) (println 1)) (defn main [] (f [1]))')
EFF = '(use std/effect [defeffect handle resume]) (defeffect Gen (yield [x i64])) (defn f [] %s (defer (yield 2)) (yield 1)) '
rejects('capability_violation', EFF % ':with [pure]' + '(defn main [] (handle (f) (yield [x] k (println x) (resume k))))')
rejects('unhandled_effect', EFF % '' + '(defn main [] (f))')
prints(EFF % ':with [Gen]' + '(defn main [] (handle (f) (yield [x] k (println x) (resume k))) (handle (f) (yield [x] _ (println x))))', '1 2 1', wasm=False)

# the prover must not trust what deferred code can change
P = '(defstruct P [n i64]) (defn f [p P, v (Vec i64)] -> i64 '
def stops(s):
    src(s); r = run([L, 'build', '--paranoid', F, '-o', f'{T}/p']); check(r.returncode == 0, s, r); r = run([f'{T}/p'])
    check(r.returncode != 0 and 'out of bounds' in r.stderr and 'VERIFIER BUG' not in r.stderr, f'must stop: {s}', r)
stops(P + '(set! p.n 0) (do (defer (set! p.n 9)) (println 1)) (at v p.n)) (defn main [] (println (f (P 0) [1 2])))'.replace('(at v p.n)', '(if (> (.len v) 0) (at v p.n) 0)'))
stops(P + '(if (> (.len v) 1) (do (do (defer (.clear v)) (println 1)) (at v 1)) 0)) (defn main [] (println (f (P 0) [1 2])))')
stops(P + '(when (<= (.len v) 1) (return 0)) (while true (defer (.clear v)) (break)) (at v 1)) (defn main [] (println (f (P 0) [1 2])))')
stops('(defn main [] (def v [1 2]) (for [i 0 1] (defer (.pop v)) (continue)) (println (at v 1)))')
src('(defn main [] (defer (println "no")) (println "yes") (panic "stop"))'); r = run([L, 'run', F]); check(r.returncode != 0 and r.stdout == 'yes\n', 'a program that stops', r)

subprocess.run(['rm', '-rf', T]); print(f'defer: {fails} failed'); sys.exit(fails != 0)
