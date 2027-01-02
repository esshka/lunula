#!/usr/bin/env python3
"""Warnings name the exact source token, give advice and can be silenced one at a time."""
import subprocess
import tempfile
from pathlib import Path


def run(command, *paths):
    return subprocess.run(['bin/lunula', command, *paths], capture_output=True, text=True)


def lint(source, *warnings):
    path.write_text(source)
    result = run('lint', path)
    assert result.returncode == int(bool(warnings)) and not result.stdout, result
    lines = result.stderr.splitlines()
    for place, rule, advice in warnings:
        prefix = f'{path}:{place}: warning[{rule}]: '
        found = [line for line in lines if line.startswith(prefix) and advice in line]
        assert len(found) == 1, (prefix, advice, lines)
        lines.remove(found[0])
    assert not lines, lines


with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / 'main.lun'
    cases = [
        ('unused-local', '(defn main []\n  (def x 1))', '2:8', 'remove'),
        ('unused-function', '(defn- dead [] (dead))\n(defn main [])', '1:8', 'remove'),
        ('unused-import', '(use std/math :as m)\n(defn main [])', '1:6', 'remove'),
        ('never-mutated', '(defn main []\n  (var x 1) (println x))', '2:8', 'def'),
        ('never-mutated', '(defn main []\n  (let [mut y 2] (println y)))', '2:13', 'mut'),
        ('unreachable', '(defn main [] (return)\n  (println 1))', '2:3', 'remove'),
        ('unreachable', '(defn main [] (panic "stop")\n  (println 2))', '2:3', 'remove'),
        ('constant-condition', '(defn main []\n  (if (< 3 2) (println 3)))', '2:7', 'false'),
        ('shadow', '(defn f [x i64]\n  (let [x (+ x 1)] (println x)))', '2:9', 'rename'),
    ]
    for rule, source, place, advice in cases:
        lint(source, (place, rule, advice))
        check = run('check', path)
        assert (check.returncode, check.stdout, check.stderr) == (0, 'ok\n', ''), check
        lines = source.splitlines()
        lines[int(place.split(':')[0]) - 1] += f' ; lint: allow {rule}'
        lint('\n'.join(lines))

    # A function can be called through a value, a macro, a test or another module.
    lint('''(use std/str :as s)
(defn- length [x str] -> i64 (s/len x))
(defn exported [] -> (fn [str] i64) length)
(defn- called [] (println "ok"))
(defmacro run [] `(called))
(deftest "works" (run))''')
    lint('''(use std/str [len trim])
(defn main [] (println (len "abc")))''', ('1:19', 'unused-import', 'trim'))
    lint('''(use std/str [len])
(defn main [] (def len 3) (println len))''', ('1:15', 'unused-import', 'len'))
    lint('''(use std/os :as sysinfo)
(defn describe [e sysinfo/Error] -> str e.text)''')

    # Each branch has its own scope. A capture, field read or deferred use counts.
    lint('''(defstruct Pair [x i64, y i64])
(defn f [b bool]
  (def p (Pair 1 2))
  (def x p.x)
  (def g (fn [] -> i64 x))
  (defer (println (g)))
  (if b (do (def a 1) (println a)) (do (def a 2) (println a)))
  (when b (return))
  (while true (break))
  (if b (panic "stop"))
  (println b))''')
    lint('''(defn main []
  (def x 1)
  (do (def x 2) (println x)))''',
         ('2:8', 'unused-local', 'x'), ('3:12', 'shadow', 'x'))
    lint('''(defn main []
  (var a 1) (var b 2)
  (swap! a b)
  (let [mut c a] (+= c b) (dec! c) (println c))
  (set! a 0) (inc! b) (println a b))''')
    lint('''(defn main []
  (var x 1) (set! x 3))''', ('2:8', 'unused-local', 'x'))
    lint('''(defn f [b bool]
  (var flag false) (set! flag b)
  (if flag (println flag))
  (if (= (sys/argc) (sys/argc)) (println b))
  (def always (= (+ 2 3) 5))
  (when always (println "yes")))''', ('6:9', 'constant-condition', 'true'))
    lint('''(defn f [n f64]
  (if (= n n) (println n))
  (if (< n 2.0) (println 1)))''')
    lint('''(defn main []
  (def _unused 2)
  #_(def gone 3)
  (println "line one
line two")
  (var n 1) ; lint: allow unused-local
  (def s "; lint: allow unused-local")
  (def x 2) #| ; lint: allow unused-local |#
  (def y 3) ; lint: allow unused-local-more
  (def z 4) ; lint: allow unused-local
  (def w 5))''',
         ('6:8', 'never-mutated', 'n'), ('7:8', 'unused-local', 's'),
         ('8:8', 'unused-local', 'x'), ('9:8', 'unused-local', 'y'),
         ('11:8', 'unused-local', 'w'))

    other = path.with_name('helper.lun')
    other.write_text('(defn- helper [] (println 1))')
    lint('(include "helper.lun")\n(defn main [] (helper))')
    assert run('lint', directory).returncode == 0
    other.write_text('(defn- helper [] (def unused 1))')
    result = run('lint', directory, path)
    assert result.returncode == 1 and result.stderr.count('warning[') == 1, result
    assert f'{other}:1:23: warning[unused-local]' in result.stderr, result

    for args, message in [((), 'missing input'), (('--bad',), 'unknown option'),
                          ((path.with_name('missing.lun'),), 'cannot read')]:
        result = run('lint', *args)
        assert result.returncode == 1 and message in result.stderr, result
    for source, code in [('(', 'syntax'), ('(include "main.lun")', 'circular_include')]:
        path.write_text(source)
        result = run('lint', path)
        assert result.returncode == 1 and f'error[{code}]' in result.stderr, result

    lint('''(defstruct Token [id i64])
(impl Token (defn drop [self] (println self.id)))
(defn acquire [] -> Token (Token 0))
(defn main [] (def hold (acquire)) (def other (Token 2)) (println "use"))''')
    lint('''(defstruct Point [x i64])
(defn main [] (def dead (Point 1)))''', ('2:20', 'unused-local', 'dead'))
    lint('''(defmacro bump [place] `(inc! ~place))
(defn main [] (var n 1) (bump n) (println n))''')
    lint('''(def enabled false)
(defn check-it [n i64]
  (if enabled (println 0))
  (if (>= n n) (println 1)))''',
         ('3:7', 'constant-condition', 'false'), ('4:7', 'constant-condition', 'true'))
    lint('''(do (defstruct Point [x i64])
    (defn make-point [] -> Point (Point 1))
    (defn main [] (def dead (make-point))))''', ('3:24', 'unused-local', 'dead'))

    # Changing a field leaves the binding intact. Branches and closures keep distinct scopes.
    lint('''(defstruct Box [n i64])
(defn f [x i64]
  (var b (Box x))
  (set! b.n 2)
  (def inc (fn [x i64] -> i64 (+ x b.n)))
  (println (inc x)))''', ('3:8', 'never-mutated', 'b'), ('5:17', 'shadow', 'x'))
    lint('''(defn f [n (Option i64)]
  (match n ((Some v) (println v)) (None (return)))
  (cond ((= (sys/argc) 1) (return)) (else (println n))))''')
    lint('''(defn f [n bool]
  (when n (return)
    (println "dead"))
  (println "live"))''', ('3:5', 'unreachable', 'remove'))
    lint('''(defn- (first-item T) [v (Vec T)] -> T (at v 0))
(defn main [] (println (first-item [1])))''')
    lint('''(defn main []
  (println "é") (def x 1))''', ('2:22', 'unused-local', 'x'))


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    common, a, b = (root / name for name in ('common.lun', 'a.lun', 'b.lun'))
    common.write_text('(defn- helper [] (println 1))')
    a.write_text('(include "common.lun") (defn main [] (helper))')
    b.write_text('(include "common.lun") (defn main [] (println 2))')
    for paths in [(root,), (b, a), (a, b)]:
        result = run('lint', *paths)
        assert (result.returncode, result.stdout, result.stderr) == (0, '', ''), result
    a.write_text(b.read_text())
    # A reference to a different declaration with the same name cannot rescue this one.
    (root / 'other.lun').write_text('(defn- helper []) (defn main [] (helper))')
    result = run('lint', root)
    assert result.returncode == 1 and result.stderr.count('warning[') == 1, result
    assert f'{common}:1:8: warning[unused-function]' in result.stderr, result


