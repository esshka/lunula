#!/usr/bin/env python3
"""Tests of one value against numbers, which our optimizer joins into one test (compiler/ranges.lun).

First the shape: the functions in SHAPES have one range test and no branch after the optimizer. Then the results: random chains of tests,
for values next to each number, from our own backend, LLVM and wasm, against Python. Usage: python3 tests/ranges.py [programs] [seed]
"""
import os, platform, random, re, resource, subprocess, sys, tempfile
N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 30)
MIN, MAX = -1 << 63, (1 << 63) - 1
OWN = platform.machine() in ('arm64', 'aarch64')

LETTER = '(or (and (>= c 97) (<= c 122)) (and (>= c 65) (<= c 90)))'
SPACE = '(or (= c 32) (= c 9) (= c 10) (= c 13))'
CAPITAL = '(and (>= c 65) (<= c 90))'
SHAPES = [                                                 # body, comparisons, comparisons without a sign, "if"
    ('capital', f'(if {CAPITAL} (+ c 32) c)', 1, 1, 0),
    ('capital, tests in the other order', '(if (and (<= c 90) (>= c 65)) (+ c 32) c)', 1, 1, 0),
    ('capital, outside', '(if (or (< c 65) (> c 90)) c (+ c 32))', 1, 1, 0),
    ('capital, one if in the other', '(if (>= c 65) (if (<= c 90) (+ c 32) c) c)', 1, 1, 0),
    ('capital, as a value', f'(as i64 {CAPITAL})', 1, 1, 0),
    ('letter', f'(as i64 {LETTER})', 1, 1, 0),
    ('not a letter', '(as i64 (and (not (and (>= c 97) (<= c 122))) (or (< c 65) (> c 90))))', 1, 1, 0),
    ('space', f'(if {SPACE} 7 c)', 2, 1, 0),               # the range, and the bit
    ('not a space', '(if (and (!= c 32) (!= c 9) (!= c 10) (!= c 13)) c 7)', 2, 1, 0),
    ('space, cond', '(cond ((= c 32) 1) ((= c 9) 1) ((= c 10) 1) ((= c 13) 1) (else 0))', 2, 1, 0),
    ('space, match', '(match c (32 1) (9 1) (10 1) (13 1) (_ 0))', 2, 1, 0),
    ('no value', '(if (and (>= c 90) (<= c 65)) 1 c)', 0, 0, 0),
    ('two ranges that do not differ in one bit', '(as i64 (or (and (>= c 20) (<= c 40)) (and (>= c 52) (<= c 72))))', 2, 1, 0),
    ('the end of i64', f'(as i64 (and (>= c {MIN}) (<= c 5)))', 1, 0, 0),
]

def shapes(d):
    """our own optimizer must leave one test; a value of an array stays behind its test"""
    src = ''.join(f'(defn s{i} [c i64] -> i64 {b})\n' for i, (_, b, *_) in enumerate(SHAPES))
    src += f'(defn letter [c i64] -> bool {LETTER})\n(defn copied [c i64] -> i64 (if (letter c) 1 2))\n'
    src += f'(defn main [] (def fs [copied {" ".join(f"s{i}" for i in range(len(SHAPES)))}]) (each [f fs] (println (f (sys/argc)))))\n'
    open(f'{d}/s.lun', 'w').write(src)
    subprocess.run(['bin/lunula', 'build', '--emit-mir-opt', f'{d}/s.lun', '-o', f'{d}/s.mir'], check=True, env={**os.environ, 'LUNULA_CHECK': '1'})
    loops = ''.join(f'(defn count-{k} [v {t}] -> i64 (var n 0) (for [i 0 (.len v)] (def c (at v i)) (when {LETTER} (inc! n))) n)\n' for k, t in [('ints', '(Vec i64)'), ('bytes', 'Bytes')])
    open(f'{d}/l.lun', 'w').write(loops + '(defn main [] (def f count-ints) (def g count-bytes) (println (f [65 1]) (g (new Bytes))))\n')
    subprocess.run(['bin/lunula', 'build', '--emit-mir-opt', f'{d}/l.lun', '-o', f'{d}/l.mir'], check=True)
    text = open(f'{d}/l.mir').read()
    for k in ('ints', 'bytes'):
        if 'load128' not in re.search(rf'^fn main/count-{k} (?:.+\n?)*', text, re.M)[0]: raise SystemExit(f'the loop count-{k} does not do several trips at once')
    fns = dict(re.findall(r'^fn main/(\w+) \(.*\n((?:.+\n?)*)', open(f'{d}/s.mir').read(), re.M))
    for name, body, all_, unsigned, ifs in [(n, fns[f's{i}'], *w) for i, (n, _, *w) in enumerate(SHAPES)] + [('a copied function', fns['copied'], 1, 1, 0)]:
        ops = re.findall(r'%\d+ (<u|>=u|[<>!]=|[<>=]) %\d+', body)
        got = len(ops), sum('u' in o for o in ops), len(re.findall(r'^  if ', body, re.M))
        if got != (all_, unsigned, ifs): raise SystemExit(f'{name}: comparisons, those without a sign, branches: {got}, not {(all_, unsigned, ifs)}\n{body}')

