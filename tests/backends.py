#!/usr/bin/env python3
"""Random programs built by our own code generator and by LLVM must print the same.

A third build replaces some calls with an effect whose handler makes the same call: the output
must not change. Half of the programs use --checked-arith. Every second program comes from fuzz.py: containers with several names, which test
what the optimizer knows about memory. The other half also has loops with a `match` on an enum from outside of the loop. If LLVM with and without optimization does not agree with
itself, LLVM without optimization is right: program 246 of seed 22 shows such an error of LLVM 21 and 23. Usage: python3 tests/backends.py [count] [seed]
"""
import os, random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import fuzz
from calls import no_calls
N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 30)
INTS = [0, 1, -1, 2, 3, 7, 8, 63, 64, 255, 4095, 4096, 65535, 65536, -65537, 16777216, 2147483647, -2147483648, 4294967295, 9223372036854775807, -9223372036854775808, 81985529216486895]
FLOATS = ['0.0', '-0.0', '1.0', '0.5', '-2.25', '3.141592653589793', '1.0e300', '1.0e-300', '123456789.0', '-7.0']

class G:
    def __init__(s, r): s.r = r; s.n = 0; s.fns = []; s.loops = 0
    def name(s): s.n += 1; return f'x{s.n}'
    def lit(s, t):
        r = s.r
        if t == 'f64': return r.choice(FLOATS)
        if t == 'bool': return r.choice(['true', 'false'])
        return str(r.choice(INTS) if r.random() < .35 else r.randint(-20, 20))
    def pick(s, t, env):
        c = [n for n, k, _ in env if k == t]
        return s.r.choice(c) if c and s.r.random() < .85 else s.lit(t)
    def ex(s, t, env, d=0):
        r = s.r; k = r.random()
        if d > 3 or k < .25: return s.pick(t, env)
        e = lambda u: s.ex(u, env, d + 1)
        if k < .33: return f'(if {e("bool")} {e(t)} {e(t)})'
        if k < .45:
            c = [f for f in s.fns if f[2] == t]
            if c: n, ps, _ = r.choice(c); return f'({n} {" ".join(e(p) for p in ps)})'
        if k < .49: v = s.name(); u = r.choice(['i64', 'f64']); return f'(let [{v} {e(u)}] {s.ex(t, env + [(v, u, 0)], d + 1)})'
        if k < .52: v = s.name(); return f'((fn [{v} {t}] -> {t} {s.ex(t, env + [(v, t, 0)], d + 1)}) {e(t)})'
        if t == 'i64':
            if k < .72: return f'({r.choice("+ - * bit-and bit-or bit-xor".split())} {e(t)} {e(t)})'
            if k < .78: return f'({r.choice("/ %".split())} {e(t)} {r.choice([str(r.choice([1, 2, 3, 8, 10, -1, -3, 1000003])), f"(bit-or 1 {e(t)})"])})'
            if k < .84: return f'({r.choice("<< >> >>>".split())} {e(t)} {r.choice([str(r.randint(0, 63)), e(t)])})'
            if k < .87: return f'(as i64 {e("f64")})'
            if k < .90: return f'(as {r.choice(["u8", "i32", "u32"])} {e(t)})'
            if k < .92: return f'(bit-not {e(t)})'
            if k < .95: return f'(as i64 {e("bool")})'
            if k < .97: return f'(ask-i {e(t)} {e(t)})'
            return f'(at vv (bit-and {e(t)} 7))'
        if t == 'f64':
            if k < .85: return f'({r.choice("+ - * /".split())} {e(t)} {e(t)})'
            if k < .88: return f'(as f64 {e("i64")})'
            if k < .91: return f'(math/{r.choice(["sqrt", "floor", "ceil"])} {e(t)})'
            if k < .93: return f'(- {e(t)})'
            if k < .96: return f'(ask-f {e(t)} {e("i64")})'
            return f'(% {e(t)} 3.5)'
        if k < .5: return s.chain(s.pick('i64', env) if k < .45 else e('i64'))
        u = r.choice(['i64', 'i64', 'f64'])
        if k < .85: return f'({r.choice("= != < <= > >=".split())} {e(u)} {e(u)})'
        if k < .95: return f'({r.choice(["and", "or"])} {e(t)} {e(t)})'
        return f'(not {e(t)})'
    def chain(s, x):                                       # several tests of one value, which compiler/ranges.lun can join
        r = s.r; v = s.name(); a = r.choice(INTS) if r.random() < .3 else r.randint(-20, 20); w = r.choice([0, 1, 5, 9, 25, -2])
        n = lambda d: max(-1 << 63, min((1 << 63) - 1, a + d))
        def two(d): ts = [f'(>= {v} {n(d)})', f'(<= {v} {n(d + w)})']; r.shuffle(ts); return f'(and {" ".join(ts)})'
        k = r.random(); ns = [n(r.randint(0, r.choice([8, 63, 64]))) for _ in range(r.randint(3, 6))]
        if k < .25: t = two(0)
        elif k < .4: t = f'(or (< {v} {n(0)}) (> {v} {n(w)}))'
        elif k < .6: t = f'(or {two(0)} {two(r.choice([1, 2, 4, 8, 16, 32, 24]))})'
        elif k < .8: t = '(or ' + ' '.join(f'(= {v} {c})' for c in ns) + ')'
        else: t = '(and ' + ' '.join(f'(!= {v} {c})' for c in ns) + ')'
        return f'(let [{v} {x}] {t})'
    def body(s, env, n):
        r = s.r; out = []; env = list(env)
        for _ in range(n):
            k = r.random(); mut = [(a, t) for a, t, m in env if m]
            if k < .4: v = s.name(); t = r.choice(['i64', 'i64', 'f64', 'bool']); out.append(f'(var {v} {s.ex(t, env)})'); env.append((v, t, 1))
            elif k < .65 and mut: v, t = r.choice(mut); out.append(f'(set! {v} {s.ex(t, env)})')
            elif k < .75: out.append(f'(when {s.ex("bool", env)} {s.body(env, 2)[0]} (do))')
            elif k < .83: out.append(f'(set! (at vv (bit-and {s.ex("i64", env, 2)} 7)) {s.ex("i64", env, 1)})')
            elif s.loops < 2:
                s.loops += 1; i = s.name()
                out.append(f'(for [{i} 0 {r.randint(1, 6)}] {s.body(env + [(i, "i64", 0)], r.randint(1, 3))[0]}{r.choice(["", " (when " + s.ex("bool", env, 2) + " (break))", " (when " + s.ex("bool", env, 2) + " (continue)) (set! (at vv 0) " + i + ")"])})')
                s.loops -= 1
        return ' '.join(out), env
    def fn(s, i):
        r = s.r; ps = [r.choice(['i64', 'i64', 'f64', 'bool']) for _ in range(r.choice([0, 1, 2, 3, 5, 9, 13]))]; t = r.choice(['i64', 'f64', 'bool'])
        env = [(f'p{j}', p, 0) for j, p in enumerate(ps)]
        b, env2 = s.body(env, r.randint(0, 5)); src = f'(defn f{i} [{" ".join(f"{a} {p}" for a, p, _ in env)}] -> {t} {b} {s.ex(t, env2)})\n'
        s.fns.append((f'f{i}', ps, t))
        if r.random() < .5:                                # a loop of tail calls with all these parameters
            qs = r.sample(range(len(ps)), len(ps))
            args = [f'p{j}' if ps[j] == p and r.random() < .7 else s.ex(p, env, 2) for j, p in zip(qs, ps)]
            src += f'(defn g{i} [n i64 {" ".join(f"{a} {p}" for a, p, _ in env)}] -> {t} (if (<= n 0) {s.ex(t, env, 2)} (become ({r.choice(["g", "g", "h"])}{i} (- n 1) {" ".join(args)}))))\n'
            src += f'(defn h{i} [n i64 {" ".join(f"{a} {p}" for a, p, _ in env)}] -> {t} (become (g{i} n {" ".join(a for a, _, _ in env)})))\n'
            s.fns.append((f'g{i} {r.randint(0, 40)}', ps, t))
        return src

