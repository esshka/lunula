#!/usr/bin/env python3
"""Verifier fuzzer: random programs, built with --paranoid.

A paranoid build keeps the checks the verifier claims are unnecessary. If one
of those ever fires, the verifier is unsound. Programs may trap at checks that
were NOT proved; that is expected. Every second program is built with
--checked-arith, so that its proofs about overflow are tested too. Usage: python3 tests/fuzz.py [count] [seed]
"""
import os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 30)
BIG = [9223372036854775807, -9223372036854775808, 4611686018427387904, 1 << 40, -(1 << 40), 1000000]

class G:
    def __init__(s, r, arith=False): s.arith = arith; s.r = r; s.n = 0; s.depth = 0; s.ro = set(); s.ps = []; s.mp = set(); s.mv = set(); s.drops = r.random() < .2; s.q = random.Random(r.getstate()[1][0]); s.zs = 0  # q: for `second`, so that the rest of a program stays what it was
    def name(s): s.n += 1; return f'v{s.n}'
    def lit(s): return str(s.r.choice(BIG) if s.r.random() < .06 else s.r.randint(-4, 12))
    def ex(s, iv, vs, d=0):
        r = s.r; k = r.random()
        if d > 2 or k < .4: return r.choice(iv) if iv and r.random() < .75 else s.lit()
        a, b = s.ex(iv, vs, d + 1), s.ex(iv, vs, d + 1)
        if k < .75: return f'({r.choice(["+", "+", "-", "-", "*"])} {a} {b})'
        if k < .80: return f'(% {a} {r.randint(1, 9)})'
        if k < .84: return f'(/ {a} {r.randint(1, 5)})'
        if k < .88: return f'(bit-and {a} {r.randint(0, 15)})'
        if k < .90: return f'(>> {a} {r.randint(0, 3)})'
        if k < .95 and vs: return f'(.len {r.choice(vs)})'
        return f'(if {s.co(iv, vs, d + 1)} {a} {b})'
    def co(s, iv, vs, d=0):
        r = s.r; k = r.random()
        if d < 2 and k < .22: return f'({r.choice(["and", "or"])} {s.co(iv, vs, d + 1)} {s.co(iv, vs, d + 1)})'
        if d < 2 and k < .28: return f'(not {s.co(iv, vs, d + 1)})'
        b = f'(.len {r.choice(vs)})' if vs and r.random() < .4 else s.ex(iv, vs, 2 if r.random() < .7 else 1)
        return f'({r.choice(["<", "<", "<=", ">", ">=", "=", "!="])} {s.ex(iv, vs, 2)} {b})'
    def block(s, iv, vs, n):
        iv, vs, out = list(iv), list(vs), []
        s.depth += 1
        for _ in range(n): out += [s.second(iv)] * (s.q.random() < .06) + [s.ahead(iv, vs)] * (s.q.random() < .08) + [s.stmt(iv, vs)]
        s.depth -= 1
        return ' '.join(out)
    def near(s, iv, vs):
        """an access that is almost, or exactly, justified by what precedes it"""
        r = s.r; v = r.choice(vs); w = v if r.random() < .8 else r.choice(vs); i = r.choice(iv)
        off = r.choice(['', '', '', '+1', '-1', '+2'])
        ix = i if not off else f'(+ {i} {off.lstrip("+")})'
        mid = (s.sneaky(iv, vs) if r.random() < .4 else s.block(iv, vs, 1)) if r.random() < .5 else ''
        use = r.choice([f'(+= acc (at {w} {ix}))', f'(set! (at {w} {ix}) acc)'])
        use = use + (' ' + use if r.random() < .3 else '')
        hi = r.choice([f'(< {i} (.len {v}))', f'(< {ix} (.len {v}))', f'(<= {i} (.len {v}))', f'(< (+ {i} 1) (.len {v}))'])
        lo = r.choice([f'(>= {i} 0)', f'(> {i} 0)', f'(>= {ix} 0)'])
        k = r.random()
        if k < .35: return f'(when (and {lo} {hi}) {mid} {use})'
        if k < .5: return f'(unless (or (< {i} 0) (>= {i} (.len {v}))) {mid} {use})'
        n = s.name(); ixn = r.choice([n, n, n, f'(- {n} 1)', f'(+ {n} 1)'])
        body = r.choice([f'(+= acc (at {w} {ixn}))', f'(when (> {n} 0) {mid} (+= acc (at {w} (- {n} 1))))', f'(when (< (+ {n} 1) (.len {v})) {mid} (+= acc (at {w} (+ {n} 1))))'])
        if k < .75: s.ro.add(n); return f'(for [{n} {r.choice(["0", "0", "1", i])} (.len {v})] (tick) {s.block(iv + [n], vs, 1) if r.random() < .5 else ""} {body})'
        step = r.choice([f'(+= {n} 1)', f'(+= {n} 1)', f'(+= {n} 2)', f'(+= {n} {i})', f'(set! {n} (* {n} 2))'])
        if k < .92: return f'(do (var {n} {r.choice(["0", "0", "1", i])}) (while (< {n} (.len {v})) (tick) {body} {s.block(iv + [n], vs, 1) if r.random() < .4 else ""} {step}))'
        lo2, h2 = s.name(), s.name()
        return f'(do (var {lo2} 0) (var {h2} (.len {v})) (while (< {lo2} {h2}) (tick) (def {n} (+ {lo2} (/ (- {h2} {lo2}) 2))) {mid} (if (< (at {w} {n}) {i}) (set! {lo2} (+ {n} 1)) (set! {h2} {n}))))'
    def sneaky(s, iv, vs):
        """reach a vector by another route: enum payload, struct field, nested vector, closure, global"""
        r = s.r; v = r.choice(vs); n = s.name(); w = s.name(); c = r.random()
        if r.random() < .15: return r.choice([f'(+= acc (via wipe-fn {v}))', f'(let [{n} (fn [x (Vec i64)] -> i64 (.push x 1) (shrink x 1) 0)] (+= acc ({n} {v})))'])
        act = lambda x: r.choice([f'(.clear {x})', f'(.push {x} 1)', f'(shrink {x} {s.ex(iv, vs, 1)})'])
        if c < .3: return f'(match (Some {v}) ((Some {w}) {act(w)}) (None (do)))'
        if c < .3: return f'(wipe-opt (Some {v}))'
        if c < .4: return r.choice([f'(wipe-opt (.get (weak {v})))', f'(wipe-weak (weak {v}))'])
        if c < .55: return f'(let [{n} (Box {v})] {act(f"(.v {n})")})'
        if c < .65: return f'(wipe-box (Box {v}))'
        if c < .8: return f'(let [{n} [{v}]] {act(f"(at {n} 0)")})'
        if c < .9: return f'(let [{n} (fn [x i64] -> i64 {act(v)} x)] (+= acc ({n} 1)))'
        if r.random() < .5: return f'(set! gv {v})'
        return r.choice(['(wipe-global)', act('gv')])
    def struct(s, p, iv, vs):
        """from here on, the fields of p are used like locals"""
        s.ps.append(p); iv += [f'{p}.n', f'{p}.n', f'{p}.m', f'{p}.in.k']; vs += [f'{p}.v', f'{p}.in.w']
    def fields(s, iv, vs):
        """change what a field means or holds: directly, by another name, in a call, in a closure, in a drop, in the middle of an expression"""
        r = s.r; ps = [p for p in s.ps if f'{p}.n' in iv]; p = r.choice(ps); q = r.choice(ps); n = s.name(); e = s.ex(iv, vs, 1); v = r.choice(vs)
        c = r.random()
        if c < .38:
            made = r.choice([q, q, f'(make-p {e})', f'(P :n {e} :m {s.ex(iv, vs, 1)} :v {v} :in {r.choice([f"{q}.in", f"(Q :k {s.lit()} :w {r.choice(vs)})"])})'])
            s.struct(n, iv, vs)
            if r.random() < .3: s.mp.add(n)
            return f'({"var" if n in s.mp else "def"} {n} {made})'
        act = r.choice([f'(set! {p}.n {e})', f'(set! {p}.v {v})', f'(set! {p}.in {q}.in)', f'(set! {p}.in (Q :k {e} :w {v}))', f'(bump {p} {e})', f'(steal {p} {q})',
                        f'(fit {p})', f'(+= acc (count {p}))', f'(.push {p}.v 1)', f'(set! gp {p})', f'(set! gp.n {e})', '(bump gp 1)',
                        f'(let [{n} (fn [x i64] -> i64 (set! {p}.n x) x)] (+= acc ({n} {e})))', f'(+= acc (via-p count {p}))',
                        f'(match (Some {p}) ((Some {n}) (set! {n}.n {e})) (None (do)))'] + ([f'(set! {p} {q})'] * 3 if p in s.mp else []) + (['(let [d (Dropper 1)] (+= acc d.x))'] * 2 if s.drops else []))
        if c < .72: return act
        w = r.choice(vs); i = r.choice(iv); size = r.choice([f'(.len {w})', f'{p}.n'])
        guard = f'(and (>= {i} 0) (< {i} {size})' + (f' (<= {p}.n (.len {w}))' if size == f'{p}.n' else '') + ')'
        inner = f'(do {act} {i})'  # a contract on fields cannot be proved next to a drop that changes them
        return f'(when {guard} ' + r.choice([f'(+= acc (at {w} {inner}))', f'(set! (at {w} {i}) {inner})', f'(+= acc (at {w} {i}))', f'(.push {w} {inner}) (+= acc (at {w} {i}))',
                                             f'(+= acc (get-n {p} {i}))' if size == f'{p}.n' and w == f'{p}.v' and not s.drops else f'(+= acc (at {w} {i}))']) + ')'
    def probe(s, iv, vs):
        """a test, then a change by another way, then the use that the test proved before the change"""
        r = s.r; ps = [p for p in s.ps if f'{p}.n' in iv]; p = r.choice(ps); q = r.choice(ps + [p, p]); n = s.name(); d = s.name(); w = r.choice(vs)
        own = s.name() if r.random() < .5 else ''  # a vector with one name, which no call can change
        w = own or w
        big = r.choice(['50', '50', '9', '-1', f'(+ {q}.n 40)']); new = r.choice([f'(P :n {big} :m 1 :v [1] :in (Q :k {big} :w [1]))', f'(any-p {big})'])
        drop = f'(set! gp {q}) (let [{d} (Dropper {r.choice([50, 0])})] (+= acc {d}.x))' if s.drops else '(do)'
        way = r.choice([f'(set! {q}.n {big})', f'(bump {q} {big})', f'(set! {n} {q})', f'(set! {n} {new})', f'(set! {n}.in (.in {new}))', f'(set! {q}.in.k {big})', f'(set! {q}.v [1])', f'(steal {q} {new})',
                        f'(.clear {q}.v)', drop, drop, f'(set! gp {q}) (bump gp {big})', f'(let [{d} (fn [x i64] -> i64 (set! {q}.n x) (set! {q}.v [1]) x)] (+= acc ({d} {big})))',
                        f'(+= acc (via-p far {q}))', f'(match (Some {q}) ((Some {d}) (set! {d}.n {big}) (.clear {d}.v)) (None (do)))'])
        x = r.choice([f'{n}.n', f'{n}.n', f'{n}.in.k']); k = r.randint(0, 2)
        test, use = r.choice([(f'(and (>= {x} 0) (< {x} (.len {w})))', f'(at {w} {x})'), (f'(> (.len {n}.v) {k})', f'(at {n}.v {k})')])
        put = r.choice([f'{way} (+= acc {use})', f'(+= acc {use[:-1].rsplit(" ", 1)[0]} (do {way} {use[:-1].rsplit(" ", 1)[1]})))', f'(+= acc (+ {use} (do {way} {use})))'])
        return f'(do {f"(def {own} [1 2 3 4 5]) " if own else ""}(var {n} {p}) (when {test} {put}))'
    def vecs(s, iv, vs):
        """a variable that holds a vector can hold another one later"""
        r = s.r; ms = [v for v in vs if v in s.mv]; n = s.name()
        if r.random() < .3:
            v = r.choice(vs); i = r.choice(iv); act = f'(do (set! {n} {v}) {i})'
            return f'(do (var {n} [1]) (when (and (>= {i} 0) (< {i} (.len {v}))) ' + r.choice([f'(+= acc (at {n} {act}))', f'(set! (at {n} {i}) {act})', f'(.push {n} {act}) (+= acc (at {n} (.len {v})))']) + '))'
        if not ms or r.random() < .4: v = r.choice(vs); vs.append(n); s.mv.add(n); return f'(var {n} {v})'
        w = r.choice(ms); v = r.choice(vs); i = r.choice(iv)
        if r.random() < .4: return f'(set! {w} {v})'
        return f'(when (and (>= {i} 0) (< {i} (.len {v}))) (+= acc (at {w} (do (set! {w} {v}) {i}))))'
    def second(s, iv):
        """a container gets a second name from `set!`, in a call or in an expression; one name changes what the other one proved"""
        q = s.q; z = s.zs = s.zs + 1; n, w, t = f'z{z}', f'w{z}', f't{z}'; by = q.random() < .25; b = '-b' * by; i = q.choice(iv)
        new = lambda: f'(bytes {q.randint(0, 4)})' if by else f'[{" ".join("1234"[:q.randint(1, 4)])}]'
        co = lambda: f'({q.choice("<>")} {i} {q.randint(-1, 4)})'
        give = q.choice([w, w, w, f'(same{b} {w})', f'(gone{b} {w})', f'(if {co()} {w} {new()})', f'(do (.push {w} 1) {w})', f'(do (def {t} {w}) {t})', f'(at [{w}] 0)', new(), f'(do (def {t} {new()}) (.push {t} 1) {t})'])
        put = q.choice([f'(set! {n} {give})'] * 3 + [f'(when {co()} (set! {n} {give}))', f'(match (Some {w}) ((Some {t}) (set! {n} {t})) (None (do)))'] + [f'(set! gv {w}) (set! {n} gv)'] * (not by))
        own = q.random() < .25  # the second name ends inside of the change
        x, y = (w, w) if own else q.choice([(n, w), (w, n)])
        end = lambda c: q.choice([f'(.clear {c})', f'(.push {c} 1)', f'(wipe{b} {c})'])
        ways = [f'(wipe-def{b} {y})', f'(wipe-set{b} {y})', f'(wipe-if{b} {y})', f'(wipe-kept{b} {y})', *[f'(wipe-take{b} {y})', end(f'(gone{b} {y})')] * 2, end(f'(same{b} {y})'), end(f'(if {co()} {y} {new()})'), end(f'(do (def {t} {y}) {t})'), f'(let [{t} (fn [] (.clear {y}))] ({t}))']
        way = q.choice(ways if own else ways + [end(y), f'(.clear {y})' if by else f'(when (> (.len {y}) 0) (+= acc (.pop {y})))'] * 3)
        k = q.randint(0, 2)
        test = lambda x: q.choice([(f'(and (>= {i} 0) (< {i} (.len {x})))', f'(+= acc (at {x} {i}))'), (f'(> (.len {x}) {k})', f'(+= acc (at {x} {k}))')])
        use = lambda x: '(when {} {way} {})'.format(*test(x), way=way)
        body = q.choice([f'{put} {use(x)}'] * 3 + [f'(for [{t}i 0 2] (tick) {use(x)} {put})'] + [f'{put} (let [{t}n (take {n})] {use(f"{t}n")})'] * (x == n))
        return f'(do (var {n} {new()}) (def {w} {new()}) {body})'
    def ahead(s, iv, vs):
        """a test of i + c, then an access near i; i can be so near to an end of i64 that the sum wraps"""
        q = s.q; z = s.zs = s.zs + 1; i, n, w = f'i{z}', f'n{z}', f'c{z}'
        new = q.choice(vs) if vs and q.random() < .5 else q.choice([f'[{" ".join("12345678"[:q.randint(1, 8)])}]', f'(bytes {q.randint(0, 9)})', f'(str "{"abcdefgh"[:q.randint(0, 8)]}" {q.randint(0, 9)})'])
        c = q.choice([1, 1, 2, 2, 3, 4, 8, -1, -2, -4]); add = lambda k: f'(+ {i} {k})' if k else i
        far = q.random() < .4; end = lambda: f'(big {2**63 - 1 - q.randint(0, abs(c)) if (c > 0) == (q.random() < .9) else -2**63 + q.randint(0, abs(c))})'
        size = q.choice([n, f'(.len {w})', f'(.len {w})'])
        test = q.choice([f'(< {add(c)} {size})'] * 3 + [f'(<= {add(c)} {size})'] * 2 + [f'(> {size} {add(c)})']) if c > 0 else q.choice([f'(>= {add(c)} 0)', f'(> {add(c)} 0)', f'(< 0 {add(c)})'])
        more = [f'(>= {i} 0)', f'(< {i} {size})', f'(<= {i} {size})', f'(> {i} {-c})', f'(< {add(-c)} {size})'] + [f'(<= {i} {x})' for x in iv[:2] + [f'm{z}'] * 2]
        tests = [test] + [more[0] if c > 0 else q.choice(more[1:3])] * far + q.sample(more, q.choice([0, 0, 1, 1, 2])); q.shuffle(tests)
        k = lambda: q.choice([0, c, c, c - 1 if c > 0 else c + 1, q.randint(min(c, 0), max(c, 0))])
        use = lambda: f'(+= acc (at {w} {add(k())}))'
        vec = new in vs or new[0] == '['
        mid = q.choice([''] * 8 + [f'(+= {i} 1)', f'(-= {i} 1)'] + ([f'(.push {w} 1)', f'(.clear {w})', f'(shrink {w} {q.randint(0, 4)})', f'(when (> (.len {w}) 0) (+= acc (.pop {w})))', f'(do (def d{z} {w}) (.clear d{z}))'] if vec else []))
        step = q.choice([c, c, 1, 2, -1, f'(big {2**63 - 1 - q.randint(0, 9)})', q.choice(iv)])
        start = end() if far else q.choice(['0', '0', '0', '1', q.choice(iv), f'(.len {w})', f'(- (.len {w}) {q.randint(1, 4)})'])
        body = f'{mid} {use()} {use()}' if q.random() < .7 else f'{use()} {mid} {use()}'
        return f'(do (def {w} {new}) (def {n} (.len {w})) (def m{z} {end()}) (var {i} {start}) ' + (f'(when (and {" ".join(tests)}) {body}))' if q.random() < .5 else f'(while (and {" ".join(tests)}) (tick) {body} (+= {i} {step})))')
    def edge(s, iv, vs):
        """numbers near the limits of i64, tests that say something about them, then operations that can overflow"""
        r = s.r; n, m = s.name(), s.name()
        val = lambda: r.choice([r.choice(iv), f'(big {max(-2**63, min(2**63 - 1, r.choice([2**63 - 1, -2**63, 2**62, -2**62, 2**31, 3037000500, 0]) + r.randint(-3, 3)))})'])
        k = lambda: str(r.choice([1, 1, 2, 3, -1, -2, 8, 1000000007, 10**15, -10**15, 2**62]))
        size = f'(.len {r.choice(vs)})' if vs else '4'
        test = lambda: r.choice([f'({r.choice(["<", "<=", ">", ">=", "=", "!="])} {n} {r.choice([m, m, "0", size, k()])})', f'({r.choice(["<", ">="])} {m} {r.choice(["0", size, k()])})', f'(<= {m} {n})', f'(< (- 0 {m}) {n})', f'(> {n} (- 0 {m}))'])
        op = lambda: r.choice([f'(+ {n} {k()})', f'(- {n} {k()})', f'(- {k()} {n})', f'(* {n} {k()})', f'(+ {n} {m})', f'(- {n} {m})', f'(- {m} {n})', f'(* {n} {m})', f'(- {n})', f'(+ (- {n} {k()}) {k()})', f'(* {size} 8)', f'(+ {size} {n})'])
        use = lambda: f'(set! acc (bit-and {op()} 255))'
        guard = f'(and {" ".join(test() for _ in range(r.randint(1, 3)))})'
        body = r.choice([f'(when {guard} {use()} {use()})', f'(when {guard} {use()} {r.choice([f"(+= {n} {k()})", f"(-= {n} {k()})", f"(set! {n} (- 0 {m}))"])} {use()})', f'(while {guard} (tick) (+= {n} {k()}) (-= {m} {k()}) {use()})', f'(unless {guard} {use()})'])
        return f'(do (var {n} {val()}) (var {m} {val()}) {body})'
    def stmt(s, iv, vs):
        if s.arith and s.r.random() < .3: return s.edge(iv, vs)
        if s.ps and vs and s.r.random() < .30: return s.probe(iv, vs) if s.r.random() < .35 else s.fields(iv, vs)
        if vs and s.r.random() < .05: return s.vecs(iv, vs)
        if vs and s.r.random() < .12: return s.sneaky(iv, vs)
        r = s.r; k = r.random(); mut = [v for v in iv if v not in s.ro]
        deep = s.depth > 3
        if k < .14: n = s.name(); e = s.ex(iv, vs); iv.append(n); return f'(var {n} {e})'
        if k < .18: n = s.name(); e = s.ex(iv, vs); iv.append(n); s.ro.add(n); return f'(def {n} {e})'
        if k < .36 and mut: return f'(set! {r.choice(mut)} {s.ex(iv, vs)})'
        if k < .37 and vs: v = r.choice(vs); return f'(+= acc (at {v} {s.ex(iv, vs, 1)}))'
        if k < .56 and vs and not deep: return s.near(iv, vs)
        if k < .62 and vs: return f'(.push {r.choice(vs)} {s.ex(iv, vs, 1)})'
        if k < .64 and vs: return f'(.clear {r.choice(vs)})'
        if k < .66 and vs: return f'(when (> (.len {vs[-1]}) {s.r.randint(0, 2)}) (.pop {vs[-1]}) (do))'
        if k < .68 and vs: n = s.name(); e = r.choice(vs); vs.append(n); return f'(def {n} {e})'
        if k < .70 and vs: return f'(shrink {r.choice(vs)} {s.ex(iv, vs, 1)})'
        if k < .72: n = s.name(); vs.append(n); return f'(def {n} [{" ".join(s.lit() for _ in range(r.randint(1, 5)))}])'
        if k < .74: n = s.name(); a, b = s.ex(iv, vs, 1), s.ex(iv, vs, 1); iv.append(n); return f'(var {n} (pick {a} {b}))'
        if k < .77: return f'(when (!= {iv[-1]} 0) (+= acc (/ 100 {iv[-1]})))'
        if deep: return '(do)'
        if k < .88: return f'(if {s.co(iv, vs)} (do {s.block(iv, vs, r.randint(1, 3))}) (do {s.block(iv, vs, r.randint(0, 2))}))'
        if k < .94:
            n = s.name(); lo, hi = s.ex(iv, vs, 2), (f'(.len {r.choice(vs)})' if vs and r.random() < .6 else s.ex(iv, vs, 2))
            s.ro.add(n); return f'(for [{n} {lo} {hi}] (tick) {s.block(iv + [n], vs, r.randint(1, 3))}{r.choice(["", "", " (when " + s.co(iv + [n], vs) + " (break))", " (when " + s.co(iv + [n], vs) + " (continue)) (inc! acc)"])})'
        return f'(while {s.co(iv, vs)} (tick) {s.block(iv, vs, r.randint(1, 4))})'