OPS = {'=': lambda a, b: a == b, '!=': lambda a, b: a != b, '<': lambda a, b: a < b, '<=': lambda a, b: a <= b, '>': lambda a, b: a > b, '>=': lambda a, b: a >= b}
NOT = {'=': '!=', '!=': '=', '<': '>=', '>=': '<', '>': '<=', '<=': '>'}
TURN = {'=': '=', '!=': '!=', '<': '>', '>': '<', '<=': '>=', '>=': '<='}
def wrap(n): return (n + (1 << 63)) % (1 << 64) - (1 << 63)

class T:
    """a program with functions of one i64; `fns` has for each its text and the same function in Python"""
    def __init__(s, r, small): s.r = r; s.small = small; s.nums = set()
    def num(s, n): n = max(0, min(255, n)) if s.small and s.r.random() < .7 else max(MIN, min(MAX, n)); s.nums.add(n); return n
    def test(s, op, n):                                    # x (op) n
        n = s.num(n); f = OPS[op]; k = s.r.random()
        if k < .1: return f'({TURN[op]} {n} x)', lambda x: f(x, n)
        if k < .2: return f'(not ({NOT[op]} x {n}))', lambda x: f(x, n)
        if k < .3:
            by = s.r.choice([1, -48, 7]); return f'({op} (+ x {by}) {n})', lambda x: f(wrap(x + by), n)
        return f'({op} x {n})', lambda x: f(x, n)
    def join(s, kind, ts):                                 # and / or, in the order of ts
        k = s.r.random()
        if k < .2 and kind == 'or': text = '(cond ' + ' '.join(f'({t} true)' for t, _ in ts) + ' (else false))'
        elif k < .4:
            text = ts[-1][0]
            for t, _ in reversed(ts[:-1]): text = f'(if {t} true {text})' if kind == 'or' else f'(if {t} {text} false)'
        else: text = f'({kind} ' + ' '.join(t for t, _ in ts) + ')'
        fs = [f for _, f in ts]; of = any if kind == 'or' else all
        return text, lambda x: of(f(x) for f in fs)
    def range(s, a, b, inside=True):
        ts = [s.test(*(('>=', a) if s.r.random() < .5 or a == MIN else ('>', a - 1))), s.test(*(('<=', b) if s.r.random() < .5 or b == MAX else ('<', b + 1)))]
        if not inside: ts = [s.test('<', a), s.test('>', b)]
        s.r.shuffle(ts)
        return s.join('and' if inside else 'or', ts)
    def chain(s):
        r = s.r; at = lambda: r.choice([0, 32, 48, 65, 100, 200, 240] if s.small else [0, 0, 48, 65, -7, -64, 1000, MIN, MIN + 70, MAX - 130, MAX - 63, r.randint(MIN, MAX)])
        k = r.randint(0, 6); a = at(); w = r.choice([0, 1, 2, 9, 25, 62, 63, 64, -1, -5])
        if k == 0: return s.range(a, a + w)
        if k == 1: return s.range(a, a + w, False)
        if k == 2:                                         # two ranges, often with one different bit
            bit = r.choice([1, 2, 4, 8, 16, 32, 64, 128, 1 << 40, 24]); a -= a % bit if r.random() < .7 else 0
            ts = [s.range(a, a + abs(w) % bit), s.range(a + bit, a + bit + abs(w) % bit)]; r.shuffle(ts)
            return s.join('or', ts)
        if k in (3, 4):                                    # some numbers, or none of them
            span = r.choice([3, 8, 30, 63, 64, 65, 200]); ns = [a, a + span] + [a + r.randint(0, span) for _ in range(r.randint(0, 6))]
            if r.random() < .3: ns.append(ns[0])
            r.shuffle(ns)
            if r.random() < .3: return s.join('or', [s.test('=', n) for n in ns] + [s.range(a + 1, a + 4)])
            return s.join('or', [s.test('=', n) for n in ns]) if k == 3 else s.join('and', [s.test('!=', n) for n in ns])
        if k == 5: return s.join(r.choice(['or', 'and']), [s.chain() for _ in range(2)])
        return s.join(r.choice(['or', 'and']), [s.test(r.choice(list(OPS)), a + r.randint(-70, 70)) for _ in range(r.randint(2, 5))])
    def fn(s, i):
        text, f = s.chain(); k = s.r.random(); v = s.r.choice([(f'(+ x {i})', lambda x: wrap(x + i)), (str(i + 2), lambda x: i + 2), ('(* x x)', lambda x: wrap(x * x))])
        if k < .3: return f'(as i64 {text})', lambda x: int(f(x))
        if k < .6: return f'(if {text} {v[0]} x)', lambda x: v[1](x) if f(x) else x
        if k < .7: return f'(do (var y {i}) (when {text} (+= seen 1) (set! y seen) (set! seen (- seen 1))) y)', lambda x: 1 if f(x) else i
        if k < .8:                                         # something between the tests that must stay there
            s.num(7); return f'(if (and (>= x 0) (< x 8) (> (at v8 x) 2) {text}) 1 0)', lambda x: int(0 <= x < 8 and [3, 1, 4, 1, 5, 9, 2, 6][x] > 2 and f(x))
        ns = sorted({s.num(s.r.choice([0, 32, 64]) + s.r.randint(0, 40)) for _ in range(s.r.randint(3, 7))})
        return f'(match x {" ".join(f"({n} {n % 3})" for n in ns)} (_ 5))', lambda x: x % 3 if x in ns else 5