GUARDED = '''(defstruct P [x i64, y i64, v (Vec i64)])
(defstruct R [x i64, y i64])
(defenum E (A P) (B i64 P P) (C (Option P)) (D i64 i64 i64 i64 P) (F f64) N)
(defstruct H [e E, o (Option P), n i64])
(defn mk [n i64] -> P (P n (* n 3) [n]))
(defn show-p [p P] (print p.x " " p.y " " (.len p.v) " "))
(defn show-e [e E] (match e ((A p) (show-p p)) ((B k p q) (show-p p) (show-p q)) ((C o) (match o ((Some p) (show-p p)) (None (print "- ")))) ((D a b c d p) (show-p p)) ((F f) (print f " ")) (N (print "N "))))
'''
def guarded(r):
    """loops that match on an enum from outside of the loop, or look at an address that can be null; returns functions and calls"""
    num = lambda: r.choice(['i', 's', 'k', 'h.n', str(r.randint(0, 9))])
    def act(ps, d=0):                                      # one statement in an arm that has the structs ps
        p = r.choice(ps) if ps else None; k = r.random()
        if p and k < .35: return f'(+= s {p}.{r.choice("xy")})'
        if p and k < .6: return f'(set! {p}.{r.choice("xy")} (bit-and (+ {p}.{r.choice("xy")} {num()}) 1023))'
        if p and p not in 'wy' and k < .7: return f'(when (< (.len {p}.v) 9) (.push {p}.v {num()}))'
        if p and p not in 'wy' and k < .78: return f'(+= s (.len {p}.v))'
        if k < .84 and d < 2: return f'(when {test()} {act(ps, d + 1)})'
        if k < .9 and d < 1: return f'(for [j 0 {r.randint(1, 4)}] {act(ps, 2)})'
        return r.choice(['(+= s 1)', '(inc! h.n)', f'(+= s {num()})', f'(when {test()} (break))' if d < 2 else '(+= s 2)'])
    test = lambda: r.choice(['(> i 2)', '(= (bit-and i 1) 0)', '(< s 50)', '(!= i k)', f'(> h.n {r.randint(0, 9)})'])
    opt = lambda o, d=0: f'(match {o} ((Some t) {act(["t"], 1)}) (None {act([], 1)}))'
    def arms(e):
        return (f'(match {e} ((A a) {act(["a"])} {act(["a"])}) ((B n a b) {act(["a", "b"])} (+= s n) {act(["a", "b"])}) ((C o) {opt("o")}) '
                f'((D m n o q a) (+= s (+ m q)) {act(["a"])}) ((F f) (when (> f 1.0) (+= s 3))) (N {act([])}))')
    def raw(): return f'(when {r.choice(["has", "(!= z (raw/null))", "told"])} {act([r.choice("wy")])})'
    out, calls = [], []
    for j in range(3):
        body = ' '.join(r.choice([lambda: arms('e'), lambda: arms('e'), lambda: arms('h.e'), lambda: opt('h.o'), raw, raw,
                                  lambda: '(match oo ((Some o) (match o ((Some t) (+= s t.x)) (None (+= s 5)))) (None (+= s 7)))',
                                  lambda: f'(when {test()} {arms("e")})'])() for _ in range(r.randint(1, 3)))
        loop = f'(for [i {r.choice(["0", "0", "k"])} n] (when (> s 100000) (set! s (bit-and s 1023))) {body})'
        if r.random() < .3: loop = f'(for [u 0 {r.randint(1, 3)}] {loop})'
        out.append(f'(defn m{j} [e E, h H, oo (Option (Option P)), z Ptr, y R, told bool, k i64, n i64, again bool] -> i64 (when again (return (m{j} e h oo z y told k n false))) '
                   f'(def w (as R z)) (def has (!= z (raw/null))) (var s 0) {loop} s)\n')
        for _ in range(6):
            e = lambda: r.choice(['N', 'N', '(A p)', '(B 2 p (mk 4))', '(B 3 p p)', '(C None)', '(C (Some p))', '(D 1 2 3 4 p)', '(F 1.5)'])
            z = r.choice([0, 0, 1]); o = lambda: r.choice(['None', '(Some p)'])
            calls.append(f'(do (def p (mk {r.randint(0, 9)})) (def w (R 1 2)) (def e {e()}) (def h (H {r.choice(["e", e()])} {o()} {r.randint(0, 5)})) '
                         f'(print (m{j} e h {r.choice(["None", "(Some None)", "(Some (Some p))"])} {"(as Ptr w) w" if z else "(raw/null) (as R (raw/null))"} {"true" if z else "false"} {r.randint(0, 3)} {r.choice([0, 1, 2, 5, 12])} true) " ") '
                         '(show-e e) (show-e h.e) (show-p p) (println w.x " " w.y " " h.n))')
    return GUARDED + ''.join(out), calls

