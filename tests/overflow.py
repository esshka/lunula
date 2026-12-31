#!/usr/bin/env python3
"""--checked-arith: fixed programs, std/ with the option, and random programs against exact integers of Python.

A random program has functions of i64 with sums, products, branches and loops. Python calculates each one without a limit and
knows the first operation that does not fit. Our own backend, LLVM and wasm must all stop there with the same message, or
print the same number. A build with --paranoid shows that no check was removed wrongly. Usage: python3 tests/overflow.py [count] [seed]
"""
import json, os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from calls import no_calls
N = int(sys.argv[1]) if len(sys.argv) > 1 else 24
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 30)
PER = 10                                                   # functions in a program
MIN, MAX = -2**63, 2**63 - 1
OWN = (os.uname().sysname, os.uname().machine) in (('Darwin', 'arm64'), ('Linux', 'aarch64'))
NODE = '''const fs = require('fs'); (async () => { const m = await WebAssembly.compile(fs.readFileSync(process.argv[1])); const out = [];
for (const [f, ...as] of JSON.parse(process.argv[2])) { let mem, err = '', r = null; const text = ['', '', ''];
  const env = { lunula_write(fd, p, n) { text[fd] += Buffer.from(mem.buffer, Number(p), Number(n)); } };
  const i = await WebAssembly.instantiate(m, { env }); mem = i.exports.memory;
  try { r = i.exports[f](...as.map(BigInt)); } catch (e) { if (!(e instanceof WebAssembly.RuntimeError)) throw e; err = 'trap'; }
  out.push([err ? 1 : 0, r == null ? text[1] : String(r), text[2]]); }
console.log(JSON.stringify(out)); })();'''

def sh(cmd, **env):
    q = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env={**os.environ, 'LUNULA_CHECK': '1', **env})
    q.stderr = no_calls(q.stderr); return q
def build(src, out, *opts, backend=None):
    c = sh(['bin/lunula', 'build', *opts, src, '-o', out], **({'LUNULA_BACKEND': backend} if backend else {}))
    if c.returncode: raise SystemExit(f'build {opts} {backend} failed: {c.stderr[:1500]}\n{open(src).read()}')
def wasm(path, calls): return json.loads(subprocess.run(['node', '-e', NODE, path, json.dumps(calls)], capture_output=True, text=True, check=True).stdout)

# --- fixed programs: the body of main or a whole program, and what it prints, or the operation where it stops

FIXED = [
    ('add', '(var x 9223372036854775807) (+= x 1) (println x)', '1:43: the result of 9223372036854775807 + 1'),
    ('sub', '(var x -9223372036854775808) (println (- x 1))', '1:53: the result of -9223372036854775808 - 1'),
    ('mul', '(var x 4611686018427387904) (println (* x 2))', '1:52: the result of 4611686018427387904 * 2'),
    ('negate', '(var x -9223372036854775808) (println (- x))', '1:53: the result of 0 - -9223372036854775808'),
    ('constants', '(println (+ 9223372036854775807 1))', '1:24: the result of 9223372036854775807 + 1'),
    ('constant minus', '(println (- -9223372036854775808))', '1:24: the result of 0 - -9223372036854775808'),
    ('constant product', '(println (* 3037000500 3037000500))', '1:24: the result of 3037000500 * 3037000500'),
    ('named constant', '(def BIG 9223372036854775807)\n(defn main [] (println (+ BIG 1)))', '2:24: the result of 9223372036854775807 + 1'),
    ('unused', '(var x 9223372036854775807) (+ x 1) (println "after")', '1:43: the result of 9223372036854775807 + 1'),
    ('global', '(var g 9223372036854775807)\n(defn main [] (inc! g) (println g))', '2:15: the result of 9223372036854775807 + 1'),
    ('first of three', '(var x 9223372036854775807) (println (+ x 1 -1))', '1:52: the result of 9223372036854775807 + 1'),
    ('before output', '(var x 9223372036854775807) (print "a") (print (* x x))', '1:62: the result of 9223372036854775807 * 9223372036854775807'),
    ('sum in a loop', '(def v [9223372036854775807 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1 5]) (var s 0) (for [i 0 (.len v)] (+= s (at v i))) (println s)',
     '1:109: the result of 9223372036854775807 + 1'),
    ('raw offset', '(def v [1 2 3]) (def b (new Bytes 80)) (var i 2305843009213693952) (println (raw/load i64 (as Ptr b) (* i 8)))', '1:116: the result of 2305843009213693952 * 8'),
    ('limits', '(var a 9223372036854775807) (var b -9223372036854775808) (println (+ a b) " " (+ a 0) " " (- b 0) " " (* b 1) " " (* a -1) " " (- a) " " (- -1 b) " " (- (+ b 1)))',
     '-1 9223372036854775807 -9223372036854775808 -9223372036854775808 -9223372036854775807 -9223372036854775807 9223372036854775807 9223372036854775807'),
    ('products', '(var a 3037000499) (var b -4294967296) (println (* a a) " " (* b 2147483648) " " (* -2 4611686018427387904) " " (* b b 0))', '1:127: the result of -4294967296 * -4294967296'),
    ('wrap', '(var a 9223372036854775807) (var b -9223372036854775808) (println (wrap+ a 1) " " (wrap- b 1) " " (wrap- b) " " (wrap* a a a) " " (wrap+ a 1 -1))',
     '-9223372036854775808 9223372036854775807 -9223372036854775808 9223372036854775807 9223372036854775807'),
    ('through the maximum', '(var n 0) (for [i 9223372036854775805 :through 9223372036854775807] (inc! n)) (println n)', '3'),
    ('floats', '(println (* 1.0e300 1.0e300) " " (- (+ 0.5 1.0)))', 'inf -1.5'),
    ('division', '(var a -9223372036854775808) (println (/ a -1) " " (% a -1))', '-9223372036854775808 0'),
]