CHECKED = """(defn near-end [x i64] -> i64 (if (and (< x 9223372036854775807) (> (+ x 1) 5)) 1 0))
(defn main [] (def f near-end) (println (f 9223372036854775807) " " (f 9223372036854775806) " " (f 4) " " (f -9223372036854775808)))
"""
def checked(d):
    """the second test has an overflow check: it must run only after the first one"""
    open(f'{d}/c.lun', 'w').write(CHECKED)
    for backend in (['own'] if OWN else []) + ['llvm']:
        q = subprocess.run(['bin/lunula', 'run', '--checked-arith', f'{d}/c.lun'], capture_output=True, text=True, env={**os.environ, 'LUNULA_BACKEND': backend})
        if q.stdout.split() != ['0', '1', '0', '0']: raise SystemExit(f'--checked-arith ({backend}): {q.stdout} {q.stderr}')

DEAD = """(defn f [c i64, e i64] -> i64
  (var n 0)
  (when (and (>= c 9) (<= c 3)) (var j 0) (while (< j e) (when (or (= c 1) (= c 2) (= c 3)) (+= n j)) (inc! j)))
  (when (and (>= c 20) (< c 20)) (for [i 0 e] (for [k 0 i] (when (and (>= c 5) (<= c 8)) (println k)))))
  (if (and (>= c 5) (<= c 25)) (if (or (< c 5) (> c 25)) (while (< n e) (inc! n)) (+= n 100)) (when (or (= c 1) (= c 2)) (+= n 7)))
  (when (or (= c 30) (= c 31) (= c 32)) (+= n 1000))
  n)
(defn main [] (def g f) (each [c [0 1 2 3 5 25 26 30 32 33]] (print (g c 4) " ")))
"""
def dead_loops(d):
    """joined tests leave loops that nothing goes to; the tests after them still become one"""
    open(f'{d}/d.lun', 'w').write(DEAD)
    for backend in (['own'] if OWN else []) + ['llvm']:
        q = subprocess.run(['bin/lunula', 'run', f'{d}/d.lun'], capture_output=True, text=True, env={**os.environ, 'LUNULA_BACKEND': backend, 'LUNULA_CHECK': '1'})
        if q.stdout.split() != '0 7 7 0 100 100 0 1000 1000 0'.split(): raise SystemExit(f'loops that nothing goes to ({backend}): {q.stdout} {q.stderr}')

def long_chain(d):
    """600 numbers that cannot become one test: the search must not take much longer than for two values in turn, which have no search"""
    def cost(names):                                       # processor time, so other programs on the computer do not count
        chain = ' '.join(f'(= {names[k % len(names)]} {k * 1000})' for k in range(600))
        open(f'{d}/long.lun', 'w').write(f'(defn f [c i64, e i64] -> bool (or {chain}))\n(defn main [] (def g f) (println (g (sys/argc) 5)))\n')
        start = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
        subprocess.run(['bin/lunula', 'build', '--emit-mir-opt', f'{d}/long.lun', '-o', f'{d}/long.mir'], check=True)
        return resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - start
    one, two = min(cost('c') for _ in range(3)), min(cost('ce') for _ in range(3))
    if one > 15 * two: raise SystemExit(f'a chain of 600 tests of one value: {one:.2f} s to compile, and {two:.2f} s with two values')

