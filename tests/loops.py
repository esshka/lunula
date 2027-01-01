#!/usr/bin/env python3
"""Random loops over arrays: our own code generator, which changes loops a lot, against LLVM without optimization.

Arrays have random lengths and sometimes two names; indexes can leave them, and then both programs must stop with the
same message. Every second program uses --checked-arith, so sums can stop them too. The shapes are the ones that the passes look for: sums, conditions, stores, searches, rows of a matrix,
points that iterate until they escape, structs of f64, fields with two names, small functions as arguments, counters that go past the end of i64,
and a stop after the loop that shows values of its last trip. Usage: python3 tests/loops.py [count] [seed]
"""
import os, random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from calls import no_calls
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(1 << 30)
PER = 12                                                   # functions in a program
BIG = [0, 1, -1, 2, 3, 7, 8, 15, 63, 64, 255, 256, 1000, 65535, 4294967296, 9223372036854775807, -9223372036854775808]

class G:
    def __init__(s, r): s.r = r; s.n = 0; s.w = random.Random(r.getstate()[1][1])  # s.w: for wraps, so that the other programs of a seed stay the same
    def name(s, p='t'): s.n += 1; return f'{p}{s.n}'
    def num(s): return str(s.r.choice(BIG) if s.r.random() < .25 else s.r.randint(-9, 40))
    def off(s, i):
        k = s.r.random()
        if k < .6: return i
        if k < .8: return f'(+ {i} {s.r.randint(-2, 3)})'
        return f'(+ {i} {s.r.choice(["k", "m"])})'
    def cond(s, i, d=1):
        if s.r.random() < .3: return f'({s.r.choice("< <= > >= = !=".split())} {s.flt(i, d)} {s.flt(i, d)})'
        return f'({s.r.choice("< <= > >= = !=".split())} {s.int(i, d)} {s.int(i, d)})'
    def int(s, i, d=0):
        r = s.r; k = r.random()
        if d > 2 or k < .35: return r.choice([i, i, 'k', s.num(), f'(at a {s.off(i)})', f'(at b {s.off(i)})', f'(at p {s.off(i)})'])
        if k < .45: return f'(at a {s.off(i)})'
        if k < .60: return f'(at p {s.off(i)})'
        if k < .85: return f'({r.choice("+ + - * bit-and bit-or bit-xor".split())} {s.int(i, d + 1)} {s.int(i, d + 1)})'
        if k < .92: return f'({r.choice("<< >> >>>".split())} {s.int(i, d + 1)} {r.choice([str(r.randint(0, 63)), str(r.randint(0, 7))])})'
        if k < .95: return f'({r.choice("/ %".split())} {s.int(i, d + 1)} {r.choice(["1", "3", "7", "10", "-5", "8", "16", "1000", "641"])})'
        return f'(if {s.cond(i, d + 1)} {s.int(i, d + 1)} {s.int(i, d + 1)})'
    def flt(s, i, d=0):
        r = s.r; k = r.random()
        if d > 2 or k < .4: return r.choice([f'(at x {s.off(i)})', f'(at y {s.off(i)})', 'g', '2.0', '0.5', f'(as f64 {i})'])
        if k < .9: return f'({r.choice("+ - * * /".split())} {s.flt(i, d + 1)} {s.flt(i, d + 1)})'
        if k < .93: return f'(math/{r.choice(["sqrt", "floor", "abs"])} {s.flt(i, d + 1)})'
        if k < .97: return f'(% {s.flt(i, d + 1)} 3.5)' if r.random() < .5 else f'(far {s.flt(i, d + 1)} {s.int(i, d + 1)})'
        return f'(if {s.cond(i, d + 1)} {s.flt(i, d + 1)} {s.flt(i, d + 1)})'
    def range(s):
        r = s.r; k = r.random()
        lo = r.choice(['0', '0', '0', 'k', '1', '2'])
        hi = r.choice(['(.len a)', '(.len p)', 'n', 'n', '(.len x)', '(- n 3)', str(r.randint(0, 40))])
        return lo, hi
    def loop(s, body):
        lo, hi = s.range()
        if s.r.random() < .15: return f'(var i (- {hi} 1)) (while (>= i {lo}) {body} (dec! i))'
        if s.r.random() < .15: return f'(var i {lo}) (while (< i {hi}) {body} (inc! i))'
        return f'(for [i {lo} {hi}] {body})'
    # each returns the body of a function (a b: Vec i64, x y: Vec f64, p: Bytes, n k m: i64, g: f64) -> i64
    def sums(s):
        r = s.r; b = []
        for _ in range(r.randint(1, 2)):
            c = r.random()
            b.append(f'(+= s {s.int("i")})' if c < .4 else f'(set! w ({r.choice(["bit-xor", "bit-and", "bit-or"])} w {s.int("i")}))' if c < .5 else f'(when {s.cond("i")} (+= s {s.int("i", 1)}))' if c < .8 else f'(when {s.cond("i")} (inc! c))')
        return f'(var s 0) (var c 0) (var w {r.choice([0, -1, 5])}) {s.loop(" ".join(b))} (+ s (* c 1000003) (* w 77))'
    def stores(s):
        r = s.r; b = []
        for _ in range(r.randint(1, 2)):
            c = r.random()
            b.append(f'(set! (at x {s.off("i")}) {s.flt("i")})' if c < .45 else f'(set! (at a {s.off("i")}) {s.int("i")})' if c < .8 else f'(set! (at p {s.off("i")}) (bit-and {s.int("i", 1)} 255))')
        if r.random() < .3: b.append('(inc! c)')
        return f'(var c 0) {s.loop(" ".join(b))} c'
    def search(s):
        r = s.r; v, t = r.choice([('a', 'k'), ('a', '(at b 0)'), ('p', '(bit-and k 63)'), ('x', 'g')])
        op = r.choice('< < != > <='.split()); up = r.random() < .7
        one = lambda i, u, o: f'(while ({o} (at {v} {i}) {t}) ({"inc!" if u else "dec!"} {i}))'
        if v != 'x' and r.random() < .4:                   # both ends, as in a quicksort
            return f'(var i 0) (var j (- (.len {v}) 1)) (var s 0) (while (<= i j) {one("i", 1, "<")} {one("j", 0, ">")} (+= s (- (* i 7) j)) (when (<= i j) (def h (at {v} i)) (set! (at {v} i) (at {v} j)) (set! (at {v} j) h) (inc! i) (dec! j))) (+ s (* i 1000) j)'
        if v == 'x' and op == '!=': op = '<'
        if r.random() < .5:                                # the loop has a test of its own, so the index needs no check
            lim = r.choice([f'(- (.len {v}) 1)', f'(- (.len {v}) 1)', 'n', '(- n 3)', s.num(), 'm']); also = r.choice(['', '', '', ' (set! z 1)', ' (+= z i)'])
            many = r.choice([1, 1, 3]); at = f'({op} (at {v} i) {t})'
            if up: loop = f'(var i {r.choice(["0", "k", "m"])}) (when (and (>= i 0) ({r.choice(["<", "<", "<="])} e (.len {v}))) (while (and ({r.choice(["<=", "<=", "<"])} i e) {at}) (inc! i){also}))'
            else: loop = f'(var i {r.choice([f"(- (.len {v}) 1)", "n", "k"])}) (when (and (>= e {r.choice(["0", "0", "-1"])}) (< i (.len {v}))) (while (and ({r.choice([">=", ">=", ">"])} i e) {at}) (dec! i){also}))'
            if not up: lim = r.choice(['0', '0', 'k', 'm', s.num()])
            return f'(var z 0) (def e {lim}) (var s 0) (for [u 0 {many}] (do {loop} (set! s (+ (* s 31) i)))) (+ (* s 7) z)'
        return f'(var i {0 if up else f"(- (.len {v}) 1)"}) {one("i", up, op)} i'
    def rows(s):
        r = s.r; o = r.choice(['+', '+', '-', '*'])
        n = r.choice(['w', 'w', str(r.randint(1, 9))]); c = r.choice(['x', 'x', 'y'])
        e = r.choice([f'(* q (at y (+ (* t w) j)))', f'(* q (at y (+ (* t w) j)))', '(+ q (at y j))', f'(* (at y (+ t j)) {s.flt("j", 1)})'])
        pre = r.choice(['(def q (at x (+ off t)))', '(def q (at y (+ off t)))', '(def q (as f64 t))', '(def q (at x t))'])
        return (f'(def w {r.randint(1, 13)}) (def off {r.randint(0, 6)}) (def h {r.randint(1, 11)}) (for [u 0 {r.randint(1, 3)}] (for [t 0 h] {pre} '
                f'(for [j 0 {n}] (set! (at {c} (+ (* u w) j)) ({o} (at {c} (+ (* u w) j)) {e}))))) w')
    def points(s):
        r = s.r; m = r.randint(1, 40); f = lambda: r.choice(['0.5', '1.25', '0.75', '2.0', '-0.5', '1.0'])
        st = r.choice(['(do (set! v (+ (* 2.0 u v) cy)) (set! u (+ (- (* u u) (* v v)) cx)))', f'(do (set! u (+ (* u u {f()}) cx)) (set! v (- (* v {f()}) u)))',
                       f'(do (set! v (+ (* u {f()}) (/ v (+ cx 3.5)))) (set! u (- (* v v) (* u {f()}) cy)))'])
        stop = r.choice([f'(> (+ (* u u) (* v v)) {f()})', '(> (+ (* u u) (* v v)) 4.0)', f'(>= (* u v) {f()})', '(!= u u)', f'(not (< u {f()}))'])
        out = r.choice(['1', 'e', '(+ e z)', 'z'])
        body = r.choice([f'(defn esc{{i}} [cx f64, cy f64, z i64] -> i64 (var u 0.0) (var v 0.25) (for [e 0 {m}] (when {stop} (return {out})) {st}) {r.choice(["0", "7", str(m)])})\n',
                         f'(defn esc{{i}} [cx f64, cy f64, z i64] -> bool (var u 0.0) (var v 0.0) (for [e 0 {m}] {st} (when {stop} (return false))) true)\n'])
        call = '(esc{i} (- (* (as f64 z) 0.11) 1.5) (* g 0.1) z)'
        use = f'(when {call} (inc! c))' if '-> bool' in body else f'(+= c {call})'
        s.extra.append(body)
        return f'(var c 0) (for [z 0 {r.choice(["n", str(r.randint(0, 50))])}] {use}) c'
    def bodies(s):
        r = s.r; q = r.randint(2, 4); fs = 'px py pz vx vy vz'.split()
        up = [f'(for [t 0 {r.randint(2, 5)}] (for [i 0 {q}] (def o (at bs i)) (for [j (+ i 1) {q}] (def w (at bs j))']
        up.append('(def dx (- o.px w.px)) (def dy (- o.py w.py)) (def dz (- o.pz w.pz)) (def d2 (+ (* dx dx) (* dy dy) (* dz dz) 0.01))')
        if r.random() < .3: up.append(r.choice(['(def e1 (% dx 1.5)) (def e2 (% dy 1.5)) (-= o.vx (/ e1 d2)) (-= o.vy (/ e2 d2))', '(def e1 (far dx i)) (def e2 (far dy j)) (+= w.vx (/ e1 d2)) (+= w.vy (/ e2 d2))']))
        up.append(r.choice(['(def mag (/ g (* d2 (math/sqrt d2))))', '(def mag (/ 0.5 d2))', '(def mag (* 0.01 (- d2 1.0)))']))
        for f, d in r.sample([('vx', 'dx'), ('vy', 'dy'), ('vz', 'dz')], r.randint(2, 3)):
            up.append(f'({r.choice(["-=", "+="])} o.{f} (* {d} {r.choice(["w.m", "mag"])} mag)) ({r.choice(["-=", "+="])} w.{f} (* {d} o.m mag))')
        up.append(f')) (each [w bs] {" ".join(f"(+= w.p{c} (* 0.1 w.v{c}))" for c in r.sample("xyz", r.randint(1, 3)))}))')
        mk = ' '.join('(Bod ' + ' '.join(str(round(r.uniform(-3, 3), 3)) for _ in range(7)) + ')' for _ in range(q))
        return f'(def bs [{mk}]) {" ".join(up)} (each [w bs] (println {" \" \" ".join("w." + f for f in fs)})) {q}'
    def split(s):
        r = s.r
        return (f'(var c 0) (for [i {r.randint(0, 3)} (.len p)] (when {r.choice([s.cond("i"), "(= (at p i) 0)", "(< (at p i) 40)"])} (inc! c) '
                f'(when ({r.choice(["<", "<=", ">", ">="])} i {r.choice(["k", str(r.randint(0, 20))])}) (var j (* i {r.randint(1, 3)})) (while (< j (.len p)) (set! (at p j) {r.randint(0, 3)}) (+= j (+ i {r.randint(1, 3)})))))) c')
    def pipes(s):
        r = s.r; f = lambda v: s.int(v, 1); out = '(var c 0) '
        src = r.choice(['a', 'b'])
        out += f'(def u (.map {src} (fn [q] {f("q")}))) ' if r.random() < .5 else f'(def u (.filter {src} (fn [q] {s.cond("q", 1)}))) '
        if r.random() < .4: out += f'(def z (.map u (fn [q] (as f64 {f("q")})))) (each [q z] (when (< q g) (inc! c))) '
        out += f'(+= c (.fold u {r.randint(-3, 3)} (fn [e q] ({r.choice("+ bit-xor bit-or - *".split())} e {f("q")})))) '
        if r.random() < .5: out += f'(each [q u] (when {s.cond("q", 1)} (.push a q))) '
        return out.replace(' i)', ' q)') + '(each [q u] (print q " ")) (+ c (.len u))'
    def fields(s):
        r = s.r; w = lambda: r.choice(['o', 'w']); st = []
        for _ in range(r.randint(1, 4)):
            st.append(r.choice([f'(+= {w()}.n {s.int("i", 1)})', f'(set! {w()}.s (bit-xor {w()}.s {w()}.n))', f'(when {s.cond("i", 1)} (.push {w()}.v {s.int("i", 1)}))', f'(+= {w()}.f {s.flt("i", 1)})',
                                f'(when (> (.len {w()}.v) 40) (.clear {w()}.v))', f'(when {s.cond("i", 1)} (+= {w()}.n (.len {w()}.v)))', f'(when (= {w()}.n {s.num()}) (set! {w()}.v (new (Vec i64))))', '(when (> i 30) (break))']))
        return (f'(def o (Acc 0 1 [1 2] 0.5)) (def w {r.choice(["o", "(Acc 5 0 a 1.0)", "(Acc 5 0 (new (Vec i64)) 1.0)"])}) (for [t 0 {r.randint(1, 3)}] {s.loop(" ".join(st))}) '
                '(each [e o.v] (print e " ")) (each [e w.v] (print e " ")) (println o.n " " o.s " " o.f " " w.n " " w.s " " w.f) 0')
    def wraps(s):
        """a counter near the end of i64, or with a large step: it can come to numbers that it had passed"""
        r = s.w; s.extra = []; wide = lambda x: (x + 2**63) % 2**64 - 2**63
        edge = lambda: max(-2**63, min(2**63 - 1, r.choice([2**63 - 1, 2**63 - 1, -2**63, -2**63, 0, 2**62]) + r.randint(-6, 6)))
        by = r.choice([1] * 6 + [-1] * 4 + [2, -2, 3, -3, 2**61, -2**61, 2**62, -2**62, 2**63 - 1, -2**63, 10**18])
        lo = edge(); end = edge() if r.random() < .5 else wide(lo + by * r.randint(0, 30) + r.choice([0, 0, 0, 1, -1]))
        mid = lambda: edge() if r.random() < .3 else wide(lo + by * r.randint(0, 20) + r.randint(-1, 1))
        ops = {'<': '>', '<=': '>=', '>': '<', '>=': '<=', '!=': '!='}; op = r.choice(['!=', '!=', '<', '<='] if by > 0 else ['!=', '!=', '>', '>='])
        more = {'<': int.__lt__, '<=': int.__le__, '>': int.__gt__, '>=': int.__ge__, '!=': int.__ne__}[op]
        late = r.random() < .25; i, n = lo, 0                # late: the test is only at the end of a trip
        while n < 100 and (more(i, end) or (late and n == 0)): i = wide(i + by); n += 1
        num = lambda x: str(x) if r.random() < .4 else f'(str/to-i64 "{x}")'     # the second one is not known to the compiler
        test = lambda o, a, b: f'({o} {a} {b})' if r.random() < .8 else f'({ops[o]} {b} {a})'
        go = test(op, 'i', 'e'); off = num(wide(-lo)); body = []
        for _ in range(r.randint(1, 3)):
            c = test(r.choice(list(ops)[:4]), 'i', r.choice(['c', 'c', num(mid())])); k = r.random()
            body.append(f'(when {c} (set! u (far u (bit-and i 31))) (+= s 10))' if k < .3 else f'(when {c} (var j 0) (while (< j (+ 2 (bit-and i 7))) (+= s (* j i)) (inc! j)))' if k < .45
                        else f'(when {c} (inc! z))' if k < .55 else r.choice(['(+= s (bit-xor i 5))', '(set! z (bit-xor z i))', '(inc! s)']) if k < .7
                        else '(when (and (>= i 0) (< i (.len a))) (+= s (at a i)))' if k < .75 else '(when (< (+ i d) (.len b)) (+= s (at b (+ i d))))' if k < .8 else '(+= s (at b (+ i d)))' if k < .85 else '(+= s (at a i))' if k < .87
                        else '(set! (at a (+ i d)) (+ (at b (+ i d)) i))' if k < .92 else f'(when {c} (break))' if k < .96 else f'(when (= i c) (set! e {num(mid())}))')
        if n == 100 or '(set! e' in ' '.join(body): body.append('(inc! q) (when (> q 60) (break))')
        if late: loop = f'(while true {" ".join(body)} (+= i {by}) (unless {go} (break)))'
        else: loop = f'(while {go} {" ".join(body)} (+= i {by}))'
        if r.random() < .15 and by == 1 and n < 100:        # loops around loops
            loop = r.choice([f'(for [t 0 (+ 1 (bit-and k 7))] (for [j i e] (+= (at y (+ j d)) (* (at x t) (at x (+ j d))))))',
                             f'(for [t i e] (def g2 (at x (+ t d))) (for [j 0 6] (+= (at y j) (* g2 (at x (+ (+ t d) j))))))',
                             f'(for [t i e] (var v 0.25) (for [j 0 9] (when (> (* v v) 4.0) (break)) (set! v (- (+ (* v v) (* g 0.3)) (/ (as f64 (+ t d)) 8.0))) (inc! s)))'])
        return (f'(var i {num(lo)}) (var e {num(end)}) (def c {num(mid())}) (def d {off}) (var s 0) (var z 0) (var q 0) (var u 0.0) {loop} '
                + r.choice(['', '(println "i " i) ']) + '(println "u " u) (+ s (* z 1000003))')
    def ends(s, seed):                                     # a loop, and then a panic that needs values of the last trip
        old, s.r = s.r, random.Random(seed); r = s.r; kind = r.choice(['rows', 'rows', 'rows', 'sum', 'store', 'points', 'search', 'search'])
        vs = [(f'l{q}', *r.choice([('-1', f'(+ (* t {r.randint(1, 9)}) k)'), ('0.5', f'(* (as f64 t) {r.choice(["1.5", "g"])})'), ('false', '(< t 1000)'), ('k', 't'), ('-7', '(at o t)'),
              ('"none"', '(at ["a" "bc" "d"] (bit-and t 1))')])) for q in range(r.randint(1, 3))]
        sets = ' '.join(f'(set! {v} {e})' for v, _, e in vs); many = r.choice([str(r.randint(1, 20)), f'(+ {r.randint(0, 18)} (sys/argc))'])
        out = '(def o (new (Vec i64))) (for [i 0 200] (.push o (* i 3))) (def q (flts 40 5)) (def big (flts 500 7)) (def w (+ 9 (sys/argc))) (var s 0) '  # argc: nobody knows it before the program runs
        out += ''.join(f'(var {v} {e}) ' for v, e, _ in vs)
        if kind == 'rows': out += f'(for [t 0 {many}] {sets} (def z (at big (+ t 3))) (for [j 0 w] (set! (at q j) ({r.choice("+-")} (at q j) (* z (at big (+ (* t w) j)))))))'
        if kind == 'sum': out += f'(for [t 0 {r.choice([many, "100", "(* w 7)"])}] {sets} (+= s (at o t)))'
        if kind == 'store': out += f'(for [t 0 {r.choice([many, "100", "(* w 7)"])}] {sets} (set! (at o t) (+ t k)))'
        if kind == 'points':
            s.extra.append(f'(defn out{{i}} [c f64] -> i64 (var u 0.0) (for [e 0 {r.randint(20, 90)}] (set! u (+ (* u u) c (* u 0.125))) (when (> (* u u) 4.0) (return e))) 60)\n')
            out += f'(for [t 0 {r.choice([many, "100", "(* w 7)"])}] {sets} (+= s (out{{i}} (- (* (as f64 t) 0.05) 1.0))))'
        if kind == 'search':
            up = r.random() < .6; end = r.choice(['', '', f'({"<" if up else ">="} t {"o.len" if up else 0})']); go = f'({"<" if up else ">"} (at o t) {r.randint(40, 620)})'
            look = r.choice(['', '', '(def z [1 2 3]) (set! (at z 0) l9) (if (> k 1) (set! (at z 1) 4) (set! (at z 2) 5))', '(set! (at a 0) l9) (def unused (at a t))'])
            out += f'(var t (+ w {r.randint(-9, 9) if up else r.randint(99, 188)})) (def l9 (at o t)) {look} (while {f"(and {end} {go})" if end else go} {sets if r.random() < .7 else ""} ({"inc!" if up else "dec!"} t))'
            vs += [('l9',), ('t',)]
        show = ' " " '.join([v[0] for v in vs] + ['s', '(at q 1)', '(at o 1)'][:r.choice([1, 1, 3])])
        stop = f'(println {show}) (panic "end")' if r.random() < .3 else f'(panic (str {show}))' if r.random() < .7 else f'(def see (fn [h str] -> str (str h {show}))) (panic (see "end "))'
        if r.random() < .3: stop = f'(when {r.choice(["(> (at q 2) 0.5)", "(> s 40)"])} (println "between")) ' + stop
        s.r = old
        return out + (f' {stop} 0' if r.random() < .4 else f' (when {r.choice(["(> (at q 0) -1e9)", "(> s -5)", "(> (at q 0) 3.0)"])} {stop}) 1')
    def source(s):
        r = s.r; out = ['(defstruct Bod [px f64, py f64, pz f64, vx f64, vy f64, vz f64, m f64])\n(defstruct Acc [n i64, s i64, v (Vec i64), f f64])\n']; s.extra = []; calls = []
        for i in range(PER):
            b = r.choice([s.sums, s.sums, s.stores, s.stores, s.search, s.rows, s.points, s.bodies, s.split, s.pipes, s.pipes, s.fields, s.fields])()
            if i % 4 == 3: b = s.ends(b)                   # with its own random numbers: the other functions of a seed stay the same
            elif s.w.random() < .25: b = s.wraps()
            out += [e.replace('{i}', str(i)) for e in s.extra]; s.extra = []
            out.append(f'(defn f{i} [a (Vec i64), b (Vec i64), x (Vec f64), y (Vec f64), p Bytes, n i64, k i64, m i64, g f64] -> i64 {b.replace("{i}", str(i))})\n')
            la, lb, lx, ly, lp = (r.choice([0, 1, 2, 5, 8, 17, 33, 64, 100, 130]) for _ in range(5))
            same = ' (def b2 a)' if r.random() < .2 else ' (def b2 b)'
            same += ' (def y2 x)' if r.random() < .2 else ' (def y2 y)'
            n = r.choice([min(la, lb, lx, ly, lp), min(la, lx), r.randint(0, 60)])
            calls.append(f'(defn c{i} [] (def a (ints {la} {r.randint(1, 99)})) (def b (ints {lb} {r.randint(1, 99)})) (def x (flts {lx} {r.randint(1, 99)})) (def y (flts {ly} {r.randint(1, 99)}))'
                         f' (def p (byts {lp} {r.randint(1, 99)})){same} (println "f{i} " (f{i} a b2 x y2 p {n} {r.choice(["0", "1", "3", "12", "-1"])} {r.randint(0, 4)} {r.choice(["0.5", "1.5", "-2.0", "3.0"])}))'
                         f' (each [v a] (print v " ")) (each [v b] (print v " ")) (each [v x] (print v " ")) (each [v y] (print v " ")) (each [v p] (print v " ")) (println calls))\n')
        # one function in each run, so that a stop hides nothing
        main = '(defn main [] (def w (str/to-i64 (sys/arg 1))) ' + ' '.join(f'(when (= w {i}) (c{i}))' for i in range(PER)) + ')\n'
        return PRE + ''.join(out) + ''.join(calls) + main

