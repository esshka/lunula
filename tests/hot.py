#!/usr/bin/env python3
"""Hot reload under `lunula watch`: edits a running program and checks what it prints."""
import os, shutil, re, signal, subprocess, sys, tempfile, threading, time
D = os.environ['TMPDIR'] = tempfile.mkdtemp(); fails = 0; lat = []

class App:
    def __init__(s, name, src, extra={}, opts=()):
        s.p = f'{D}/{name}.lun'; s.w(src)
        for f, t in extra.items(): open(f'{D}/{f}', 'w').write(t)
        s.out = []; s.pr = subprocess.Popen(['bin/lunula', 'watch', *opts, s.p], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **({} if os.name == 'nt' else {'start_new_session': True}))
        threading.Thread(target=lambda: [s.out.append((time.time(), l.rstrip())) for l in s.pr.stdout], daemon=True).start()
    def w(s, src, f=None): s.t = time.time(); open(f or s.p, 'w').write(src) # in this order: on a busy computer, the new version can be live before the next line
    def want(s, pat, since=None, t=6):
        """first matching line after the last edit; reports it"""
        global fails
        if os.name == 'nt': t *= 4
        t0 = s.t if since is None else since; end = time.time() + t
        while time.time() < end:
            for a, l in list(s.out):
                if a >= t0 and re.search(pat, l): s.at = a; return l
            time.sleep(.01)
        fails += 1; print(f'  FAIL wanted /{pat}/; last lines: {[l for _, l in s.out[-6:]]}'); return ''
    def edit(s, src, pat, f=None):
        s.w(src, f); l = s.want(r'is live')
        m = re.search(r'\((\d+) ms', l)
        if m: lat.append(int(m.group(1)))
        s.t = s.at if l else s.t; return s.want(pat)
    def stop(s):
        if os.name == 'nt':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(s.pr.pid)], check=True, stdout=subprocess.DEVNULL)
        else:
            os.killpg(s.pr.pid, signal.SIGKILL)
        s.pr.wait(10)

def case(n):
    print('case:', n)

BASE = '''(defstruct State [n i64, log (Vec str)])
(var st (State 0 (new (Vec str))))
(var saved (fn [x i64] -> i64 x))
(def NAMES ["ann" "bob"])
(defn label [] -> str (str "one" (at NAMES 0)))
(defn step [x i64] -> i64 (+ x 1))
(defn helper [x i64] -> i64 (* x 10))
(defn main [] (set! saved (fn [x i64] -> i64 (helper x))) (println "start"))
(defn tick [] (set! st.n (step st.n)) (when (= (% st.n 10) 0) (.push st.log (str st.n)) (println (label) " n=" st.n " log=" (.len st.log) " h=" (saved 2))))
'''
case('function bodies change, state survives')
a = App('a', BASE); a.want(r'^oneann n=\d+')
l = a.edit(BASE.replace('"one"', '"two"'), r'^twoann'); n = int(re.search(r'n=(\d+)', l or 'n=0').group(1))
if n < 20 or a.out.count('start') > 1: fails += 1; print('  FAIL state was reset', l)
if sum(x == 'start' for _, x in a.out) != 1: fails += 1; print('  FAIL main ran again')
case('def globals update, var globals keep their value')
a.edit(BASE.replace('"ann"', '"eve"'), r'^oneeve')
case('a Map keeps its keys: the secret of their hash stays the same')
MAPS = '''(var n 0) (var ints (new (Map i64 i64))) (var texts (new (Map str i64)))
(defn main [] (for [i 0 500] (.put ints i 1) (.put texts (str "the key " i) 1)))
(defn tick [] (inc! n) (when (= (% n 10) 0) (var k 0) (for [i 0 500] (+= k (+ (.get-or ints i 0) (.get-or texts (str "the key " i) 0)))) (println "one " k " " ints.len)))
'''
m = App('m', MAPS); m.want('^one 1000 500')
m.edit(MAPS.replace('"one "', '"two "'), '^two 1000 500')
m.edit(MAPS.replace('"one "', '"new " (let [o (new (Map str i64))] (.put o "a" 7) (.get-or o "a" 0)) " "'), '^new 7 1000 500'); m.stop()
case('the first Map comes with an edit')
m = App('m2', '(defn main []) (defn tick [] (println "none"))'); m.want('^none')
m.edit('(var m (new (Map i64 i64))) (defn main []) (defn tick [] (.put m 5 1) (println "one " m.len))', '^one 1'); m.edit('(var m (new (Map i64 i64))) (defn main []) (defn tick [] (.put m 5 1) (println "two " m.len))', '^two 1$'); m.stop()
case('a closure stored by the old version calls the new helper')
a.edit(BASE.replace('(* x 10)', '(* x 100)'), r'h=200$')
case('a compile error leaves the program running')
a.w(BASE.replace('(* x 10)', '(* x "10")')); a.want(r'type_mismatch'); a.want('old code keeps running'); a.t = time.time(); a.want(r'h=200$')
case('a contract violation is rejected at reload')
a.w(BASE.replace('(* x 10)', '(/ x 0)').replace('(defn helper [x i64] -> i64 ', '(defn helper [x i64] -> i64 :requires (> x 5) ')); a.want(r'octagon_contract_violation'); a.t = time.time(); a.want(r'h=200$')
case('a new contract: ticks use it, the stored old closure keeps the old version')
a.edit(BASE.replace('(defn helper [x i64] -> i64 (* x 10))', '(defn helper [x i64] -> i64 :requires (> x 0) (/ 1000 x))').replace('(helper x)', '(if (> x 0) (helper x) 0)'), r'h=200$')
a.want(r'helper changed how it is used', since=0)
case('new functions, generics and enums can be added')
a.edit(BASE.replace('(defn label [] -> str (str "one" (at NAMES 0)))', '(defenum Mood Good (Bad i64)) (defn (twice T) [x T] -> (Vec T) [x x]) (defn label [] -> str (match (Bad (.len (twice 1.5))) (Good "g") ((Bad k) (str "mood" k))))'), r'^mood2')
case('a type whose values can be null from now on restarts: old code reads them without a test')
a.w(BASE.replace('(defn step', '(defn none [] -> State (as State (raw/null)))\n(defn step')); a.want(r'State has a new layout; restarting'); a.want(r'^start'); a.want(r'^oneann n=10 log=1')
case('a changed struct layout restarts instead of misreading memory')
a.w(BASE.replace('[n i64, log (Vec str)]', '[pad i64, n i64, log (Vec str)]').replace('(State 0 ', '(State 7 0 ')); a.want(r'State has a new layout; restarting'); a.want(r'^start'); a.want(r'^oneann n=10 log=1')
a.w(BASE.replace('(defn step', '(def none (new (Weak State)))\n(defn look [] -> bool (.some? (.get (weak st))))\n(defn step')); a.want(r'State has a new layout; restarting'); a.want(r'^start'); a.want(r'^oneann n=10 log=1')
a.stop()