def program(i):
    """text, and what it prints. The loops over all values can do several trips at once."""
    r = random.Random(SEED * 1000003 + i); t = T(r, i % 3 == 2); fns = [t.fn(j) for j in range(24)]; tests = [t.chain() for _ in range(8)]
    xs = set()
    for n in t.nums | {0, 1, -1, 255}:
        for by in (0, 1, -1, 32, -32, 64, -64, 1 << 40, MIN, 48, -7): xs.add(wrap(n + by))
    xs = sorted(x for x in xs if not t.small or 0 <= x <= 255) + ([] if t.small else [MIN, MAX, MIN + 1, MAX - 1] + [r.randint(MIN, MAX) for _ in range(9)])
    vec = '(def xs (new Bytes))' if t.small else '(def xs (new (Vec i64)))'
    src = '(def v8 [3 1 4 1 5 9 2 6])\n(var seen 0)\n' + ''.join(f'(defn f{j} [x i64] -> i64 {b})\n' for j, (b, _) in enumerate(fns))
    kind = 'Bytes' if t.small else '(Vec i64)'
    src += ''.join(f'(defn n{j} [xs {kind}] -> i64 (var n 0) (for [i 0 (.len xs)] (def x (at xs i)) (when {b} (inc! n))) n)\n' for j, (b, _) in enumerate(tests))
    counts = [t.chain() for _ in range(6)]; to = 256 if t.small else 130  # the counter of a loop, and a loop that ends with the tests
    src += ''.join(f'(defn c{j} [] -> i64 (var n 0) (for [x {to - 256} {to}] (when {b} (+= n x))) n)\n(defn w{j} [xs {kind}] -> i64 (var i 0) (while (and (< i (.len xs)) (let [x (at xs i)] (not {b}))) (inc! i)) i)\n' for j, (b, _) in enumerate(counts))
    src += f'(defn main []\n  {vec}\n' + ''.join('  ' + ' '.join(f'(.push xs {x})' for x in xs[k:k + 8]) + '\n' for k in range(0, len(xs), 8))
    src += ''.join(f'  (each [x xs] (print (f{j} x) " ")) (println "")\n' for j in range(len(fns))) + ''.join(f'  (println (n{j} xs))\n' for j in range(len(tests))) + ''.join(f'  (println (c{j}) " " (w{j} xs))\n' for j in range(len(counts))) + ')\n'
    want = ''.join(' '.join(str(f(x)) for x in xs) + ' \n' for _, f in fns) + ''.join(f'{sum(bool(f(x)) for x in xs)}\n' for _, f in tests)
    want += ''.join(f'{sum(x for x in range(to - 256, to) if f(x))} {next((k for k, x in enumerate(xs) if f(x)), len(xs))}\n' for _, f in counts)
    return src, want

def main():
    print(f'ranges: {N} programs, seed {SEED}', flush=True)
    with tempfile.TemporaryDirectory() as d:
        if OWN: shapes(d); long_chain(d)
        checked(d); dead_loops(d)
        for i in range(N):
            src, want = program(i); open(f'{d}/p.lun', 'w').write(src)
            for target in (['own'] if OWN else []) + ['llvm', 'wasm']:
                opt = ['--target', 'wasm32'] if target == 'wasm' else []
                c = subprocess.run(['bin/lunula', 'build', *opt, f'{d}/p.lun', '-o', f'{d}/p'], capture_output=True, text=True, env={**os.environ, 'LUNULA_CHECK': '1', **({} if opt else {'LUNULA_BACKEND': target})})
                if c.returncode: raise SystemExit(f'build failed ({target}): {c.stderr[:1500]}\n{src}')
                q = subprocess.run(['node', 'tests/run-wasm.mjs', f'{d}/p'] if opt else [f'{d}/p'], capture_output=True, text=True, timeout=60)
                if q.returncode or q.stdout.split() != want.split():
                    bad = [(k, a[:200], b[:200]) for k, (a, b) in enumerate(zip(want.split('\n'), q.stdout.split('\n'))) if a.split() != b.split()][:2]
                    raise SystemExit(f'program {i} of seed {SEED} is wrong ({target}): status {q.returncode} {q.stderr[:300]}, line, right, printed: {bad}\n{src if not bad else src.split(chr(10))[2 + bad[0][0]]}')
    print(f'ok: {N} programs')
if __name__ == '__main__': main()