def fixed(d):
    calls = 0; bad = []
    for i, (name, code, want) in enumerate(FIXED):
        src = code if '(defn main' in code else f'(defn main [] {code})'
        stop = want.startswith(('1:', '2:')); p = f'{d}/f{i}.lun'; open(p, 'w').write(src + '\n')
        for how in ['own'] * OWN + ['llvm', 'wasm']:
            if how == 'wasm':
                build(p, f'{d}/f{i}.wasm', '--target', 'wasm32', '--checked-arith'); got = wasm(f'{d}/f{i}.wasm', [['main']])[0]
            else:
                build(p, f'{d}/f{i}', '--checked-arith', backend=how); q = sh([f'{d}/f{i}']); got = [q.returncode, q.stdout, q.stderr]
            ok = got[0] == 1 and got[2] == f'{p}:{want} does not fit in i64\n' if stop else got[0] == 0 and got[1] == want + '\n'
            calls += 1
            if not ok: bad.append(f'{name} with {how}: {got}, wanted {want}')
    return calls, bad

def expect(bad, name, ok, info=''):
    if not ok: bad.append(f'{name}: {info}')
def options(d):
    """the option in each command, and nothing new without it"""
    bad = []; p = f'{d}/o.lun'
    open(p, 'w').write('(defn at-most [v (Vec i64), i i64] -> i64 (if (and (>= i 0) (< i (.len v))) (at v (- (+ i 1) 1)) (* i 3)))\n(defn main [] (println (at-most [1 2] 7) (sys/arg 1)))\n(deftest "t" (var x 9223372036854775807) (+= x 1))\n')
    q = sh(['bin/lunula', 'verify', '--checked-arith', p]); expect(bad, 'verify', ' overflow_elided=2/4' in q.stdout, q.stdout + q.stderr)
    q = sh(['bin/lunula', 'verify', p]); expect(bad, 'verify without it', 'overflow' not in q.stdout and q.returncode == 0, q.stdout)
    q = sh(['bin/lunula', 'verify', '--strict', '--checked-arith', p]); expect(bad, 'verify --strict', q.returncode == 0, q.stderr)
    q = sh(['bin/lunula', 'check', '--checked-arith', p]); expect(bad, 'check', q.stdout == 'ok\n', q.stderr)
    q = sh(['bin/lunula', 'run', '--checked-arith', p, 'word']); expect(bad, 'run with arguments', q.stdout == '21word\n', q.stdout + q.stderr)
    q = sh(['bin/lunula', 'test', '--checked-arith', p]); expect(bad, 'test', q.returncode == 1 and 'does not fit' in q.stderr, q.stdout + q.stderr)
    q = sh(['bin/lunula', 'test', p]); expect(bad, 'test without it', q.returncode == 0, q.stdout + q.stderr)
    open(p, 'w').write('(defmacro big [] (* 4611686018427387904 2))\n(defn main [] (println (big)))\n')
    q = sh(['bin/lunula', 'check', '--checked-arith', p]); expect(bad, 'macro', 'error[macro_error]' in q.stderr, q.stderr)
    q = sh(['bin/lunula', 'check', p]); expect(bad, 'macro without it', q.returncode == 0, q.stderr)
    open(p, 'w').write('(comptime (defn mix [a b] (wrap+ (wrap* a 9223372036854775807) b)))\n(defmacro mixed [a b] (mix a b))\n(defmacro low [] (wrap- -9223372036854775808))\n(defn main [] (println (mixed 3 9223372036854775807) " " (low)))\n')
    q = sh(['bin/lunula', 'run', '--checked-arith', p]); expect(bad, 'wrap+ in a macro', q.stdout == '-4 -9223372036854775808\n', q.stdout + q.stderr)
    same = '(defn f [a i64, b i64] -> i64 (@+ (@* a b) (@- a) (@- b 7)))\n(defn main [] (println (f 3 4)))\n'
    out = []
    for w in ('', 'wrap'):                                  # without the option, wrap+ is +
        open(p, 'w').write(same.replace('@', w))
        for t in (['--target', 'wasm32'], ['--emit-ir'], []): build(p, f'{d}/o', *t); out.append(open(f'{d}/o', 'rb').read())
    expect(bad, 'wrap+ and + make the same program', out[:3] == out[3:])
    return 13, bad