case('a hook for the end that only an older version installed sees all that the new version wrote')
HOOK = '''(defstruct C [n i64, k i64])
(var all (C 0 0)) (var tk 0)
(defn f [c C, v (Vec i64)] (while true (+= c.n 1) (when (> c.n 50) (panic "x"))))
(defn main [] (println "start"))
'''
register = """(extern _onexit [Ptr] -> Ptr)
(defn at-end [] -> i64 (println "end n=" all.n) (core/flush-out) 0)
(defn start [] (_onexit (raw/callback at-end [] -> i32)) (do))
""" if os.name == 'nt' else '''(extern __cxa_atexit [Ptr Ptr Ptr] -> i32)
(defn at-end [p Ptr] (println "end n=" all.n) (core/flush-out))
(defn start [] (__cxa_atexit (raw/callback at-end [Ptr]) (raw/null) (raw/null)) (do))
'''
h = App('h', HOOK + register + '''(defn tick [] -> i64 (when (= tk 0) (start)) (inc! tk) (println "v1") 1)
'''); h.want('^v1')
h.w(HOOK + '(defn tick [] -> i64 (inc! tk) (println "v2") (f all [1 2 3]) 1)\n'); h.want('^end n=51$'); h.stop()

case('a container whose length C code can write from now on restarts: old code trusts the length')
LEN = '''(extern malloc [i64] -> Ptr) (var g [1 2 3])
(defn poke [] -> i64 (raw/store (malloc 16) 8 7) 1)
(defn main [] (def m (str/to-i64 "9223372036854775806")) (println "start")
  (while true (hot/poll) (def k (poke)) (def v g) (when (and (>= m 0) (<= m (.len v)) (< (+ m 2) (.len v))) (println "wrong " (at v (+ m 2)))) (sys/sleep-ms 5)))
'''
n = App('n', LEN); n.want('^start')
n.w(LEN.replace('(malloc 16) 8 7', '(as Ptr g) 8 9223372036854775807')); n.want(r'Vec i64\) has a new layout; restarting'); n.want('out of bounds')
if any(x.startswith('wrong') for _, x in n.out): fails += 1; print('  FAIL an old proof was used')
n.stop()

