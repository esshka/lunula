#!/usr/bin/env python3
"""The calls that a program shows when it stops: each case has the exact text after the program name.

With LLVM and as wasm there is no table of places, so these programs print only the first line.
"""
import os, re, signal, subprocess, sys, tempfile, time
from native import OWN
WINDOWS = os.name == "nt"
fails = 0

def no_calls(err):
    """what a program prints without the calls; for tests that compare our own backend with LLVM"""
    return re.sub(r'(?m)^  (at .+ in .+|\.\.\.)\n', '', err)

STEPS = ' '.join(f'(+= s (* (bit-xor k {i}) (+ s {3 * i + 1})))' for i in range(1, 14))
SRC = '''(use std/effect [defeffect handle resume])
(use std/sort)
(defeffect Gen (yield [x i64] -> i64))
(defstruct Box [v (Vec i64)])
(impl Box (defn drop [self] (assert (= (.len self.v) 0))))
(defn get [v (Vec i64), i i64] -> i64
  (at v i))
(defn div [a i64, b i64] -> i64 (/ a b))
(defn big [n i64] -> i64                                   ; too large to be copied
  (var s 0)
  (for [i 0 n] (set! s (+ (* s 31) (get [n i] (% i 2)))) (when (> s 1000) (println s) (set! s (% s 7))) (when (= s 77) (println "77")))
  (get [s] n))
(defn (twice T) [f (fn [T] T), x T] -> T (f (f x)))
(defn deep [n i64] -> i64 (if (= n 0) (div 1 n) (+ (deep (- n 1)) (big 0))))
(defn skip [n i64] -> i64 (become (div 1 n)))
(defn gen [n i64]
  (println (yield n))
  (println (div 1 (yield 0))))
(defn echo []
  (handle (gen 5) (yield [x] k (resume k x))))
(defn stop [text str] (panic text))
(defn nest []
  (handle (echo) (yield [x] k (resume k 9))))
(defn clause []
  (handle (gen 5) (yield [x] k (stop "in a clause"))))
(defn kept []
  (def b (Box [1 2]))
  (println (.len b.v)))
(defn seek [v (Vec i64), b (Vec i64), from i64] -> i64     ; several elements at once, but never one after the end
  (var k from)
  (set! (at b 0) (at v from))
  (if (> from 3) (set! (at b 1) 4) (set! (at b 2) 5))
  (while (< (at v k) 500) (inc! k))
  k)
(defn search [n i64] -> i64
  (def v (new (Vec i64)))
  (for [i 0 n] (.push v i))
  (.push v 1000) (.clear v)
  (for [i 0 n] (.push v i))
  (seek v [1 2 3] (- n 12)))
(defstruct Pair [x i64, y i64])
(defn sure [q Ptr, k i64] -> i64                           ; too large to be copied, and it writes nothing
  (var s k) ''' + STEPS + '''
  (assert (!= q (raw/null)))
  s)
(defn look [q Ptr, n i64] -> i64                           ; the read of p.x must stay behind the call
  (def p (as Pair q))
  (var s 0)
  (for [i 0 n] (+= s (sure q i)) (+= s p.x))
  s)
(var wrong (fn [a i64, b i64] -> bool (> (div a 0) b)))
(defn main []
  (def w (sys/arg 1))
  (cond
    ((= w "index") (println (get [1 2 3] 7)))
    ((= w "big") (println (big 3)))
    ((= w "div") (println (div 1 0)))
    ((= w "assert") (kept))
    ((= w "panic") (stop "no"))
    ((= w "closure") (println (twice (fn [x i64] -> i64 (div x (- x 3))) 3)))
    ((= w "std") (def v [3 1 2]) (sort/by v wrong))
    ((= w "pop") (println (.pop (new (Vec i64)))))
    ((= w "deep") (println (deep 60000)))
    ((= w "search") (println (search (+ (sys/argc) 13))))
    ((= w "become") (println (skip 0)))
    ((= w "fiber") (echo))
    ((= w "nest") (nest))
    ((= w "clause") (clause))
    ((= w "null") (println (look (raw/null) 3)))
    ((= w "sure") (println (sure (as Ptr w) 3)))
    (else (println "fine"))))
'''
def at(text, fn):                                          # the only place of `text` in the program
    n = SRC.index(text); assert SRC.count(text) == 1, text
    return f'p.lun:{SRC.count(chr(10), 0, n) + 1}:{n - SRC.rfind(chr(10), 0, n)} in {fn}'