PRE = '''(var calls 0)
(defn far [x f64, n i64] -> f64 (set! calls (+ (* calls 3) n 1)) (if (> n 100) (far (- x 1.0) (bit-and n 63)) (+ x (as f64 (bit-and calls 7)))))
(defn rnd [x i64] -> i64 (bit-and (+ (* x 1103515245) 12345) 2147483647))
(defn ints [n i64, seed i64] -> (Vec i64) (def v (new (Vec i64))) (var q seed) (for [i 0 n] (set! q (rnd q)) (.push v (- (% (>> q 8) 60) 12))) v)
(defn flts [n i64, seed i64] -> (Vec f64) (def v (new (Vec f64))) (var q seed) (for [i 0 n] (set! q (rnd q)) (.push v (/ (as f64 (- (% (>> q 8) 97) 40)) 8.0))) v)
(defn byts [n i64, seed i64] -> Bytes (def v (Bytes/zeroed n)) (var q seed) (for [i 0 n] (set! q (rnd q)) (set! (at v i) (% (>> q 8) (if (= (% seed 3) 0) 2 70)))) v)
'''

def one(d, i):
    src = G(random.Random(SEED * 1000003 + i)).source()
    p = f'{d}/p{i}.lun'; open(p, 'w').write(src)
    opt = ['--checked-arith'] if i % 2 else []
    for back, flag in (('own', '--release'), ('llvm', '--dev')):
        c = subprocess.run(['bin/lunula', 'build', *opt, flag, p, '-o', f'{d}/p{i}-{back}'], capture_output=True, text=True, env={**os.environ, 'LUNULA_BACKEND': back, 'LUNULA_CHECK': '1'})
        if c.returncode: sys.exit(f'build with {back} failed: {c.stderr[:600]}\nprogram {i} of seed {SEED}')
    stops = 0
    for f in range(PER):
        res = []
        for back in ('own', 'llvm'):
            try: q = subprocess.run([f'{d}/p{i}-{back}', str(f)], capture_output=True, text=True, timeout=20); res.append((q.returncode, q.stdout, no_calls(q.stderr)))
            except subprocess.TimeoutExpired: res.append(('time', '', ''))
        if res[0] != res[1]:
            keep = f'/tmp/lunula-loops-{SEED}-{i}.lun'; open(keep, 'w').write(src)
            sys.exit(f'DIFFERENT: function f{f} of {keep}\nown:  {str(res[0])[:700]}\nllvm: {str(res[1])[:700]}')
        stops += res[0][0] != 0
    for back in ('own', 'llvm'): os.remove(f'{d}/p{i}-{back}')
    return stops

def main():
    print(f'loops: {N} programs with {PER} functions, seed {SEED}', flush=True)
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(max(1, os.cpu_count() // 2)) as pool:
        try: res = list(pool.map(lambda i: one(d, i), range(N)))
        except BaseException: pool.shutdown(cancel_futures=True); raise
    print(f'ok: {N * PER} functions, {sum(res)} stopped with the same message, no difference')
if __name__ == '__main__': main()
