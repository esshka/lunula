#!/usr/bin/env python3
"""Random programs in which one object has several names: it is changed through one name and read through another.

The optimizer keeps fields in registers and may forget a second name: one that was read from a new object, that
came back from a function, or that another function stored. Other loops change a field and then stop, with a message
or a handler that reads it. LLVM without optimization is the reference.
Our build uses LUNULA_HEAP=check, so it also finds wrong counts of owners. Usage: python3 tests/names.py [count] [seed]
"""
import os, random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from calls import no_calls
N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 30)
PAD = ' '.join(f'(+= acc (* (bit-xor k {i}) (+ acc {i * 3 + 1})))' for i in range(12))        # too large to be copied into a caller
T = {'I': 'Item', 'B': 'Box', 'O': 'Outer', 'V': '(Vec Item)', 'W': '(Vec Box)', 'E': 'Maybe'}

def helpers():
    out = []
    for big in ('', '-big'):
        def fn(name, ps, ret, body): out.append(f'(defn {name}{big} [{ps}{", k i64" if big else ""}] {ret} ' + (f'(var acc 1) {PAD} (when (= acc 77) (println acc)) ' if big else '') + body + ')')
        fn('spill', 'b Box', '', '(.push g-V b.item)')
        fn('keep', 'x Item', '', '(set! g-I x)')
        fn('get', 'b Box', '-> Item', 'b.item')
        fn('deep', 'o Outer', '-> Item', 'o.box.item')
        fn('same', 'x Item', '-> Item', 'x')
        fn('box-of', 'o Outer', '-> Box', 'o.box')
        fn('same-box', 'b Box', '-> Box', 'b')
        fn('stir', 'b Box', '', '(set! b.k (+ b.k 1))')
        fn('stir-o', 'o Outer', '', '(set! o.box.k (+ o.box.k 1))')
        fn('stir-v', 'v (Vec Item)', '', '(.push v (Item 3))')
        fn('wrap', 'b Box', '-> Outer', '(Outer (Box b.item 3))')
        fn('box', 'x Item', '-> Box', '(Box x 1)')
        fn('move', 'to Box, from Box', '', '(set! to.item from.item)')
        fn('put', 'v (Vec Item), b Box', '', '(.push v b.item)')
        fn('first', 'v (Vec Item), d Item', '-> Item', '(if (> v.len 0) (at v 0) d)')
        fn('may', 'c bool, x Item', '-> Maybe', '(if c (Has x) No)')
        fn('add', 'x Item, d i64', '', '(+= x.n d)')
        fn('read', 'b Box', '-> i64', '(+ b.item.n b.k)')
        fn('bump', '', '', '(+= g-I.n 1) (+= g-B.item.n 2) (each [x g-V] (+= x.n 3))')
    return '\n'.join(out)
PRELUDE = '''
(defstruct Item [n i64]) (defstruct Box [item Item, k i64]) (defstruct Outer [box Box]) (defenum Maybe (Has Item) No)
(var g-I (Item 100)) (var g-B (Box (Item 200) 5)) (var g-V [(Item 300)])
''' + helpers()