PRE = '''(var fuel 3000)
(defn big [x i64] -> i64 x)
(defn tick [] (-= fuel 1) (when (< fuel 0) (sys/exit 0)))
(defn shrink [v (Vec i64), n i64] (when (and (>= n 0) (< n (.len v))) (.truncate v n)))
(defstruct Box [v (Vec i64)])
(var gv (new (Vec i64)))
(defn wipe-opt [o (Option (Vec i64))] (match o ((Some w) (.clear w)) (None (do))))
(defn wipe-weak [w (Weak (Vec i64))] (match (.get w) ((Some x) (.clear x)) (None (do))))
(defn wipe-box [b Box] (.clear b.v))
(defn wipe-fn [x (Vec i64)] -> i64 (.clear x) 0)
(defstruct Q [k i64, w (Vec i64)])
(defstruct P [n i64, m i64, v (Vec i64), in Q])
(defstruct Dropper [x i64])
(var gp (make-p 3))
(impl Dropper (defn drop [self] (set! gp.n (+ gp.n self.x)) (set! gp.v [1])))
(defn make-p [n i64] -> P :ensures (and (<= result.n (.len result.v)) (>= result.n 0) (= result.m n) (= result.in.k 2))
  (def v (new (Vec i64))) (var i 0) (while (and (< i n) (< i 9)) (.push v i) (inc! i)) (P :n i :m n :v v :in (Q :k 2 :w [7 8 9])))
(defn bump [p P, x i64] :ensures (= p.n x) (set! p.n x))
(defn fit [p P] :ensures (<= p.n (.len p.v)) (when (> p.n (.len p.v)) (set! p.n (.len p.v))))
(defn steal [p P, q P] (set! p.v q.v) (set! p.in (Q :k q.n :w q.in.w)))
(defn count [p P] -> i64 :ensures (= result p.m) (inc! p.m) p.m)
(defn any-p [n i64] -> P (P :n n :m 1 :v [1] :in (Q :k n :w [1])))
(defn far [p P] -> i64 (set! p.n 50) (set! p.v [1]) 1)
(defn get-n [p P, i i64] -> i64 :requires (and (>= i 0) (< i p.n) (<= p.n (.len p.v))) (at p.v i))
(defn via-p [g (fn [P] i64), p P] -> i64 (g p))
(defn via [g (fn [(Vec i64)] i64), x (Vec i64)] -> i64 (g x))
(defn wipe-global [] (.clear gv))
(defn pick [a i64, b i64] -> i64 :ensures (and (<= result a) (<= result b)) (if (< a b) a b))
'''
PRE += ''.join(f'''(defn same{b} [x {t}] -> {t} x)
(defn gone{b} [x {t}] -> {t} (def y x) (take y))
(defn wipe{b} [x {t}] (.clear x))
(defn wipe-take{b} [x {t}] (def y x) (set! kept{b} (take y)) (.clear kept{b}))
(defn wipe-def{b} [x {t}] (def y x) (.clear y))
(defn wipe-set{b} [x {t}] (var y {new}) (set! y x) (wipe{b} y))
(defn wipe-if{b} [x {t}] (.clear (if (> (.len x) 0) (same{b} x) {new})))
(var kept{b} {new})
(defn wipe-kept{b} [x {t}] (set! kept{b} (do (def y x) y)) (.clear kept{b}))
''' for b, t, new in [('', '(Vec i64)', '[1]'), ('-b', 'Bytes', '(new Bytes)')]) + '(defn bytes [n i64] -> Bytes (def b (new Bytes)) (for [i 0 n] (.push b i)) b)\n'
def source(r, arith=False):
    g = G(r, arith)
    two = r.random() < .3; ps = r.random() < .6; many = ps and r.random() < .15
    g.ro |= {'a', 'b'}; iv, vs = ['a', 'b'], ['v'] + (['w'] if two else [])
    if ps: g.struct('p', iv, vs); g.struct('q', iv, vs)
    body = ''.join(f'(var x{i} {g.ex(iv, vs, 1)}) ' for i in range(50)) if many else ''  # more than the prover follows at once
    if many: iv += [f'x{i}' for i in range(50)]
    if g.q.random() < .5: body += g.ahead(iv, vs) + ' '
    body += g.block(iv, vs, r.randint(3, 9))
    same = r.random() < .5
    call = '(def v [1 2 3 4 5]) (def p (P :n 3 :m 4 :v v :in (Q :k 1 :w [1 2 3 4]))) ' + f'(println (f {g.lit()} {g.lit()} v{" v" if two else ""}{(" p p" if same else " p (make-p 4)") if ps else ""}))'
    src = PRE + f'(defn f [a i64, b i64, v (Vec i64){", w (Vec i64)" if two else ""}{", p P, q P" if ps else ""}] -> i64 (var acc 0) {body} acc)\n(defn main [] {call})\n'
    return src