def program(i, effects):
    r = random.Random(SEED * 1000003 + i)
    if i % 2: return fuzz.source(r)
    g = G(r); src = ''.join(g.fn(j) for j in range(r.randint(2, 6))); lines = []
    for n, ps, t in g.fns:
        for _ in range(3): lines.append(f'(println ({n} {" ".join(g.lit(p) for p in ps)}))')
    extra, calls = guarded(random.Random(SEED * 1000003 + i + 500009)); src += extra; lines = calls + lines
    ops = '(ask-i [a i64, b i64] -> i64)', '(ask-f [a f64, n i64] -> f64)'
    work = 'defn work [] ' + ' '.join(lines) + ' (println (at vv 0) " " (at vv 3) " " (at vv 7))'
    head = '(use std/effect [defeffect handle resume])\n(def vv [1 2 3 4 5 6 7 8])\n'
    real = '(defn real-i [a i64, b i64] -> i64 (- (* a 3) b))\n(defn real-f [a f64, n i64] -> f64 (+ a (* 0.5 (as f64 (% n 1000)))))\n'
    if effects:
        return head + real + f'(defeffect Ask {" ".join(ops)})\n\n' + src + f'({work})\n(defn main [] (handle (work) (ask-i [a b] k (resume k (real-i a b))) (ask-f [a n] k (def r (real-f a n)) (resume k r))))\n'
    return head + real + '(defn ask-i [a i64, b i64] -> i64 (real-i a b))\n(defn ask-f [a f64, n i64] -> f64 (real-f a n))\n' + src + f'({work})\n(defn main [] (work))\n'

