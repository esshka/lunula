#!/usr/bin/env python3
"""Random programs that store, share, move, change and drop values.

LUNULA_HEAP=check builds a program that never uses released memory again, but fills it with 0xDD. So
a value that is released too early prints something else than in the build that releases nothing
(LUNULA_HEAP=keep). The first build also stops at a second release, and at its end if a block is in use:
the programs make no cycles, so nothing may be left. LUNULA_COUNT=1 gives each value a count, as in a
hot build. LLVM without optimization builds some of them too. Usage: python3 tests/memory.py [count] [seed]
"""
import os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from calls import no_calls
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 30)
KEEP = os.environ.get('KEEP')

T = {'i': 'i64', 's': 'str', 'P': 'P', 'N': 'N', 'E': 'E', 'H': 'H', 'vs': '(Vec str)', 'vp': '(Vec P)', 'vn': '(Vec N)', 'vh': '(Vec H)',
     'mp': '(Map str P)', 'mi': '(Map i64 (Vec str))', 'op': '(Option P)', 'os': '(Option str)', 'rp': '(Result P str)',
     'fs': '(fn [i64] str)', 'fp': '(fn [P] P)', 'vf': '(Vec (fn [i64] str))', 'hp': '(Heap str)', 'w': '(Weak P)', 'vw': '(Vec (Weak P))'}
REFS = [t for t in T if t != 'i']
ELEM = {'vs': 's', 'vp': 'P', 'vn': 'N', 'vh': 'H', 'vf': 'fs', 'vw': 'w'}
WEAK = '''
(var g-w (weak g-P))
(defn d-w [x (Weak P)] -> str (match (.get x) ((Some p) (d-P p)) (None "gone")))
(defn d-vw [x (Vec (Weak P))] -> str (d-all x d-w))
'''
FIELDS = {'P': [('n', 'i'), ('s', 's')], 'N': [('v', 'i'), ('name', 's'), ('kids', 'vn'), ('p', 'op')],
          'H': [('id', 'i'), ('p', 'P'), ('tags', 'vs'), ('f', 'fs')]}