def one(d, i):
    """build and run program i; returns checks proved, checks in total, stopped at an unproved check"""
    src = source(random.Random(SEED * 1000003 + i), i % 2 == 1)
    b = f'{d}/p{i}'; p = b + '.lun'; open(p, 'w').write(src)
    opt = ['--checked-arith'] if i % 2 else []
    v = subprocess.run(['bin/lunula', 'verify', *opt, p], capture_output=True, text=True)
    if v.returncode: sys.exit(f'did not compile: {v.stderr[:400]} {src}')
    x = [sum(map(int, c)) for c in zip(*re.findall(r'(?:bounds|overflow)_elided=(\d+)/(\d+)', v.stdout))]
    c = subprocess.run(['bin/lunula', 'build', p, *opt, '--paranoid', '--dev', '-o', b], capture_output=True, text=True)
    if c.returncode: sys.exit(f'build failed: {c.stderr[:400]} {src}')
    q = subprocess.run([b], capture_output=True, text=True, timeout=20)
    if 'VERIFIER BUG' in q.stderr: sys.exit(f'UNSOUND:\n{q.stderr}\n{src}')
    if q.returncode < 0: sys.exit(f'crashed with signal {-q.returncode}\n{src}')
    os.remove(b); os.remove(p)
    return x[0], x[1], q.returncode != 0

def main():
    print(f'fuzz: {N} programs, seed {SEED}', flush=True)
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(max(1, os.cpu_count() // 2)) as pool:
        try: res = list(pool.map(lambda i: one(d, i), range(N)))
        except BaseException: pool.shutdown(cancel_futures=True); raise
    proved, total, trapped = (sum(c) for c in zip(*res))
    print(f'ok: {N} programs, {proved}/{total} checks proved, {trapped} stopped at an unproved check, 0 verifier bugs')
if __name__ == '__main__': main()
