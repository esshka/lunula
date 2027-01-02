#!/usr/bin/env python3
"""std/regex against a small matcher that goes back, `re` of Python and RegExp of node, with random patterns; and its time."""
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import warnings

LUNULA = 'bin/lunula.exe' if sys.platform == 'win32' else 'bin/lunula'
ANSWER = r'''
(defn digit [c i64] -> i64 (if (>= c \a) (- c 87) (- c \0)))
(defn unhex [s str] -> str
  (def b (new StringBuilder 16))
  (for [i 0 (/ (.len s) 2)] (.push-byte b (+ (* (digit (at s (* i 2))) 16) (digit (at s (+ (* i 2) 1))))))
  (.finish b))
(defn show [m regex/Match] -> str :with [pure]
  (def out (new (Vec str)))
  (for [k 0 (.groups m)] (.push out (str (.start m k) "," (.end m k))))
  (str/join out " "))
(defn answer [line str] -> str :with [pure]
  (def w (str/split line 32))
  (def text (unhex (at w 1)))
  (match (regex/compile (unhex (at w 0)))
    ((Err e) (str "error " e))
    ((Ok re)
     (def all (.find-all re text)) (def out (new (Vec str)))
     (each [m all] (.push out (show m)))
     (assert= (.test re text) (> all.len 0))
     (assert= (match (.find re text) ((Some m) (show m)) (None "")) (if (> all.len 0) (at out 0) ""))
     (assert= (.replace re text "<>") (str/join (.split re text) "<>"))
     (str (str/join out ";") "|" (enc/hex (Bytes/from-str (str/join (.split re text) "\xff")))))))
'''
STDIN = r'''
(defn main []
  (def input (fs/stdin))
  (loop
    (match (.line input)
      ((Ok line) (match line ((Some s) (println (answer s))) (None (return))))
      ((Err e) (panic (str e))))))
'''
TIME = r'''
(defn text-of [n i64] -> str (def b (new StringBuilder n)) (for [i 0 n] (.push-byte b \a)) (.finish b))
(defn run [what i64, re regex/Regex, text str] -> i64 :with [pure]
  (cond ((= what 0) (if (.test re text) 1 0))
        ((= what 1) (match (.find re text) ((Some m) (.end m 0)) (None 0)))
        ((= what 2) (.len (.find-all re text)))
        ((= what 3) (.len (.replace re text "b")))
        (else (.len (.split re text)))))
(extern clock [] -> i64)
(defn now [] -> f64                                        ; ms of processor time: the tests of CI share a computer, and a pause is not our work
  (if-target windows (/ (as f64 (time/now-ns)) 1000000.0) (/ (as f64 (clock)) 1000.0)))
(defn main []
  (each [p ["(a+)+b" "(a*)*b" "a+b|a" "a.*Z|a" "(a.*Z)|(a)" "(.*)(.*)x|a{20}"]]
    (def re (match (regex/compile p) ((Ok re) re) ((Err e) (panic (str e)))))
    (for [what 0 5]
      (def texts [(text-of 10000) (text-of 50000) (text-of 200000)])
      (def runs [1 4 1])                                   ; the same work for the last two
      (def best [1000000000.0 1000000000.0 1000000000.0])
      (for [i 0 10]
        (each [k text texts]
          (def wall (time/now-ns)) (def start (now))
          (for [r 0 (at runs k)] (ignore (run what re text)))
          (def ms (if (= k 0) (time/ms-since wall) (- (now) start))) ; the first one has a limit in real time
          (set! (at best k) (min (at best k) (/ ms (as f64 (at runs k)))))))
      (println p " " what " " (at best 0) " " (at best 1) " " (at best 2)))))
'''
NODE = r'''
const cases = JSON.parse(require('fs').readFileSync(0, 'latin1'));
console.log(JSON.stringify(cases.map(([p, t]) => [...t.matchAll(new RegExp(p, 'g'))].map(m => [m.index, m.index + m[0].length]))));
'''
warnings.simplefilter('ignore')                              # Python warns about `[[`
rng = random.Random(1968)
LETTERS = b'abc\n'


class Slow(Exception):
    pass