def run(d, i, backend, effects, mode='--release'):
    src = program(i, effects); b = f'{d}/p{i}{backend}{effects}'; open(b + '.lun', 'w').write(src)
    opt = ['--checked-arith'] if i // 2 % 2 else []
    c = subprocess.run(['bin/lunula', 'build', *opt, mode, b + '.lun', '-o', b], capture_output=True, text=True, env={**os.environ, 'LUNULA_BACKEND': backend, 'LUNULA_CHECK': '1'})
    if c.returncode: raise SystemExit(f'build failed ({backend}): {c.stderr[:1500]}\n{src}')
    q = subprocess.run([b], capture_output=True, text=True, timeout=60)
    os.remove(b); os.remove(b + '.lun')
    return q.returncode, q.stdout, no_calls(q.stderr).replace(b, 'p')

def one(d, i):
    want = run(d, i, 'llvm', False); llvm_wrong = 0
    for backend, effects in [('own', False)] + ([] if i % 2 else [('own', True), ('llvm', True)]):
        got = run(d, i, backend, effects)
        if got != want and not llvm_wrong and want != run(d, i, 'llvm', False, '--dev'): want = run(d, i, 'llvm', False, '--dev'); llvm_wrong = 1
        if got != want and not (llvm_wrong and backend == 'llvm'):
            diff = [(a, b) for a, b in zip(want[1].split('\n'), got[1].split('\n')) if a != b][:3]
            raise SystemExit(f'program {i} of seed {SEED} differs ({backend}{", effects" if effects else ""}): status {want[0]} and {got[0]}, {diff} {got[2][:300]}\n{program(i, effects)}')
    return len(want[1].split('\n')), llvm_wrong

def main():
    print(f'backends: {N} programs, seed {SEED}', flush=True)
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(max(1, os.cpu_count() // 2)) as pool:
        try: res = list(pool.map(lambda i: one(d, i), range(N)))
        except BaseException: pool.shutdown(cancel_futures=True); raise
    lines, wrong = (sum(c) for c in zip(*res))
    print(f'ok: {N} programs, {lines} lines, the same from all builds' + (f'; {wrong} wrong only with LLVM -O3' if wrong else ''))
if __name__ == '__main__': main()