PRELUDE = r'''
(defstruct P [n i64, s str])
(defstruct N [v i64, name str, kids (Vec N), p (Option P)])
(defenum E (A P) (B str (Vec str)) C (D i64) (F P P))
(defstruct H [id i64, p P, tags (Vec str), f (fn [i64] str)])
(var made 0) (var gone 0)
(defn new-h [p P, tags (Vec str), f (fn [i64] str)] -> H (inc! made) (H made p tags f))
(impl H (defn drop [self]
  (when (or (< self.id 1) (> self.id made)) (panic "this H was already released"))
  (set! self.id (- self.id)) (inc! gone) (HOOK)))
(var g-s "gs") (var g-P (P 1 "gp")) (var g-vs [(str "g" 1)]) (var g-vp [(P 2 "gq")]) (var g-mp (new (Map str P)))
(var g-vh (new (Vec H))) (var g-op (Some (P 3 "gr"))) (var g-fs (fn [i i64] -> str (str "gf" i))) (var g-N (N 1 "root" (new (Vec N)) None))
(defn d-i [x i64] -> str (str x))
(defn d-s [x str] -> str (str "'" x "'"))
(defn d-P [x P] -> str (str "P" x.n x.s))
(defn d-op [x (Option P)] -> str (match x ((Some p) (d-P p)) (None "-")))
(defn d-os [x (Option str)] -> str (match x ((Some p) p) (None "-")))
(defn d-rp [x (Result P str)] -> str (match x ((Ok p) (d-P p)) ((Err e) (str "!" e))))
(defn d-vs [x (Vec str)] -> str (str "[" (str/join x ",") "]"))
(defn (d-all T) [x (Vec T), f (fn [T] str)] -> str (def out (new (Vec str))) (each [e x] (.push out (f e))) (d-vs out))
(defn d-vp [x (Vec P)] -> str (d-all x d-P))
(defn d-N [x N] -> str (str "N" x.v x.name (d-op x.p) (d-vn x.kids)))
(defn d-vn [x (Vec N)] -> str (d-all x d-N))
(defn d-E [x E] -> str (match x ((A p) (d-P p)) ((B s v) (str s (d-vs v))) (C "C") ((D i) (str "D" i)) ((F p q) (str (d-P q) (d-P p)))))
(defn d-H [x H] -> str (str "H" (d-P x.p) (d-vs x.tags) (.f x 1)))
(defn d-vh [x (Vec H)] -> str (d-all x d-H))
(defn d-mp [x (Map str P)] -> str (def o (new (Vec str))) (for [i 0 x.len] (.push o (str (.key-at x i) (d-P (.val-at x i))))) (d-vs o))
(defn d-mi [x (Map i64 (Vec str))] -> str (def o (new (Vec str))) (for [i 0 x.len] (.push o (d-vs (.val-at x i)))) (d-vs o))
(defn d-fs [x (fn [i64] str)] -> str (x 2))
(defn d-fp [x (fn [P] P)] -> str (d-P (x (P 5 "five"))))
(defn d-vf [x (Vec (fn [i64] str))] -> str (d-all x d-fs))
(defn d-hp [x (Heap str)] -> str (str "heap" (.size x)))
(defn (pick T) [v (Vec T), i i64, other T] -> T (if (= (.len v) 0) other (at v (% (bit-and i 255) (.len v)))))
(defn (same T) [x T] -> T x)
(defn (or-else T) [o (Option T), d T] -> T (match o ((Some x) x) (None d)))
(defn some-p [c bool, p P] -> (Option P) (if c (Some p) None))
(defn try-p [c bool, p P] -> (Result P str) (if c (Ok p) (Err (str "no " p.n))))
(defn both [a bool, b bool, p P] -> (Result P str) (def x (try! (try-p a p))) (def y (try! (try-p b (P 1 "y")))) (Ok (if (> x.n y.n) x y)))
(defn swap-s [p P, s str] -> str (def old p.s) (set! p.s s) old)
(defn change [i i64] (set! g-P (P i (str "c" i))) (set! g-op (Some g-P)) (.clear g-vp) (.push g-vp (P i "d")) (set! g-vs [(str "e" i)]) (set! g-N (N i (str "f" i) (new (Vec N)) None)) (.clear g-mp))
(defn walk [n N, i i64] -> N (var cur n) (var k i) (while (and (> k 0) (> (.len cur.kids) 0)) (set! cur (at cur.kids (% k (.len cur.kids)))) (dec! k)) cur)
(defn spin [n i64, p P] -> P (when (<= n 0) (return p)) (become (spin (- n 1) (P (+ p.n n) (str p.s n)))))
'''
EFFECT = r'''
(use std/effect [defeffect handle resume])
(defeffect Ask (ask [p P, s str] -> P))
(defeffect Tick (tick [i i64]))
(defn (asked R) [f (fn [] R), tag str] -> R
  (handle (f) (ask [p s] k (if (> p.n 3) (resume k (P (- p.n 1) (str s tag))) (do (set! g-P p) (resume k p))))
    (tick [i] k (change i) (resume k))))
(defeffect Halt (halt [p P] -> i64))
(var conts (new (Vec (effect/Cont i64 str))))
(defn halted [p P, q P, keep bool] -> str
  (handle (str (halt p))
    (halt [r] k (if keep (do (.push conts k) (d-P r)) (do (take k) (.clear conts) (str (d-P r) (d-P q)))))))
(defn go-on [i i64] -> str (if (= (.len conts) 0) "none" (resume (.pop conts) i)))
'''