case('own main loop with hot/poll, and a changed module')
LOOP = '''(use part)
(defn show [i i64] -> str (str "A" i " " (part/tag)))
(defn main [] (var i 0) (var keep "k") (while true (hot/poll) (inc! i) (set! keep (str "k" i)) (when (= (% i 20) 0) (println (show i) " " keep)) (sys/sleep-ms 5)))
'''
b = App('b', LOOP, {'part.lun': '(defn tag [] -> str "p1")'}); b.want(r'^A\d+ p1')
b.edit(LOOP.replace('"A"', '"B"'), r'^B\d+ p1')
b.edit('(defn tag [] -> str "p2")', r'^B\d+ p2', f'{D}/part.lun')
case('an ownership change is not pushed into a running frame')
b.edit(LOOP.replace('"A"', '"C"').replace('(use part)', '(use part) (var all (new (Vec str))) (defn show2 [s str] -> str (.push all s) s)').replace('(defn show [i i64] -> str (str "A" i " " (part/tag)))', '(defn show [i i64] -> str (show2 (str "C" i)))'), r'^[BC]\d+')
b.stop()

case('a handler and a stopped generator live through an edit')
GEN = '''(use std/effect [defeffect handle resume Cont])
(defeffect Gen (yield [x i64]))
(var kept (new (Vec (Cont void void))))
(defn count [] (var i 0) (loop (yield (* i 1)) (inc! i)))
(defn main [] (handle (count) (yield [x] k (.push kept k) (println "start " x))))
(defn next [] (handle (yield 7) (yield [x] k (resume k))) (resume (.pop kept)))
(defn tick [] (next))
'''
g = App('g', GEN.replace('(println "start " x)', '(when (= (% x 20) 0) (println "gen " x))')); g.want(r'^gen 20')
l = g.edit(GEN.replace('(println "start " x)', '(when (= (% x 20) 0) (println "gen " x))').replace('(yield 7)', '(yield 8) (println "two")').replace('(handle (yield 8) (println "two")', '(handle (do (yield 8) (when (= (% (time/now-ns) 7) 0) (println "new handler")))'), r'^new handler')
l = g.want(r'^gen \d+'); n = int((re.search(r'gen (\d+)', l) or [0, 0])[1])
if n < 40: fails += 1; print('  FAIL the generator started again', l)
g.stop()

case('defer runs on every way out in each version')
ways = re.compile(r'\(deftest "[^"]*"'); text = open('tests/defer.lun').read(); k = len(ways.findall(text)); ids = iter(range(k))
WAYS = ways.sub(lambda m: f'(defn t{next(ids)} []', text) + f'(var n 0) (defn main []) (defn tick [] (inc! n) (when (= (% n 20) 0) {" ".join(f"(t{i})" for i in range(k))} (println (str "one" n))))'
e = App('e', WAYS); e.want(r'^one\d+$'); e.edit(WAYS.replace('"one"', '"two"'), r'^two\d+$'); e.edit(WAYS.replace('(log "out")', '(log "gone")'), r'assert'); e.stop()

case('a crash waits for the fix')
c = App('c', '(defn main [] (println "x")) (defn tick [] (println (at [1 2] (str/to-i64 "5"))))'); c.want('out of bounds'); c.want('waiting for a change')
c.w('(defn main [] (println "fixed")) (defn tick [] -> bool false)'); c.want('^fixed'); c.pr.wait(10)
case('no tick: main runs again after a change')
d = App('d', '(var runs 0) (defn main [] (inc! runs) (println "hi " runs " " (sys/argc)))'); d.want('^hi 1 1'); d.edit('(var runs 0) (defn main [] (inc! runs) (println "yo " runs))', '^yo 2'); d.stop()
case('--checked-arith holds for each new version')
CHK = '(var n 9223372036854775806) (defn main [] (println "start")) (defn tick [] (println "n " (- n 1)) (sys/sleep-ms 50))'
e = App('e', CHK, opts=['--checked-arith']); e.want('^n 9223372036854775805')
e.w(CHK.replace('(- n 1)', '(do (inc! n) n)')); e.want(r'^n 9223372036854775807'); e.want(r'the result of 9223372036854775807 \+ 1 does not fit in i64'); e.want('waiting for a change'); e.stop()
shutil.rmtree(D)
print(f'hot reload: {fails} failed, median {sorted(lat)[len(lat)//2]} ms from save seen to live')
sys.exit(fails != 0)