class G:
    def __init__(s, r): s.r = r; s.n = 0
    def name(s): s.n += 1; return f'x{s.n}'
    def call(s, f, *a): big = s.r.random() < .6; return f'({f}{"-big" if big else ""} {" ".join(a)}{" (+ k " + str(s.r.randint(0, 9)) + ")" if big else ""})'
    def any(s, t, env): c = [v for v, u in env if u == t]; return s.r.choice(c) if c else None
    def e(s, t, env, d=0):
        r = s.r; v = s.any(t, env)
        if v and r.random() < .45: return v
        def E(u): return s.e(u, env, d + 1)
        c = []
        if d < 3:
            b, o, w, m = s.any('B', env), s.any('O', env), s.any('V', env), s.any('I', env)
            if t == 'I':
                if b: c += [f'{b}.item', f'{b}.item', s.call('get', b)]
                if o: c += [f'{o}.box.item', s.call('deep', o)]
                if w: c += [s.call('first', w, E('I'))]
                if m: c += [s.call('same', m), f'(if (> k {r.randint(0, 9)}) {m} {E("I")})']
                c += ['g-I'] if r.random() < .3 else []
            if t == 'B': c += [f'(Box {E("I")} 2)', f'(Box {E("I")} 4)', s.call('box', E('I'))] + ([f'{o}.box'] if o else [])
            if t == 'O': c += [f'(Outer {E("B")})', s.call('wrap', E('B'))]
            if t == 'V': c += [f'[{E("I")} {E("I")}]', f'[{E("I")}]']
            if t == 'W': c += [f'[{E("B")}]']
            if t == 'E': c += [f'(Has {E("I")})', s.call('may', f'(> k {r.randint(0, 9)})', E('I'))]
        if c and r.random() < .8: return r.choice(c)
        return {'I': f'(Item {r.randint(1, 99)})', 'B': f'(Box (Item {r.randint(1, 99)}) 6)', 'O': f'(Outer (Box (Item {r.randint(1, 99)}) 7))', 'V': '(new (Vec Item))', 'W': '(new (Vec Box))', 'E': '(the Maybe No)'}[t]
    def item(s, env):                                                                   # a place with an Item
        r = s.r; c = [v for v, u in env if u == 'I'] * 2 + [f'{v}.item' for v, u in env if u == 'B'] + [f'{v}.box.item' for v, u in env if u == 'O'] + ['g-I']
        return r.choice(c)
    def st(s, env, d):
        r = s.r; k = r.random(); x = s.item(env)
        if r.random() < .15: return s.trap(env)
        if k < .3: t = r.choice('IIIBBOVVWE'); v = s.name(); e = s.e(t, env); env.append((v, t)); return f'(def {v} {e})'
        if k < .5: return f'(mix {x}.n)'
        if k < .62: return r.choice([f'(+= {x}.n {r.randint(1, 9)})', s.call('add', x, str(r.randint(1, 9)))])
        b, o, v, w, m = (s.any(t, env) for t in 'BOVWE')
        c = [s.call('keep', x), s.call('bump')]
        if b: c += [f'(set! {b}.item {s.e("I", env)})', s.call('spill', b), f'(mix {s.call("read", b)})', s.call('move', s.any('B', env), b), f'(set! g-B {b})']
        if o: c += [f'(set! {o}.box {s.e("B", env)})', f'(set! {o}.box.item {s.e("I", env)})', s.call('spill', f'{o}.box')]
        if v:
            c += [f'(.push {v} {s.e("I", env)})'] * 2 + [f'(when (> {v}.len 0) (+= (.n (at {v} 0)) {r.randint(1, 9)}))', f'(each [y {v}] (mix y.n))', f'(when (> {v}.len 1) (.swap {v} 0 1))', f'(when (> {v}.len 0) (set! (at {v} 0) {s.e("I", env)}))', f'(when (> {v}.len 1) (.pop {v}) (do))']
            if b: c += [s.call('put', v, b)]
        if w: c += [f'(.push {w} {s.e("B", env)})', f'(each [y {w}] (+= y.item.n 1) (mix y.item.n))', f'(when (> {w}.len 0) (mix (.n (.item (at {w} 0)))))']
        if m: y = s.name(); c += [f'(match {m} ((Has {y}) {s.body(env + [(y, "I")], 2, d + 1)}) (No (mix 1)))'] * 2
        if d < 2: c += [f'(for [{s.name()} 0 {r.randint(1, 3)}] {s.body(env, 3, d + 1)})', f'(if (> k {r.randint(0, 9)}) (do {s.body(env, 2, d + 1)}) (do {s.body(env, 2, d + 1)}))']
        return r.choice(c)
    def trap(s, env):
        """Hide a new object in another one, get a second name for it, let one of them go, then read, change and read again."""
        r = s.r; x, c, y, z = (s.name() for _ in range(4)); out = [f'(def {x} (Item {r.randint(1, 99)}))']
        kind = r.choice(['box', 'outer', 'vec', 'grown', 'swapped', 'enum', 'weak'])
        if kind == 'box': out.append(f'(def {c} (Box {x} 1))'); second = [f'{c}.item', f'{c}.item', s.call('get', c), f'(.item {s.call("same-box", c)})', f'(.item (if (> k {r.randint(0, 9)}) {c} (Box {x} 9)))']; stir = 'stir'; go = [s.call('spill', c), f'(def {z} {s.call("wrap", c)})', f'(def {z} (Box (Item 7) 1)) {s.call("move", z, c)}']
        elif kind == 'outer': out.append(f'(def {c} (Outer (Box {x} 1)))'); second = [f'{c}.box.item', f'{c}.box.item', s.call('deep', c), f'(.item {s.call("box-of", c)})', f'(.item (.box (if (> k {r.randint(0, 9)}) {c} (Outer (Box {x} 9)))))']; stir = 'stir-o'; go = [s.call('spill', f'{c}.box'), f'(def {z} {s.call("wrap", f"{c}.box")})']
        elif kind == 'weak': out.append(f'(def {c} (weak {x}))'); second = [f'(match (.get {c}) ((Some q) q) (None (Item 1)))']; go = []; stir = ''
        elif kind == 'enum': out.append(f'(def {c} (Has {x}))'); second = [f'(match {c} ((Has q) q) (No (Item 1)))']; go = []; stir = ''
        else:
            out.append(f'(def {c} [{x}{" (Item 8)" if kind == "swapped" else ""}])')
            if kind == 'grown': out.append(f'(for [i 0 {r.randint(1, 20)}] (.push {c} (Item i)))')
            if kind == 'swapped': out.append(r.choice([f'(.swap {c} 0 1)', f'(.reverse {c})', f'(.insert {c} 0 (Item 9))']))
            stir = 'stir-v'; at = 1 if kind == 'swapped' else 0; second = [f'(at {c} {at})'] * 2 + ([s.call('first', c, '(Item 2)')] if at == 0 else []); go = [f'(def {z} (new (Vec Item))) (.push {z} (at {c} {at}))', f'(.push g-V (at {c} {at}))']
        if stir and r.random() < .6: out.append(s.call(stir, c))                        # then the optimizer does not know what c holds
        out.append(f'(def {y} {r.choice(second)})')
        go += [f'(.push g-V {y})', s.call('keep', y), f'(def {z} {s.call("box", y)})', f'(def {z} (Box {y} 1))', f'(def {z} [{y}])']
        g = r.choice(go); out.append(g)
        other = {'wrap': f'{z}.box.item', 'move': f'{z}.item', 'box': f'{z}.item', 'Box': f'{z}.item'}.get(next((w for w in ('wrap', 'move', 'box', 'Box') if '(' + w in g and z in g), ''), f'(at {z} (- (.len {z}) 1))' if f'(def {z}' in g else y)
        change = [f'(+= (.n {o}) {r.randint(1, 9)})' for o in (other, y)] + [s.call('add', other, '4'), s.call('add', y, '2'), s.call('bump')]
        out += [f'(mix {x}.n)', r.choice(change), f'(mix {x}.n)', r.choice(change), f'(mix {r.choice([x, y])}.n)']
        return '(do ' + ' '.join(out) + ')'
    def body(s, env, n, d): env = list(env); return ' '.join(s.st(env, d) for _ in range(n))
    def program(s):
        fns = []
        for i in range(10): fns.append(f'(defn f{i} [k i64] -> i64 (set! sum {i}) {s.body([], s.r.randint(6, 16), 0)} (mix g-I.n) sum)')
        runs = ' '.join(f'(println "f{i} " (f{i} 0) " " (f{i} 5) " " (f{i} 9))' for i in range(10))
        return PRELUDE + '(var sum 0) (defn mix [x i64] (set! sum (bit-and (+ (* sum 31) x) 1152921504606846975)))\n' + '\n'.join(fns) + f'\n(defn main [] {runs})\n'