class G:
    def __init__(s, r): s.r = r; s.n = 0; s.fns = []; s.loop = 0; s.ret = None; s.budget = 0; s.eff = False; s.refs = REFS; s.weak = False; s.later = set()
    def name(s): s.n += 1; return f'x{s.n}'
    def e(s, t, env, d=0):
        r = s.r; k = r.random()
        mine = [v for v, u, _ in env if u == t]
        s.budget -= 1
        if mine and (k < .38 or d > 3 or s.budget < 0): return r.choice(mine)
        E = lambda u: s.e(u, env, d + 1)
        if k < .42 and d < 3: v = s.name(); u = r.choice(s.refs); return f'(let [{v} {E(u)}] {s.e(t, env + [(v, u, 0)], d + 1)})'
        if k < .47 and d < 3: return f'(if {s.cond(env)} {E(t)} {E(t)})'
        if k < .56 and d < 3:
            c = [f for f in s.fns if f[2] == t]
            if c: f = r.choice(c); return f'({f[0]} {" ".join(E(u) for u in f[1])})'
        if k < .62 and t in 'sPN' or (t in ('vs', 'op', 'fs') and k < .62):     # a field of another value
            c = [(v, f) for v, u, _ in env for f, ft in FIELDS.get(u, []) if ft == t]
            if c: v, f = r.choice(c); return f'{v}.{f}'
        if k < .66 and t in ELEM.values() and d < 3:
            vt = r.choice([v for v, u in ELEM.items() if u == t and v in s.refs]); return f'(pick {E(vt)} {r.randint(0, 9)} {E(t)})'
        if k < .68 and d < 3: return f'(same {E(t)})'
        if k < .72 and f'g-{t}' in PRELUDE and t not in ('vh',): return f'g-{t}'
        i = r.randint(0, 9)
        if t == 'i': return str(i)
        if t == 's':
            return r.choice([f'"lit{i}"', f'(str "s" {i})', f'(str {E("s") if d < 2 else i} "+")', '(str/upper "abc")',
                             f'(or-else {E("os")} "none")' if d < 3 else '"z"', f'({E("fs")} {i})' if d < 3 else '"y"', f'(swap-s {E("P")} {E("s")})' if d < 2 else '"x"'])
        if t == 'P':
            c = [f'(P {i} {E("s") if d < 4 else chr(34) + "p" + chr(34)})']
            if d < 3: c += [f'(or-else {E("op")} {E("P")})', f'({E("fp")} {E("P")})', f'(spin {r.randint(0, 3)} {E("P")})', f'(match {E("rp")} ((Ok q) q) ((Err e) (P 0 e)))',
                            f'(.or-else (.get {E("mp")} "k{i % 4}") {E("P")})', f'(.get-or {E("mp")} "k{i % 4}" {E("P")})']
            if s.eff and d < 3: c += [f'(ask {E("P")} {E("s")})'] * 3
            if s.weak and d < 3: c += [f'(or-else (.get {E("w")}) {E("P")})'] * 3
            if s.eff and d < 2: c += [f'(P {i} (halted {E("P")} {E("P")} {s.cond(env)}))'] * 2 + [f'(P {i} (go-on {i}))']
            return r.choice(c)
        if t == 'N': return f'(N {i} {E("s") if d < 4 else chr(34) + chr(34)} {E("vn") if d < 2 else "(new (Vec N))"} {E("op") if d < 3 else "None"})' if r.random() < .8 or d > 2 else f'(walk {E("N")} {i})'
        if t == 'w': return r.choice([f'(weak {E("P")})'] * 3 + ['(new (Weak P))', 'g-w']) if d < 4 else 'g-w'
        if t == 'E': return r.choice(['C', f'(D {i})', f'(A {E("P")})' if d < 4 else 'C', f'(B {E("s")} {E("vs")})' if d < 3 else 'C', f'(F {E("P")} {E("P")})' if d < 3 else 'C'])
        if t == 'H': return f'(new-h {E("P") if d < 4 else "(P 1 " + chr(34) + chr(34) + ")"} {E("vs") if d < 4 else "(new (Vec str))"} {E("fs") if d < 3 else "g-fs"})'
        if t in ELEM:
            u = ELEM[t]
            if d > 3 or r.random() < .25: return f'(new {T[t]})'
            if r.random() < .15: return f'(.filter {E(t)} (fn [q {T[u]}] -> bool (> (.len (d-{u} q)) {i})))'
            if r.random() < .15: return f'(.map {E("vs")} (fn [q str] -> {T[u]} {s.e(u, [x for x in env if x[0] != "q"] + [("q", "s", 0)], d + 1)}))'
            return f'[{" ".join(E(u) for _ in range(r.randint(1, 3)))}]'
        if t == 'op': return r.choice(['(the (Option P) None)', f'(Some {E("P")})' if d < 4 else '(the (Option P) None)', f'(some-p {s.cond(env)} {E("P")})' if d < 3 else '(the (Option P) None)', f'(.get {E("mp")} "k{i % 4}")' if d < 3 else '(the (Option P) None)'])
        if t == 'os': return r.choice(['(the (Option str) None)', f'(Some {E("s")})' if d < 4 else '(the (Option str) None)'])
        if t == 'rp': return r.choice([f'(try-p {s.cond(env)} {E("P")})', f'(both {s.cond(env)} {s.cond(env)} {E("P")})']) if d < 4 else '(the (Result P str) (Err "deep"))'
        flat = [x for x in env if x[1] not in ('H', 'vh', 'vf')]                   # a closure that holds its owner is a cycle
        if t == 'fs': v = s.name(); return f'(fn [{v} i64] -> str {s.e("s", flat + [(v, "i", 0)], d + 1)})' if d < 3 else 'g-fs'
        if t == 'fp': v = s.name(); return f'(fn [{v} P] -> P {s.e("P", flat + [(v, "P", 0)], max(d, 1) + 1)})' if d < 3 else '(inst same P)'
        return f'(new {T[t]})'
    def look(s, env):
        """Borrow a value, change its owner, then use it."""
        r = s.r; b = s.name(); i = r.randint(0, 9); c = []; wild = [f'(change {i})', f'((fn [j i64] (change j)) {i})']
        if s.eff: wild += [f'(ask (P {i % 4} "w") "z") (do)', f'(tick {i})', f'(tick {i})']
        for g, f, t in (('g-P', '', 'P'), ('g-P', '.s', 's'), ('g-vs', '', 'vs'), ('g-op', '', 'op'), ('g-N', '.kids', 'vn'), ('g-N', '.name', 's')): c.append((g + f, t, wild, None))
        c.append((f'(pick g-vp {i} (P 1 "o"))', 'P', wild + ['(.clear g-vp)', '(when (> (.len g-vp) 0) (.pop g-vp) (do))'], None))
        for v, t, m in env:
            again = [f'(set! {v} {s.e(t, env)})'] * 2 if m == 1 else []
            if t in FIELDS:
                for f, ft in FIELDS[t]:
                    if ft != 'i': c.append((f'{v}.{f}', ft, again + ([f'(set! {v}.{f} {s.e(ft, env)})'] if f != 'kids' and ft != 'fs' else []), None))
            if t in ELEM:
                new = [f'(set! (at {v} 0) {s.e(ELEM[t], env)})'] if t in ('vs', 'vp') else []
                c.append((f'(at {v} 0)', ELEM[t], again + new + [f'(.clear {v})', f'(.remove {v} 0) (do)', f'(.swap-remove {v} 0) (do)', f'(.truncate {v} 0)'], f'(> (.len {v}) 0)'))
            if t == 'mp': c.append((f'(at {v}.vals 0)', 'P', again + [f'(.clear {v})', f'(.put {v} (at {v}.keys 0) {s.e("P", env)})', f'(.remove {v} (at {v}.keys 0)) (do)'], f'(> (.len {v}) 0)'))
        x, w = s.name(), s.name(); t, f, ft = r.choice([('P', 's', 's'), ('N', 'kids', 'vn'), ('N', 'name', 's'), ('H', 'p', 'P'), ('H', 'tags', 'vs')])
        c += [(None, ft, [f'(.push {w} {x}) (.clear {w})', f'(take {x}) (do)', f'(set! {x} {s.e(t, env)})'], (x, t, f, w))] * 4
        what, t, changes, extra = r.choice(c)
        if not changes: return None
        do = r.choice(changes); use = f'(println (d-{t} {b}))'
        if r.random() < .3: use, do = '(println (h true))', f'(def h (fn [c bool] -> str (str c (d-{t} {b})))) {do}'
        if isinstance(extra, tuple): x, xt, f, w = extra; return f'(do (var {x} {s.e(xt, env)}) (def {w} (new (Vec {xt}))) (def {b} {x}.{f}) {do} {use})'
        if t == 'P' and extra is None and r.random() < .3: return f'(match (Some {what}) ((Some {b}) {do} {use}) (None (do)))'
        if what == 'g-op': return f'(match g-op ((Some {b}) {do} (println (d-P {b}))) (None (do)))' if 'h true' not in use else None
        return f'(let [{b} {what}] {do} {use})' if extra is None else f'(when {extra} (def {b} {what}) {do} {use})'
    def cond(s, env): return f'(= (% (bit-and {s.pick("i", env)} 255) {s.r.randint(2, 4)}) {s.r.randint(0, 1)})'
    def pick(s, t, env): c = [v for v, u, _ in env if u == t]; return s.r.choice(c) if c else str(s.r.randint(0, 99))
    def var(s, ts, env): c = [(v, u) for v, u, _ in env if u in ts]; return s.r.choice(c) if c else None
    def body(s, env, n, d):
        env = list(env); out = []
        for _ in range(n):
            x = s.st(env, d)
            if x: out.append(x)
        return '\n  '.join(out) or '(do)'
    def st(s, env, d):
        r = s.r; k = r.random(); i = r.randint(0, 9)
        s.budget = 14
        if s.eff and r.random() < .06:                                            # drop a continuation while a clause of the next one runs
            return ' '.join(f'(println (halted {s.e("P", env)} {s.e("P", env)} {b}))' for b in ('true', r.choice(['false', 'true']), 'false'))
        if r.random() < .12: return s.look(env)
        if r.random() < .1 and d < 3:
            old = s.loop, s.ret; s.loop, s.ret = 0, None
            b = s.body([(v, t, 0) for v, t, _ in env], 2, d + 1); s.loop, s.ret = old
            s.later.update(re.findall(r'x\d+', b)); return f'(defer {b})'
        if k < .2:
            t = r.choice(s.refs + ['i']); e = s.e(t, env); v = s.name(); m = r.random() < .5
            env.append((v, t, 1 if m else 2)); return f'({"var" if m else "def"} {v} {e})'
        if k < .3:
            c = [(v, t) for v, t, m in env if m == 1]
            if c: v, t = r.choice(c); return f'(set! {v} {s.e(t, env)})'
        if k < .4:
            v = s.var(['P', 'N', 'H'], env)
            if v:
                f, t = r.choice([f for f in FIELDS[v[1]] if f[0] not in ('kids', 'id')])
                return f'(set! {v[0]}.{f} {s.e(t, env)})'
        if k < .62:
            v = s.var(list(ELEM), env)
            if v:
                v, t = v; u = ELEM[t]
                new = s.e(u, env) if t not in ('vn',) else f'(N {i} {s.e("s", env)} (new (Vec N)) {s.e("op", env)})'
                return r.choice([f'(.push {v} {new})'] * 4 + [f'(when (> (.len {v}) 0) (.pop {v}) (do))', f'(when (> (.len {v}) {i % 3}) (set! (at {v} {i % 3}) {new}))',
                                 f'(when (> (.len {v}) {i % 3}) (.remove {v} {i % 3}) (do))', f'(when (> (.len {v}) 1) (println (d-{u} (.swap-remove {v} 0))))', f'(.truncate {v} {i})', f'(.clear {v})',
                                 f'(.reverse {v})', f'(when (> (.len {v}) {i % 3}) (.insert {v} {i % 3} {new}))', f'(when (> (.len {v}) 1) (swap! (at {v} 0) (at {v} 1)))',
                                 f'(sort/by {v} (fn [a {T[u]}, b {T[u]}] -> bool (< (d-{u} a) (d-{u} b))))'])
        if k < .7:
            v = s.var(['mp', 'mi', 'hp'], env)
            if v:
                v, t = v
                if t == 'hp': return r.choice([f'(.push {v} {s.e("s", env)})'] * 3 + [f'(when (> (.size {v}) 0) (println (.pop {v})))'])
                key, u = (f'(str "k" {i % 4})', 'P') if t == 'mp' else (str(i % 4), 'vs')
                return r.choice([f'(.put {v} {key} {s.e(u, env)})'] * 4 + [f'(.remove {v} {key}) (do)', f'(.clear {v})', f'(.entry {v} {key} {s.e(u, env)}) (do)', f'(when (.has {v} {key}) (println (d-{u} (at {v}.vals 0))))'])
        if k < .75:
            t = r.choice(['s', 'P', 'vs', 'vp', 'mp', 'op', 'fs'] + ['w'] * s.weak); c = s.r.random()
            if c < .5 and t != 'fs': return f'(set! g-{t} {s.e(t, env)})'
            return r.choice([f'(.push g-vh {s.e("H", env)})', f'(.push g-vp {s.e("P", env)})', f'(.put g-mp "k{i % 4}" {s.e("P", env)})', '(.clear g-vh)', f'(set! g-P.s {s.e("s", env)})'])
        if k < .79 and d == 0:                                                    # give a local away early
            c = [(j, v, t) for j, (v, t, m) in enumerate(env) if m and v not in s.later]
            if c and s.loop == 0: j, v, t = r.choice(c); env.pop(j); return r.choice([f'(println (d-{t} (take {v})))', f'(take {v}) (do)']) if t != 'i' else None
        if k < .9 and d < 3:
            c = r.random()
            if c < .4: return f'(if {s.cond(env)}\n  (do {s.body(env, 2, d + 1)})\n  (do {s.body(env, 2, d + 1)}))'
            if c < .7:
                v = s.name(); s.loop += 1; b = s.body(env + [(v, 'i', 0)], 3, d + 1); s.loop -= 1
                return f'(for [{v} 0 {r.randint(1, 4)}]\n  {b})'
            if c < .85: return f'(match {s.e("E", env)} ((A q) {s.body(env + [("q", "P", 0)], 2, d + 1)}) ((B a b) {s.body(env + [("a", "s", 0), ("b", "vs", 0)], 2, d + 1)}) ((F _ z) (println (d-P z))) (_ {s.body(env, 1, d + 1)}))'
            v = s.name(); return f'(match {s.e("op", env)} ((Some {v}) {s.body(env + [(v, "P", 0)], 2, d + 1)}) (None (do)))'
        if k < .93 and d > 0:
            if s.loop and r.random() < .5: return f'(when {s.cond(env)} ({r.choice(["break", "continue"])}))'
            if s.ret and s.loop: return f'(when {s.cond(env)} (return {s.e(s.ret, env)}))'
        if env: v, t, _ = r.choice(env); return f'(println (d-{t} {v}))'
    def fn(s):
        r = s.r; ps = [(s.name(), r.choice(s.refs + ['i']), 0) for _ in range(r.randint(1, 3))]; t = r.choice(s.refs)
        s.ret = t; s.loop = 0
        b = s.body(ps, r.randint(2, 6), 0); s.budget = 14
        c = [f for f in s.fns if f[2] == t]; f = r.choice(c) if c and r.random() < .3 else None
        end = f'(become ({f[0]} {" ".join(s.e(u, ps) for u in f[1])}))' if f else s.e(t, ps)
        n = f'f{len(s.fns)}'; txt = f'(defn {n} [{", ".join(f"{v} {T[u]}" for v, u, _ in ps)}] -> {T[t]}\n  {b}\n  {end})'
        s.fns.append((n, [u for _, u, _ in ps], t)); return txt
    def program(s):
        s.eff = s.r.random() < .3; s.weak = s.r.random() < .5
        s.refs = [t for t in REFS if s.weak or t not in ('w', 'vw')]
        fns = [s.fn() for _ in range(s.r.randint(3, 8))]
        s.ret = None; s.loop = 0
        m = s.body([], 14, 0) + '\n  ' + s.body([], 14, 0)
        tail = '\n  '.join(f'(println (d-{t} g-{t}))' for t in ('s', 'P', 'vs', 'vp', 'mp', 'vh', 'op', 'fs', 'N'))
        hook = s.r.choice(['do', 'set! g-s (str "hook" gone)', 'when (> (.len g-vs) 5) (.clear g-vs)', 'set! g-P (P gone "hook")'])
        run = f'(asked (fn [] {m}) (str "t" 1))' if s.eff else m
        return PRELUDE.replace('(HOOK)', f'({hook})') + (WEAK if s.weak else '') + (EFFECT if s.eff else '') + '\n'.join(fns) + f'\n(defn main []\n  {run}\n  {tail})\n'