def stop(call, msg): return [call.split(' in ')[0] + ': ' + msg, call]
START, RUN = 'STD/effect.lun in effect/start<void>', 'STD/effect.lun in effect/run<void>' # a place in std/ is shown without its line
GET, DIV, STOP, GEN = at('(at v i)', 'get'), stop(at('(/ a b)', 'div'), 'division by zero'), at('(panic text)', 'stop'), at('(div 1 (yield 0))', 'gen')
ECHO = DIV + [GEN, at('(gen 5) (yield [x] k (resume k x))', 'echo:fn'), START, RUN, at('(handle (gen 5) (yield [x] k (resume', 'echo')]
CASES = {
    'index': stop(GET, 'index 7 is out of bounds for length 3') + [at('(get [1 2 3] 7)', 'main')],
    'big': stop(GET, 'index 3 is out of bounds for length 1') + [at('(get [s] n)', 'big'), at('(big 3)', 'main')],
    'div': DIV + [at('(div 1 0)', 'main')],
    # what is released at the end of a block has the place of the block
    'assert': ['p.lun:5: assertion failed: (= (.len self.v) 0)', at('(assert (= (.len self.v)', 'Box.drop'), at('(defn kept', 'kept'), at('(kept)', 'main')],
    'panic': ['panic: no', STOP, at('(stop "no")', 'main')],
    'closure': DIV + [at('(div x (- x 3))', 'main:fn'), at('(f x))', 'twice<i64>'), at('(twice (fn', 'main')],
    'std': DIV + [at('(div a 0)', 'init:main/wrong:fn'), 'STD/sort.lun in sort/by<i64>', at('(sort/by', 'main')],
    'pop': ['panic: pop from an empty Vec', 'STD/core.lun in core/Vec.pop<i64>', at('(.pop', 'main')],
    'deep': DIV + [at('(div 1 n) (+', 'deep')] + [at('(deep (- n 1))', 'deep')] * 28 + ['...'],
    'search': stop(at('(at v k)', 'seek'), 'index 15 is out of bounds for length 15') + [at('(seek v', 'search'), at('(search (+', 'main')],
    'become': DIV + [at('(skip 0)', 'main')],
    'fiber': ECHO + [at('(echo))\n    ((= w "nest")', 'main')],
    'nest': ECHO + [at('(echo) (yield', 'nest:fn'), START, RUN, at('(handle (echo)', 'nest'), at('(nest)', 'main')],
    'null': [at('(assert (!= q', '').rsplit(':', 1)[0] + ': assertion failed: (!= q (raw/null))', at('(assert (!= q', 'sure'), at('(sure q i)', 'look'), at('(look (raw/null) 3)', 'main')],
    'clause': ['panic: in a clause', STOP, at('(stop "in a clause")', 'clause:fn'), RUN, at('(handle (gen 5) (yield [x] k (stop', 'clause'), at('(clause)', 'main')],
}
TESTS = '''(defn half [n i64] -> i64 (assert (= (% n 2) 0)) (/ n 2))
(deftest "good" (assert= (half 4) 2))
(deftest "odd"
  (assert= (half 3) 1))
'''

def plain(err):
    """places in std/ without the folder and the line, closures without their number"""
    err = re.sub(r'\S*/std/(\S+\.lun):\d+:\d+', r'STD/\1', err)
    return re.sub(r':fn\d+', ':fn', err)
def expect(what, got, want):
    global fails
    if got == want: return
    fails += 1; print(f'  FAIL {what}\n  got:  {got}\n  want: {want}')
def shown(lines): return ''.join([lines[0] + '\n'] + ['  ' + (l if l == '...' else 'at ' + l) + '\n' for l in lines[1:]])
def run(cmd, env={}, **kw): return subprocess.run(cmd, capture_output=True, text=True, timeout=60, env={**os.environ, **env}, **kw)

def hot(d):
    """a stop in a new version that the main loop of the old version calls"""
    src = '(defn part [n i64] -> i64 (/ 6 n))\n(defn main [] (println "start") (while true (hot/poll) (println "got " (part 3)) (sys/sleep-ms 20)))\n'
    f = f'{d}/h.lun'; log = f'{d}/h.log'; open(f, 'w').write(src)
    p = subprocess.Popen([L, 'watch', 'h.lun'], cwd=d, stdout=open(log, 'w'), stderr=subprocess.STDOUT, start_new_session=not WINDOWS, env={**os.environ, 'TMPDIR': d})
    def wait(text, t=20):
        end = time.time() + t
        while time.time() < end and text not in open(log).read(): time.sleep(.02)
        return text in open(log).read()
    ok = wait('got 2')
    open(f, 'w').write(src.replace('(/ 6 n)', '(/ 6 (- n 3))'))
    ok = wait('waiting for a change') and ok
    if WINDOWS:
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], check=True)
    else:
        os.killpg(p.pid, signal.SIGKILL)
    p.wait()
    out = open(log).read()
    expect('a stop under `lunula watch`', (ok, 'h.lun:1:27: division by zero\n  at h.lun:1:27 in part\n' in out), (True, True))
    if fails: print(out[-600:])

def main():
    with tempfile.TemporaryDirectory() as d:
        open(f'{d}/p.lun', 'w').write(SRC); open(f'{d}/t.lun', 'w').write(TESTS)
        exe = 'p.exe' if WINDOWS else 'p'
        native = [('own', {}), ('own', {'LUNULA_HEAP': 'check'})]
        for name, env in (native if WINDOWS else native * OWN + [('llvm', {})]):
            c = run([L, 'build', 'p.lun', '-o', exe], {'LUNULA_BACKEND': name, **env}, cwd=d)
            if c.returncode: sys.exit(f'build with {name} failed: {c.stderr[:900]}')
            for case, want in CASES.items():
                q = run([f'{d}/{exe}', case])
                expect(f'{case} with the backend {name} {env}', (q.returncode, plain(q.stderr)), (1, shown(want if name == 'own' else want[:1])))
            q = run([f'{d}/{exe}']); expect(f'no stop with the backend {name}', (q.returncode, q.stdout, q.stderr), (0, 'fine\n', ''))
        open(f'{d}/n.lun', 'w').write('(defn main [] (trace))\n')
        q = run([L, 'check', 'n.lun'], cwd=d); expect('a program cannot use what prints the calls', (q.returncode, '[private_symbol]' in q.stderr), (1, True))
        if OWN or WINDOWS:
            q = run([L, 'test', 't.lun'], cwd=d)
            expect('a stop in a test', (q.returncode, plain(q.stderr)), (1, shown(['t.lun:1: assertion failed: (= (% n 2) 0)', 't.lun:1:27 in half', 't.lun:4:12 in test:odd'])))
            hot(d)
    print(f'calls: {fails} failed'); sys.exit(fails != 0)
if __name__ == '__main__': L = os.path.abspath('bin/lunula.exe' if WINDOWS else 'bin/lunula'); main()