TALLY = '''(use std/effect [defeffect handle resume])
(defeffect Halt (halt [m str] -> never)) (defeffect Ask (ask [x i64] -> i64))
(defstruct Tally [a i64, b i64, c i64, f f64, name str])
(defn show [t Tally, d i64] -> str (if (> d 0) (show t (- d 1)) (str t.a " " t.b " " t.c " " t.f " " t.name)))
(defn poke [t Tally, d i64] -> i64 (if (> d 0) (poke t (- d 1)) (do (+= t.b 1) (+ t.a t.c))))
'''
def stops(r):
    """Loops that change fields and then stop for ever: three with an effect, whose handler goes on, and the last one with a panic."""
    def fn(i, stop):
        X = lambda: f'{r.choice("pq")}.{r.choice("aabc")}'; T = lambda: r.choice('pq')
        msg = lambda: r.choice([f'(show {T()} {r.randint(0, 2)})', f'(show {T()} 1)', f'(str {X()})', f'(str s " " last " " {X()})', f'{T()}.name', '"ready"'])
        end = lambda: f'({stop} {msg()})' if r.random() < .8 else f'(if (> {X()} {r.randint(0, 30)}) ({stop} {msg()}) ({stop} {msg()}))'
        when = lambda: f'(when {r.choice([f"(> {X()} m)", f"(> {X()} m)", f"(> (+ j {X()}) m)", f"(= j {r.randint(0, 30)})", "(> s 99)"])} {end()})'
        rare = [f'(+= s (poke {T()} 1))', f'(.push v {X()})'] + ([f'(+= s (ask {X()}))'] if stop == 'halt' else [])
        def st():
            return r.choice([f'(+= {X()} {r.randint(1, 5)})', f'(+= {X()} j)', f'(set! {X()} (bit-xor {X()} {r.randint(1, 9)}))', f'(+= {T()}.f 0.5)', f'(set! {T()}.name (if (> j 3) "u" "w"))', f'(+= s {X()})',
                             f'(set! last (* j {r.randint(2, 9)}))', f'(set! last {X()})', f'(+= {X()} (at v (bit-and j 7)))', f'(when (= (% j {r.randint(2, 9)}) 1) {r.choice(rare)})'] + [when()] * 3)
        body = ' '.join([f'(+= {X()} {r.randint(1, 5)})'] + [st() for _ in range(r.randint(1, 4))] + [when()]); n = r.choice(['m', '40', '200', '(.len v)'])
        loop = r.choice([f'(for [j 0 {n}] {body})', f'(for [j 0 {n}] {body})', f'(var j 0) (while (< j {n}) {body} (inc! j))', f'(for [t 0 3] {st().replace("j", "t")} (for [j 0 {n}] {body}))'])
        return f'(defn stop{i} [p Tally, q Tally, v (Vec i64), m i64] -> i64 (when (< m 0) (stop{i} q p v 5) (do)) (var s 0) (var last -1) {loop} {end() if r.random() < .3 else ""} (+ s last))\n'
    run = lambda i, e: f'(do (def p (Tally 0 1 2 0.5 "p")) (def q {r.choice(["p", chr(40) + "Tally 3 4 5 1.5 " + chr(34) + "q" + chr(34) + ")"])}) (def v [1 2 3 4 5 6 7 8]) {e.format(f"(stop{i} p q v {r.randint(0, 60)})")} (println (show p 0) " | " (show q 0)))'
    seen = '(println (handle (str {}) (halt [m] _ (str "halt " m ", " (show p 0) ", " (show q 0))) (ask [x] k (+= p.a 1) (resume k (+ x q.b)))))'
    return TALLY + ''.join(fn(i, 'panic' if i == 3 else 'halt') for i in range(4)) + f'(defn stop-all [] {" ".join(run(i, seen) for i in range(3))} {run(3, "(println {})")} (panic "the end"))\n'  # so nobody looks for the values that the stopped code still owns