def library(d):
    """std/ gives the same results with the option"""
    bad = []; jobs = []
    for b in ['own'] * OWN + ['llvm']:
        for p in ['tests/stdlib', 'tests/lisp', 'tests/url', 'tests/crypto', 'tests/derive', 'tests/ownership', 'examples/embed_lisp', 'examples/inventory', 'examples/structs', 'examples/contracts', 'examples/strict', 'examples/macros']: jobs.append((['run'], p, b))
        for p in ['tests/memory', 'tests/defer', 'tests/secrets', 'tests/sockets', 'tests/effects', 'tests/optimizer', 'examples/structs']: jobs.append((['test'], p, b))
    def job(j):
        cmd, p, b = j
        q = sh(['bin/lunula', *cmd, '--checked-arith', p + '.lun'], LUNULA_BACKEND=b)
        return f'{p} with {b}: status {q.returncode} {q.stdout[-300:]} {q.stderr[-500:]}' if q.returncode else ''
    def web(p):
        o = f'{d}/{os.path.basename(p)}.wasm'; build(p + '.lun', o, '--target', 'wasm32', '--checked-arith')
        a = sh(['bin/lunula', 'run', p + '.lun']); b = sh(['node', 'tests/run-wasm.mjs', o])
        return '' if (a.returncode, a.stdout) == (b.returncode, b.stdout) else f'{p} as wasm differs: {b.stderr[-500:]}'
    with ThreadPoolExecutor(4) as pool: bad += [x for x in pool.map(job, jobs) if x]; bad += [x for x in pool.map(web, ['tests/ownership', 'examples/embed_lisp', 'examples/inventory', 'examples/structs']) if x]
    return len(jobs) + 4, bad

# --- random programs --------------------------------------------------------------------------------------------------

