#!/usr/bin/env python3
"""std/derive: tests/derive.lun with each target, what `derive` must refuse, and `fields` in macros of a program."""
import os, re, subprocess, sys, tempfile
L = os.path.abspath('bin/lunula'); fails = count = 0
USE = '(use std/derive [derive])\n'

def check(ok, what, out):
    global fails, count; count += 1
    if not ok: fails += 1; print(f'  FAIL {what}\n{out[:3000]}')
def run(*cmd, **env):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, input=env.pop('stdin', ''), env={**os.environ, **env})
    return r.returncode, r.stdout

with tempfile.TemporaryDirectory() as d:
    def program(src): open(f'{d}/p.lun', 'w').write(src); return f'{d}/p.lun'

    # one program, the same text from each backend and from wasm, and no value is lost
    rc, want = run(L, 'run', 'tests/derive.lun')
    check(rc == 0 and want.endswith('derive ok\n'), 'tests/derive.lun', want)
    for env in ({'LUNULA_BACKEND': 'llvm'}, {'LUNULA_HEAP': 'check'}):
        rc, out = run(L, 'run', 'tests/derive.lun', **env); check((rc, out) == (0, want), f'tests/derive.lun with {env}', out)
        rc, out = run(L, 'build', '--target', 'wasm32', 'tests/derive.lun', '-o', f'{d}/w.wasm', **env); check(rc == 0, 'the build for wasm', out)
        rc, out = run('node', 'tests/run-wasm.mjs', f'{d}/w.wasm'); check((rc, out) == (0, want), f'tests/derive.lun as wasm with {env}', out)

    open(f'{d}/m.lun', 'w').write('(defstruct (Box T) [item T])\n(impl (Box T) (defn get [self] -> T self.item))')

    def refused(what, src, *texts, code='macro_error'):
        """the program does not compile, and the first error is this one, in the line of `derive`"""
        rc, out = run(L, 'check', program(USE + src))
        line = next(i for i, s in enumerate((USE + src).split('\n'), 1) if '(derive ' in s)
        first = out.split('\n')[0]
        check(rc != 0 and f':{line}:' in first and f'error[{code}]' in first and all(t in first for t in texts), what, out)
    bad = '(defstruct Bad [ok i64, run {}])\n(derive Bad [{}])\n(defn main [])'
    for op, method in (('=', '='), ('show', 'show'), ('copy', 'copy'), ('json', 'write-json')):
        for t, part in (('(fn [i64] bool)',) * 2, ('Ptr',) * 2, ('Bytes', 'core/Bytes'), ('(Vec (fn [i64] bool))', '(fn [i64] bool)'), ('(Map str Ptr)', 'Ptr'),
                        ('(Option (Vec (Option Ptr)))', 'Ptr'), ('(Weak Bad)', '(core/Weak main/Bad)')):
            refused(f'{op} of {t}', bad.format(t, op), 'field `run` of main/Bad', f'{part} has no method `{method}`')
    refused('a struct without derive', '(defstruct In [x i64])\n(defstruct Out [a i64, in In])\n(derive Out [show])\n(defn main [])', 'field `in` of main/Out', 'main/In has no method `show`')
    refused('only one direction of JSON', '(defstruct In [x i64])\n(impl In (defn write-json [self, out StringBuilder]))\n(defstruct Out [in In])\n(derive Out [json])\n(defn main [])',
            'field `in` of main/Out', 'main/In has no method `read-json`')
    refused('a variant', '(defenum E A (B i64 Ptr))\n(derive E [=])\n(defn main [])', 'variant `B` of main/E', 'Ptr has no method `=`')
    refused('a type argument', '(defstruct (Box T) [item T])\n(derive (Box T) [=])\n(defn main [] (println (.= (Box (raw/null)) (Box (raw/null)))))', 'field `item` of (main/Box Ptr)')
    refused('a copy of a thing that must be released one time', '(defstruct File [fd i64])\n(impl File (defn drop [self] (println "close")))\n(derive File [copy])\n(defn main [])', 'main/File has a `drop`')
    refused('no such thing', '(defstruct A [x i64])\n(derive A [hash])\n(defn main [])', 'derive knows =, show, copy and json, not hash')
    refused('no list', '(defstruct A [x i64])\n(derive A json)\n(defn main [])', 'expected (derive Type')
    refused('another name of a type', '(defstruct A [x i64])\n(deftype B A)\n(derive B [=])\n(defn main [])', '`B` is another name for main/A')
    refused('derive in front of the type', '(derive A [=])\n(defstruct A [x i64])\n(defn main [])', 'unknown type `A`', code='undefined_type')
    refused('a generic type without its parameters', '(defstruct (Box T) [item T])\n(derive Box [=])\n(defn main [])', 'takes 1 type argument', code='type_arity')

    def prints(what, src, want):
        rc, out = run(L, 'run', program(src)); check((rc, out.strip()) == (0, want), what, out)
    COLUMNS = '''(defmacro columns [T name]
  `(def ~name [~@(map (fn [p] (str (first p) " " (second p))) (second (fields ~T)))]))\n'''.replace('~T', 'T')
    SHOW = "(defmacro shape [T] (str (fields T)))\n"
    prints('fields in a macro at the top level', COLUMNS + '(defstruct Row [id i64, tags (Vec str)])\n(columns Row ROW)\n(defn main [] (println (str/join ROW ", ")))', 'id i64, tags (core/Vec str)')
    prints('fields of a type that comes later', SHOW + '(defn main [] (println (shape E)))\n(defenum E A (B i64 (Option E)))\n(impl E (defn f [self]))',
           '(main/E ((main/E/A) (main/E/B i64 (core/Option main/E))) ([f main/E.f]))')
    prints('fields of a type argument', SHOW + '(defstruct (P T) [x T])\n(defn (f T) [x T] -> str (shape (P T)))\n(defn main [] (println (f 1) (f "") (shape f64) (shape (fn [i64] void))))',
           '((main/P i64) ([x i64]) ())((main/P str) ([x str]) ())(f64 () ())((fn [i64] void) () ())')
    prints('strict, and a name with a backslash', USE + '(defstruct A [a\\b i64])\n(derive A [json])\n(defn main [] (match (A/from-json (.to-json (A 1))) ((Ok a) (println (.to-json a))) ((Err e) (println e))))', '{"a\\\\b":1}')
    rc, out = run(L, 'check', program(COLUMNS + '(columns Row ROW)\n(defstruct Row [id i64])\n(defn main [])'))
    check(rc != 0 and 'undefined_type' in out and 'p.lun:3 runs before the rest of the file is read' in out, 'fields at the top level, in front of the type', out)
    rc, out = run(L, 'check', program(COLUMNS + '(defstruct Row [id Id])\n(columns Row ROW)\n(defstruct Id [x i64])\n(defn main [])'))
    check(rc != 0 and 'unknown type `Id`' in out and 'p.lun:4 runs before the rest of the file is read' in out and 'too late' not in out, 'fields at the top level, in front of the type of a field', out)

    rc, out = run(L, 'check', program(COLUMNS + '(defstruct Row [id (Vec i64)])\n(columns Row ROW)\n(defstruct (Vec T) [mine T])\n(defn main [])'))
    check(rc != 0 and 'p.lun:5:' in out and '`main/Vec` comes too late' in out, 'a type with the name of one that `fields` gave before', out)
    prints('inst with a method of another module', USE + "(use m)\n(defmacro ask [T x] (let [t (first (fields T)) f (second (first (nth (fields T) 2)))] `((inst ~f ~@(rest t)) ~x)))\n(defn main [] (println (ask (m/Box i64) (m/Box 5))))", '5')

    pair = USE + '(defenum E A (B i64 str))\n(derive E [= show copy json])\n(defstruct (P T) [x T, e (Vec E)])\n(derive (P T) [= show copy json])\n(defn f [p (P i64)] -> str (.to-json (.copy p)))\n(defn main [])'
    rc, out = run(L, 'expand', program(pair)); check(rc == 0 and 'error' not in out and '(main/E/B' in out, 'lunula expand', out)
    rc, out = run(L, 'check', '--strict', program(pair)); check(rc == 0, 'no check is left in the code that derive writes', out)
    rc, out = run(L, 'repl', stdin='(use std/derive [derive])\n(defstruct A [x i64])\n(derive A [show])\n(A 7)\n:q\n'); check('(A :x 7)' in out, 'derive in the REPL', out)
print(f'{count} checks of derive, {fails} failed')
sys.exit(fails != 0)