class Model:
    """Try the choices in order and go back after a failure. Short, obvious and slow."""
    def __init__(self, tree, groups, text):
        self.tree, self.groups, self.text, self.steps = tree, groups, text, 0

    def ways(self, t, i, g):
        """Each (end, groups) of the tree t from the place i, the preferred one first."""
        self.steps += 1
        if self.steps > 20000:
            raise Slow
        kind = t[0]
        if kind == 'set':
            if i < len(self.text) and self.text[i] in t[1]:
                yield i + 1, g
        elif kind == 'start':
            if i == 0:
                yield i, g
        elif kind == 'end':
            if i == len(self.text):
                yield i, g
        elif kind == 'group':
            for j, h in self.ways(t[2], i, g):
                yield j, h[:t[1]] + ((i, j),) + h[t[1] + 1:]
        elif kind == 'or':
            for part in t[1]:
                yield from self.ways(part, i, g)
        elif kind == 'seq':
            yield from self.sequence(t[1], i, g)
        else:
            yield from self.rounds(t, 0, i, g)

    def sequence(self, parts, i, g):
        if not parts:
            yield i, g
            return
        for j, h in self.ways(parts[0], i, g):
            yield from self.sequence(parts[1:], j, h)

    def rounds(self, t, done, i, g):
        _, least, most, part = t
        if most is None or done < most:
            for j, h in self.ways(part, i, g):
                if done < least or j > i:                    # an optional round needs some text
                    yield from self.rounds(t, done + 1, j, h)
        if done >= least:
            yield i, g

    def all(self):
        i, out = 0, []
        while i <= len(self.text):
            first = next(self.ways(self.tree, i, ((-1, -1),) * self.groups), None)
            if first:
                out.append(((i, first[0]),) + first[1][1:])
            i = max(first[0], i + 1) if first else i + 1
        return out


class Maker:
    """A random pattern, as text and as a tree, so that the model needs no parser. `plain`: no repeated part can be empty."""
    def __init__(self):
        self.groups, self.plain = 1, True

    def choice(self, depth):
        parts = [self.sequence(depth) for _ in range(rng.choice([1, 1, 1, 2, 2, 3]))]
        return '|'.join(p[0] for p in parts), ('or', [p[1] for p in parts]), any(p[2] for p in parts)

    def sequence(self, depth):
        parts = [self.part(depth) for _ in range(rng.choice([0, 1, 1, 2, 2, 3]))]
        return ''.join(p[0] for p in parts), ('seq', [p[1] for p in parts]), all(p[2] for p in parts)

    def part(self, depth):
        r = rng.random()
        if r < 0.05:
            return '^', ('start',), True
        if r < 0.1:
            return '$', ('end',), True
        if depth and r < 0.5:
            k = self.groups
            self.groups += 1
            text, tree, empty = self.choice(depth - 1)
            text, tree = f'({text})', ('group', k, tree)
        else:
            text, tree = self.single()
            empty = False
        if rng.random() < 0.5:
            return text, tree, empty
        least, most, sign = rng.choice([(0, None, '*'), (0, None, '*'), (1, None, '+'), (1, None, '+'), (0, 1, '?'), (0, 1, '?'), (2, 2, '{2}'),
                                        (1, 3, '{1,3}'), (0, 2, '{0,2}'), (2, None, '{2,}'), (0, 0, '{0}'), (0, None, '{0,}')])
        self.plain = self.plain and not empty
        return text + sign, ('repeat', least, most, tree), empty or least == 0

    def single(self):
        r = rng.random()
        if r < 0.6:
            c = rng.choice('abc')
            return c, ('set', c.encode())
        if r < 0.7:
            return '.', ('set', b'abc')
        text, members = rng.choice([('[ab]', b'ab'), ('[^a]', b'bc\n'), ('[b-c]', b'bc'), (r'\w', b'abc'), (r'\s', b'\n'), (r'[^\s\x61]', b'bc'), (r'\n', b'\n')])
        return text, ('set', members)


def line(pattern, text):
    return f'{pattern.encode().hex()} {text.hex()}'


def ask(exe, lines):
    r = subprocess.run([exe], input='\n'.join(lines) + '\n', capture_output=True, text=True, timeout=300)
    got = r.stdout.splitlines()
    assert r.returncode == 0 and len(got) == len(lines), (lines[len(got):len(got) + 1], r.stderr[-500:])
    return got


def form(matches, text):
    pieces, at = [], 0
    for m in matches:
        pieces.append(text[at:m[0][0]])
        at = m[0][1]
    return ';'.join(' '.join(f'{a},{b}' for a, b in m) for m in matches) + '|' + b'\xff'.join(pieces + [text[at:]]).hex()