def sh(cmd, env={}):
    try: p = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=60, env={**os.environ, **env})
    except subprocess.TimeoutExpired: return 'timeout', ''
    return p.returncode, p.stdout + no_calls(p.stderr)

def one(k):
    src = G(random.Random(SEED * 1000003 + k)).program()
    with tempfile.TemporaryDirectory() as d:
        f = f'{d}/p.lun'; open(f, 'w').write(src); res = {}
        builds = {'keep': {'LUNULA_HEAP': 'keep'}, 'check': {'LUNULA_HEAP': 'check', 'LUNULA_CHECK': '1'}, 'counted': {'LUNULA_HEAP': 'check', 'LUNULA_COUNT': '1'}, 'keep-counted': {'LUNULA_HEAP': 'keep', 'LUNULA_COUNT': '1'}, 'normal': {}}
        for b, env in builds.items():
            c, out = sh(['bin/lunula', 'build', f, '-o', f'{d}/{b}'], env)
            if c != 0: return k, src, f'{b}: the compiler stopped with {c}\n{out[:600]}'
            res[b] = sh([f'{d}/{b}'])
        if 'std/effect' not in src and k % 2 == 0:
            c, out = sh(['bin/lunula', 'build', '--target', 'wasm32', f, '-o', f'{d}/w.wasm'], {'LUNULA_HEAP': 'check'})
            if c != 0: return k, src, f'wasm: the compiler stopped with {c}\n{out[:600]}'
            res['wasm'] = sh(['node', 'tests/run-wasm.mjs', f'{d}/w.wasm'])
        if k % 4 == 1:                                                       # the others share one optimizer, so they can share its errors
            c, out = sh(['bin/lunula', 'build', '--dev', f, '-o', f'{d}/llvm'], {'LUNULA_BACKEND': 'llvm'})
            if c != 0: return k, src, f'llvm: the compiler stopped with {c}\n{out[:600]}'
            res['llvm'] = sh([f'{d}/llvm'])
        for b, got in res.items():
            # with fixed rules, `become` never releases what it passes on, and the code that starts a fiber never ends
            # and what stopped code owns is not released
            if got[0] == 87 and (b == 'counted' and (src.count('(spin ') > 1 or '(become (f' in src or 'std/effect' in src) or '(halted ' in src):
                got = 0, got[1][:got[1].rindex('memory: ')]
            want = res['keep-counted' if 'counted' in b else 'keep']      # a `drop` can run at another moment
            if got != want and (b != 'wasm' or want[0] == 0):                 # a program that stops says less on wasm
                x, y = want[1].split('\n'), got[1].split('\n')
                i = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y)))
                return k, src, f'{b}: status {got[0]}, expected {want[0]}; line {i + 1}: {y[i:i + 1]} expected {x[i:i + 1]}\n{got[1][-200:]}'
        return k, src, None

print(f'memory: {N} programs, seed {SEED}')
bad = []
with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
    for k, src, err in ex.map(one, range(N)):
        if err:
            bad.append(k)
            if KEEP: open(f'{KEEP}/bad{k}.lun', 'w').write(src)
            if len(bad) <= 5: print(f'program {k}: {err}\n' + ('' if KEEP else src if len(bad) == 1 else ''))
print(f'FAILED: {N} programs of seed {SEED}, {len(bad)} with an error: {bad[:9]}' if bad else f'ok: {N} programs, 0 with an error')
sys.exit(len(bad) > 0)