class Stop(Exception): pass
class Leave(Exception): pass
def wrapped(x): return (x + 2**63) % 2**64 - 2**63
EDGE = [0, 1, -1, 2, -2, 3, 7, -8, MAX, MAX - 1, MIN, MIN + 1, 2**62, -2**62, 2**31, -2**31, 2**32, 3037000499, 3037000500, -3037000500, 2**63 // 3, -(2**63 // 5), 10**15, -10**15, 10**17]

class G:
    """An expression is a function of the variables, and its text; each operation starts a new line, so a line names it"""
    def __init__(s, r): s.r = r; s.lines = ['']; s.n = 0; s.fuel = 0
    def put(s, t): s.lines[-1] += t
    def new(s): s.lines.append(''); return len(s.lines)
    def num(s): return s.r.choice(EDGE) if s.r.random() < .35 else s.r.randint(-12, 12)
    def name(s): s.n += 1; return f'x{s.n}'
    def ex(s, vs, d=0):
        r = s.r; k = r.random()
        if d > 2 or k < .3:
            if r.random() < .7: v = r.choice(vs); s.put(v); return lambda e: e[v]
            c = s.num(); s.put(str(c)); return lambda e: c
        if k < .72:
            op = r.choice('++--*'); line = s.new(); s.put(f'({op} '); a = s.ex(vs, d + 1); s.put(' '); b = s.ex(vs, d + 1); s.put(')')
            def run(e):
                x = a(e); y = b(e); z = x + y if op == '+' else x - y if op == '-' else x * y
                if not MIN <= z <= MAX: raise Stop(f'{line}:1: the result of {x} {op} {y}')
                return z
            return run
        if k < .77:
            line = s.new(); s.put('(- '); a = s.ex(vs, d + 1); s.put(')')
            def run(e):
                x = a(e)
                if x == MIN: raise Stop(f'{line}:1: the result of 0 - {x}')
                return -x
            return run
        if k < .85:
            op = r.choice('+-*'); s.put(f'(wrap{op} '); a = s.ex(vs, d + 1); s.put(' '); b = s.ex(vs, d + 1); s.put(')')
            return lambda e: (lambda x, y: wrapped(x + y if op == '+' else x - y if op == '-' else x * y))(a(e), b(e))
        if k < .90: m = r.choice([1, 7, 15, 255]); s.put('(bit-and '); a = s.ex(vs, d + 1); s.put(f' {m})'); return lambda e: a(e) & m
        if k < .93: m = r.randint(0, 40); s.put('(>> '); a = s.ex(vs, d + 1); s.put(f' {m})'); return lambda e: a(e) >> m
        if k < .96: s.put('(at v (bit-and '); a = s.ex(vs, d + 1); s.put(' 7))'); return lambda e: e['v'][a(e) & 7]
        s.put('(if '); c = s.cond(vs); s.put(' '); a = s.ex(vs, d + 1); s.put(' '); b = s.ex(vs, d + 1); s.put(')')
        return lambda e: a(e) if c(e) else b(e)
    def cond(s, vs):
        r = s.r
        if r.random() < .35:                               # a range, so that the prover knows something
            v = r.choice(vs); lo = r.choice([0, -5, -100, 1, MIN]); hi = r.choice([10, 1000, 2**31, 10**14, MAX])
            s.put(f'(and (>= {v} {lo}) (<= {v} {hi}))'); return lambda e: lo <= e[v] <= hi
        op = r.choice(['<', '<=', '>', '>=', '=', '!=']); s.put(f'({op} '); a = s.ex(vs, 2); s.put(' '); b = s.ex(vs, 2); s.put(')')
        return lambda e: (lambda x, y: {'<': x < y, '<=': x <= y, '>': x > y, '>=': x >= y, '=': x == y, '!=': x != y}[op])(a(e), b(e))
    def block(s, vs, mut, n, d):
        vs, mut, out = list(vs), list(mut), []
        for _ in range(n): out.append(s.stmt(vs, mut, d)); s.put(' ')
        def run(e):
            for f in out: f(e)
        return run
    def stmt(s, vs, mut, d):
        r = s.r; k = r.random()
        if k < .25 or not mut:
            v = s.name(); s.put(f'(var {v} '); a = s.ex(vs); s.put(')'); vs.append(v); mut.append(v)
            def run(e): e[v] = a(e)
            return run
        if k < .55 or d > 2:
            v = r.choice(mut); s.put(f'(set! {v} '); a = s.ex(vs); s.put(')')
            def run(e): e[v] = a(e)
            return run
        if k < .62:
            s.put('(set! (at v (bit-and '); i = s.ex(vs, 1); s.put(' 7)) '); a = s.ex(vs, 1); s.put(')')
            def run(e): j = i(e) & 7; e['v'][j] = a(e)
            return run
        if k < .78:
            s.put('(when '); c = s.cond(vs); s.put(' '); b = s.block(vs, mut, r.randint(1, 3), d + 1); s.put(')')
            def run(e):
                if c(e): b(e)
            return run
        if k < .92:
            i = s.name(); lo = r.choice([0, 0, 0, 1, -3, MAX - 4, MIN]); n = r.randint(0, 20); hi = min(lo + n, MAX); s.put(f'(for [{i} {lo} {hi}] '); b = s.block(vs + [i], mut, r.randint(1, 3), d + 1); s.put(')')
            def run(e):
                for j in range(lo, hi):
                    e[i] = j; b(e)
            return run
        v = r.choice(mut); m = r.choice([10, 100, MAX, 'a']); n = r.randint(1, 3); c = s.name(); add = r.choice([1, 2, 5, 'b'])
        line = 0; s.put(f'(var {c} 0) (while (and (< {v} {m}) (< {c} 40)) '); b = s.block(vs, [x for x in mut if x != v], n, d + 1); s.put(f'(inc! {c}) '); line = s.new(); s.put(f'(+= {v} {add}))')
        def run(e):
            e[c] = 0
            while e[v] < (e['a'] if m == 'a' else m) and e[c] < 40:
                b(e); e[c] += 1; x, y = e[v], e['b'] if add == 'b' else add
                if x + y > MAX or x + y < MIN: raise Stop(f'{line}:1: the result of {x} + {y}')
                e[v] = x + y
        return run
    def fn(s, i):
        s.new(); s.put(f'(defn f{i} [a i64, b i64, v (Vec i64)] -> i64 (var s a) '); vs = ['a', 'b', 's']; mut = ['s']
        b = s.block(vs, mut, s.r.randint(2, 6), 0); a = s.ex(['a', 'b', 's']); s.put(')')
        x, y = (s.r.choice(EDGE) if s.r.random() < .5 else s.r.randint(-50, 50) for _ in '12'); v = [s.num() for _ in range(8)]
        s.new(); s.put(f'(defn c{i} [] -> i64 (f{i} {x} {y} [{" ".join(map(str, v))}]))')
        def run():
            e = {'a': x, 'b': y, 's': x, 'v': list(v)}
            try: b(e); return [0, str(a(e)), '']
            except Stop as t: return [1, '', str(t)]
        return run

def program(d, i):
    g = G(random.Random(SEED * 1000003 + i)); want = [g.fn(k)() for k in range(PER)]
    g.new(); g.put('(defn main [] (def w (str/to-i64 (sys/arg 1))) ' + ' '.join(f'(when (= w {k}) (print (c{k})))' for k in range(PER)) + ')')
    p = f'{d}/p{i}.lun'; src = '\n'.join(g.lines) + '\n'; open(p, 'w').write(src.replace('(sys/arg 1)', '(if-target wasm32 "" (sys/arg 1))'))
    q = sh(['bin/lunula', 'verify', '--checked-arith', p]); m = re.search(r'overflow_elided=(\d+)/(\d+)', q.stdout)
    if not m: raise SystemExit(f'did not compile: {q.stderr[:1500]}\n{src}')
    text = lambda w: [w[0], w[1], f'{p}:{w[2]} does not fit in i64\n' if w[0] else '']
    def look(how, k, got):
        if got != text(want[k]): raise SystemExit(f'program {i} of seed {SEED}, function f{k} with {how}:\ngot    {got}\nwanted {text(want[k])}\n{src}')
    for how, opts, backend in [('own', [], 'own'), ('own --paranoid', ['--paranoid'], 'own')] * OWN + [('llvm', ['--release'], 'llvm')] + [('llvm --paranoid', ['--paranoid', '--dev'], 'llvm')] * (not OWN):
        build(p, f'{d}/p{i}', '--checked-arith', *opts, backend=backend)
        for k in range(PER): q = sh([f'{d}/p{i}', str(k)]); look(how, k, [q.returncode, q.stdout, q.stderr])
    build(p, f'{d}/p{i}.wasm', '--target', 'wasm32', '--checked-arith')
    for k, got in enumerate(wasm(f'{d}/p{i}.wasm', [[f'c{k}'] for k in range(PER)])): look('wasm', k, got)
    for f in (p, f'{d}/p{i}', f'{d}/p{i}.wasm'): os.remove(f)
    return sum(w[0] for w in want), int(m[1]), int(m[2])

def main():
    print(f'overflow: {N} random programs with {PER} functions, seed {SEED}', flush=True)
    bad = []
    with tempfile.TemporaryDirectory() as d:
        for f in (fixed, options, library):
            n, b = f(d); bad += b; print(f'  {f.__name__}: {n} checks, {len(b)} failed', flush=True)
        for b in bad: print('  FAIL', b)
        with ThreadPoolExecutor(max(1, os.cpu_count() // 2)) as pool:
            try: res = list(pool.map(lambda i: program(d, i), range(N)))
            except BaseException: pool.shutdown(cancel_futures=True); raise
    stops, proved, total = (sum(c) for c in zip(*res)) if res else (0, 0, 0)
    print(f'{"ok" if not bad else "FAILED"}: {N * PER} random functions, {stops} stopped at the right operation, {proved}/{total} checks proved, no difference')
    sys.exit(bool(bad))
if __name__ == '__main__': main()