def python_all(pattern, groups, text):
    """After an empty match, `finditer` tries the same place again. We and node go on one byte later."""
    known, at, out = re.compile(pattern.replace('$', r'\Z').encode()), 0, []
    while at <= len(text) and (m := known.search(text, at)):
        out.append(tuple(m.span(k) for k in range(groups)))
        at = max(m.end(), m.start() + 1)
    return out


def compare(exe, rounds):
    cases, python, slow = [], 0, 0
    while len(cases) < rounds:
        maker = Maker()
        pattern, tree, _ = maker.choice(rng.randrange(4))
        text = bytes(rng.choice(LETTERS) for _ in range(rng.randrange(9)))
        try:
            want = Model(tree, maker.groups, text).all()
        except Slow:
            slow += 1
            continue
        if maker.plain:                                      # Python gives rounds without text another meaning, and `$` too
            python += 1
            other = python_all(pattern, maker.groups, text)
            assert other == want, ('the model and Python differ', pattern, text, want, other)
        cases.append((pattern, text, want))
    got = ask(exe, [line(p, t) for p, t, _ in cases])
    for (pattern, text, want), answer in zip(cases, got):
        assert answer == form(want, text), (pattern, text, want, answer)
    # A group starts again in each round of node, so only the places of the matches are compared.
    r = subprocess.run(['node', '-e', NODE], input=json.dumps([[p, t.decode()] for p, t, _ in cases]), capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-500:]
    for (pattern, text, want), other in zip(cases, json.loads(r.stdout)):
        assert [list(m[0]) for m in want] == other, ('node differs', pattern, text, want, other)
    print(f'{len(cases)} random patterns: the same as the model and node, {python} the same as Python, {slow} too slow for the model')
    return cases


def damaged(exe, cases):
    """Any text is a pattern or an error with a place in it, and never a crash."""
    signs = r'ab01,{}[]()|*+?^$.\-dx'
    patterns = [''.join(rng.choice(signs) for _ in range(rng.randrange(12))) for _ in range(len(cases))]
    got = ask(exe, [line(p, b'ab01') for p in patterns])
    good = 0
    for pattern, answer in zip(patterns, got):
        place = re.match(r'error byte (\d+): .', answer)
        assert place and int(place[1]) <= len(pattern) or not answer.startswith('error'), (pattern, answer)
        good += not place
        if not place:                                        # we are stricter than Python
            try:
                re.compile(pattern)
            except re.error as e:
                raise AssertionError(('Python refuses it', pattern, str(e)))
    print(f'{len(patterns)} random texts as patterns: {good} are patterns')


def same_as_wasm(exe, folder, cases):
    lines = [line(p, t) for p, t, _ in cases[:300]] + [line('a{2', b''), line('[z-a]', b'')]
    source = os.path.join(folder, 'wasm.lun')
    with open(source, 'w') as f:
        f.write(ANSWER + '(defn main [] (each [s [' + '\n'.join(f'"{s}"' for s in lines) + ']] (println (answer s))))')
    subprocess.run([LUNULA, 'build', '--target', 'wasm32', source, '-o', source + '.wasm'], check=True)
    r = subprocess.run(['node', 'tests/run-wasm.mjs', source + '.wasm'], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and r.stdout.splitlines() == ask(exe, lines), r.stderr[-500:]
    print(len(lines), 'answers are the same as wasm')


def measure(folder):
    source = os.path.join(folder, 'time.lun')
    with open(source, 'w') as f:
        f.write(TIME)
    out = subprocess.run([LUNULA, 'run', source], capture_output=True, text=True, timeout=300, check=True).stdout
    for row in out.splitlines():
        pattern, what, *times = row.split(' ')
        short, middle, long = map(float, times)
        what = ['test', 'find', 'find-all', 'replace', 'split'][int(what)]
        print(f'  {pattern:16} {what:9} {short:8.2f} {middle:8.2f} {long:8.2f} ms for 10,000, 50,000 and 200,000 letters')
        assert short < 100, (pattern, what, short)
        assert long < 10 * max(middle, 1), (pattern, what, middle, long)  # 4 times the text; the square would be 16 times


with tempfile.TemporaryDirectory() as folder:
    source, program = os.path.join(folder, 'answer.lun'), os.path.join(folder, 'answer.exe')
    with open(source, 'w') as f:
        f.write(ANSWER + STDIN)
    subprocess.run([LUNULA, 'build', '--checked-arith', source, '-o', program], check=True)
    cases = compare(program, int(sys.argv[1]) if len(sys.argv) > 1 else 5000)
    damaged(program, cases)
    same_as_wasm(program, folder, cases)
    measure(folder)