with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / 'main.lun'
    res = path.with_name('res.lun')
    res.write_text('''(defstruct Token [id i64])
(impl Token
  (defn new [id i64] -> Token (Token id))
  (defn drop [self] (println "drop " self.id)))
(defn acquire [] -> Token (Token 7))
(defn number [] -> i64 3)
(defstruct Point [x i64])''')
    for use, init, value in [('res', '(res/acquire)', 7), ('res', '(new res/Token 1)', 1),
                             ('res :as r', '(r/Token 2)', 2), ('res [acquire]', '(acquire)', 7),
                             ('res [Token]', '(new Token 4)', 4)]:
        source = f'(use {use})\n(defn main [] (def hold {init}) (println "work"))'
        path.write_text(source)
        result = run('run', path)
        assert (result.returncode, result.stdout) == (0, f'work\ndrop {value}\n'), result
        lint(source)
        result = run('lint', directory)
        assert (result.returncode, result.stderr) == (0, ''), result
    for init in ['(res/number)', '(res/Point 1)']:
        lint(f'(use res)\n(defn main [] (def dead {init}))', ('2:20', 'unused-local', 'dead'))

    ops = path.with_name('ops.lun')
    bump = '(defmacro bump [p] `(inc! ~p))'
    ops.write_text(bump + '\n(defn read [n i64] (println n))')
    for header, call in [('(use ops)', 'ops/bump'), ('(use ops [bump])', 'bump'),
                         ('(use ops :as o)', 'o/bump'),
                         (bump + '\n(defmacro bump2 [p] `(bump ~p))', 'bump2'),
                         ('(defmacro last-one [& xs] `(inc! ~(first xs)))', 'last-one')]:
        source = f'{header}\n(defn main [] (var n 1) ({call} n) (println n))'
        path.write_text(source)
        result = run('run', path)
        assert (result.returncode, result.stdout) == (0, '2\n'), result
        lint(source)
        result = run('lint', directory)
        assert (result.returncode, result.stderr) == (0, ''), result
    lint('(use ops)\n(defn main [] (var n 1) (ops/read n))', ('2:20', 'never-mutated', 'n'))
    lint('''(defmacro display [x] `(println ~x))
(defn main [] (var n 1) (display n))''', ('2:20', 'never-mutated', 'n'))
    lint('''(defmacro assign [target value] `(set! ~target ~value))
(defn main []
  (var x 0) (var y 1)
  (assign x y) (println x))''', ('3:18', 'never-mutated', 'y'))
    lint('''(use res)
(defstruct Wrapper [inner res/Token])
(defn main [] (def hold (Wrapper (res/acquire))) (println "work"))''')
    lint('''(defstruct Pair [a Res, b Res])
(defstruct Res [n i64])
(impl Res (defn drop [self] (println self.n)))
(defn pair [] -> Pair (Pair (Res 1) (Res 2)))
(defn main [] (def hold (pair)) (println "work"))''')