def with_stops(src, r): return src.replace('(defn main [] ', stops(r) + '(defn main [] (when (> (sys/argc) 1) (stop-all) (return)) ')

def sh(cmd, env={}):
    p = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=120, env={**os.environ, **env})
    return p.returncode, p.stdout + no_calls(p.stderr)
def one(k):
    src = with_stops(G(random.Random(SEED * 1000003 + k)).program(), random.Random(SEED * 1000003 - 1 - k))
    with tempfile.TemporaryDirectory() as d:
        f = f'{d}/p.lun'; open(f, 'w').write(src); res = []
        for b, env in ('llvm', {'LUNULA_BACKEND': 'llvm'}), ('own', {'LUNULA_HEAP': 'check'}):
            c, out = sh(['bin/lunula', 'build', '--dev', f, '-o', f'{d}/{b}'], env)
            if c: return k, src, f'{b}: the compiler stopped with {c}\n{out[:500]}'
            (c, out), (c2, out2) = sh([f'{d}/{b}']), sh([f'{d}/{b}', 'stops'])
            res.append(((c, c2), out + out2))
        if res[0] == res[1]: return k, src, None
        x, y = (r[1].split('\n') for r in res)
        i = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y)))
        return k, src, f'status {res[1][0]}, expected {res[0][0]}; {y[i:i + 1]} expected {x[i:i + 1]}'

print(f'names: {N} programs with 10 functions, seed {SEED}')
bad = []
with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
    for k, src, err in ex.map(one, range(N)):
        if err:
            bad.append(k)
            if os.environ.get('KEEP'): open(f'{os.environ["KEEP"]}/names{k}.lun', 'w').write(src)
            if len(bad) <= 5: print(f'program {k}: {err}\n' + (src if len(bad) == 1 and not os.environ.get('KEEP') else ''))
print(f'FAILED: {N} programs of seed {SEED}, {len(bad)} with an error: {bad[:9]}' if bad else f'ok: {N} programs, the same from both builds')
sys.exit(len(bad) > 0)
