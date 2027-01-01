#!/usr/bin/env python3
"""lunula lsp: a small editor speaks the protocol with the server: errors, definitions, types, names, and messages that are wrong."""
import json, os, queue, random, subprocess, sys, tempfile, threading, time, urllib.parse
L = os.path.abspath('bin/lunula'); fails = 0
WAIT = 60                                                  # seconds; other tests run at the same time

def fail(msg):
    global fails; fails += 1; print('  FAIL', msg)
def want(name, got, expected):
    if got != expected: fail(f'{name}:\n    got  {got}\n    want {expected}')

class Editor:
    """`docs` has the texts of the editor. A place is `mark` in a text: the cursor goes to the character after `|`."""
    def __init__(s, folder, command=L, cwd='/'):
        s.dir, s.docs, s.shown, s.n = folder, {}, {}, 0
        s.p = subprocess.Popen([command, 'lsp'], cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        s.q = queue.Queue(); threading.Thread(target=s.listen, daemon=True).start()
        s.ask('initialize', {'processId': None, 'rootUri': s.uri(''), 'capabilities': {}}); s.tell('initialized', {})
    def listen(s):
        while True:
            size = 0
            while (h := s.p.stdout.readline()) not in (b'\r\n', b''): size = int(h.split(b':')[1])
            if not h: s.q.put(None); return
            s.q.put(json.loads(s.p.stdout.read(size).decode('utf-8')))
    def uri(s, name): return 'file://' + urllib.parse.quote(f'{s.dir}/{name}')
    def raw(s, data): s.p.stdin.write(data); s.p.stdin.flush()
    def send(s, m): b = json.dumps(m, ensure_ascii=False).encode(); s.raw(b'Content-Length: %d\r\n\r\n' % len(b) + b)
    def tell(s, method, params): s.send({'jsonrpc': '2.0', 'method': method, 'params': params})
    def next(s, wait=WAIT):
        m = s.q.get(timeout=wait)
        if m is None: raise SystemExit('  FAIL the server ended')
        if m.get('method') == 'textDocument/publishDiagnostics': s.shown[m['params']['uri']] = m['params']['diagnostics']
        return m
    def ask(s, method, params):
        s.n += 1; s.send({'jsonrpc': '2.0', 'id': s.n, 'method': method, 'params': params})
        while (m := s.next()).get('id') != s.n: pass
        return m['result'] if 'result' in m else m['error']
    def next_error(s):                                     # the errors of an earlier change can come first
        while 'error' not in (m := s.next()): pass
        return m['error']['code']
    def open(s, name, text): s.docs[name] = text; s.tell('textDocument/didOpen', {'textDocument': {'uri': s.uri(name), 'languageId': 'lunula', 'version': 1, 'text': text}})
    def change(s, name, text): s.docs[name] = text; s.tell('textDocument/didChange', {'textDocument': {'uri': s.uri(name), 'version': 2}, 'contentChanges': [{'text': text}]})
    def close(s, name): del s.docs[name]; s.tell('textDocument/didClose', {'textDocument': {'uri': s.uri(name)}})
    def errors(s, label, name, expected):
        """wait until the editor shows these errors in a file: [code, the marked text]"""
        end = time.time() + WAIT
        while s.uri(name) not in s.shown or s.now(name) != expected:
            try: s.next(max(end - time.time(), .01))
            except queue.Empty: return want(label, s.now(name), expected)
    def text(s, name): return s.docs[name] if name in s.docs else open(f'{s.dir}/{name}', errors='replace').read() if os.path.exists(f'{s.dir}/{name}') else ''
    def now(s, name): return [(d['code'], cut(s.text(name), d['range'])) for d in s.shown.get(s.uri(name), [])]
    def at(s, method, name, mark):
        i = s.docs[name].index(mark.replace('|', '')) + mark.index('|')
        head = s.docs[name][:i].split('\n')
        return s.ask('textDocument/' + method, {'textDocument': {'uri': s.uri(name)}, 'position': {'line': len(head) - 1, 'character': units(head[-1])}})
    def hover(s, name, mark): r = s.at('hover', name, mark); return r and r['contents']['value']
    def definition(s, name, mark):
        """file:line and the marked text"""
        r = s.at('definition', name, mark)
        if not r: return None
        name = os.path.relpath(urllib.parse.unquote(r['uri'][7:]), s.dir)
        return f"{name}:{r['range']['start']['line'] + 1}", cut(s.text(name), r['range'])
    def complete(s, name, mark): return {i['label']: i for i in s.at('completion', name, mark)}

def units(t): return len(t.encode('utf-16-le')) // 2
def cut(text, r):
    line = (text.split('\n') + [''] * 99)[r['start']['line']].encode('utf-16-le')
    return line[r['start']['character'] * 2:r['end']['character'] * 2].decode('utf-16-le')

SHAPES = '''(defstruct Rect [w i64, h i64])
(impl Rect
  (defn area [self] -> i64 :ensures (>= result 0) (max 0 (* self.w self.h)))
  (defn wide? [self] -> bool (> self.w self.h)))
(defenum Shape (Box Rect) Empty)
(defmacro twice [x] `(* 2 ~x))
(defn- hidden [] -> i64 1)
(defn square [n i64] -> Rect :requires (> n 0) (Rect n n))
'''
PART = '''(defn helper [a i64] -> i64 (+ a LIMIT))
'''
MAIN = '''(use lib/shapes :as s)
(include "part.lun")
(def LIMIT 10)
(var count 0)
(defn (pick T) [c bool, a T, b T] -> T (if c a b))
(defn safe-div [a i64, b i64] -> i64
  :requires (> b 0)
  (/ a b))
(defn main []
  (def r (s/square 3))
  (var total (helper 1))
  (set! total (+ total (safe-div 10 2)))
  (set! count (s/twice total))
  (each [i x [1 2]] (println i x))
  (def f (fn [k i64] -> i64 (+ k r.w)))
  (match (s/Box r) ((Box b) (println b.h (f 1))) (Empty (do)))
  (println (.area r) (.wide? r) (pick true 1 2) (str/len "a") LIMIT))
'''

def test_errors(e):
    e.open('app.lun', MAIN); e.errors('no error', 'app.lun', [])
    e.change('app.lun', MAIN.replace('(safe-div 10 2)', '(safe-div 10 0)')); e.errors('an error of the prover', 'app.lun', [('octagon_contract_violation', '(safe-div')])
    d = e.shown[e.uri('app.lun')][0]; want('what is missing is in the message', 'required by `safe-div`' in d['message'] and 'missing: ' in d['message'], True)
    e.change('app.lun', MAIN.replace('(helper 1)', '(helper "1")')); e.errors('a type error', 'app.lun', [('type_mismatch', '"1"')])
    e.change('app.lun', MAIN); e.errors('the error goes away', 'app.lun', [])
    e.change('app.lun', MAIN + '(defn x [] (println "é😀\U0001F600" ünknown))\n'); e.errors('UTF-16 units', 'app.lun', [('undefined_variable', 'ünknown')])
    e.change('app.lun', MAIN + '(defn x [] (println 1)\n'); e.errors('an open bracket', 'app.lun', [('syntax', '(defn')])
    e.change('app.lun', MAIN); e.errors('no error again', 'app.lun', [])

def test_other_files(e):
    """the check uses the text of the editor in each file that is open, and the disk for the others"""
    e.open('lib/shapes.lun', SHAPES.replace('defn square [n i64]', 'defn square [n str]').replace('(> n 0) (Rect n n)', '(> (.len n) 0) (Rect 1 1)'))
    e.errors('a module that is not saved', 'app.lun', [('type_mismatch', '3')])
    e.change('lib/shapes.lun', SHAPES); e.errors('the module is good again', 'app.lun', [])
    e.change('lib/shapes.lun', SHAPES.replace('(Rect n n)', '(Rect n nope)')); e.errors('one error in a file of two programs', 'lib/shapes.lun', [('undefined_variable', 'nope')])
    e.change('lib/shapes.lun', '(\n' * 10 ** 6); e.errors('a module that crashes the compiler', 'app.lun', [('', '(use')])
    e.change('lib/shapes.lun', SHAPES); e.errors('a program is checked again after its module is repaired', 'app.lun', [])
    e.open('never-saved.lun', '(defn go [n i64] -> i64 n)\n'); e.open('fresh.lun', '(use never-saved [go])\n(defn main [] (println (go 3)))\n')
    e.errors('a module that is only in the editor', 'fresh.lun', []); e.close('fresh.lun'); e.close('never-saved.lun')
    e.close('lib/shapes.lun'); e.errors('after close, the disk counts', 'lib/shapes.lun', [])
    e.open('part.lun', PART); e.errors('a part is checked with its program', 'part.lun', [])
    e.change('part.lun', PART.replace('LIMIT', 'LIMITS')); e.errors('an error in a part', 'part.lun', [('undefined_variable', 'LIMITS')])
    e.change('part.lun', PART); e.errors('the part is good again', 'part.lun', [])
    want('from a part to its program', e.definition('part.lun', 'a LIM|IT'), ('app.lun:3', 'LIMIT'))
    e.close('app.lun'); e.ask('x', {}); want('without the program in the editor', e.definition('part.lun', 'a LIM|IT'), ('app.lun:3', 'LIMIT'))
    e.open('app.lun', MAIN); e.close('part.lun')
    e.open('new file.lun', '(use lib/shapes)\n(defn main [] (println shapes/nope))'); e.errors('a file that is not on the disk', 'new file.lun', [('undefined_variable', 'shapes/nope')])
    e.change('new file.lun', '(include "latin.lun")\n(defn main [] (f))'); e.errors('the disk has bytes that are not UTF-8', 'latin.lun', [('undefined_variable', 'n\ufffd')])
    e.close('new file.lun'); e.errors('a closed file has no errors', 'new file.lun', [])

def test_definitions(e):
    std = os.path.relpath(os.path.abspath('std'), e.dir)
    def line(path, text): return next(i for i, l in enumerate(open(path), 1) if text in l)
    for mark, place in {
        '(hel|per 1)': ('part.lun:1', 'helper'), '(safe-div| 10': ('app.lun:6', 'safe-div'), '(|pick true': ('app.lun:5', 'pick'),
        's/squ|are': ('lib/shapes.lun:8', 'square'), '|s/square': ('lib/shapes.lun:1', ''), 'use lib/sha|pes': ('lib/shapes.lun:1', ''), 'use l|ib/': ('lib/shapes.lun:1', ''),
        's/tw|ice': ('lib/shapes.lun:6', 'twice'), 's/B|ox': ('lib/shapes.lun:5', 'Box'), '((B|ox b)': ('lib/shapes.lun:5', 'Box'),
        '(.ar|ea r)': ('lib/shapes.lun:3', 'area'), 'r.|w)': ('lib/shapes.lun:1', 'w'), '|r.w)': ('app.lun:10', 'r'), 'b.|h': ('lib/shapes.lun:1', 'h'),
        '(set! to|tal (+': ('app.lun:11', 'total'), '(+ |k r': ('app.lun:15', 'k'), '(/ a |b)': ('app.lun:6', 'b'), '(println i |x)': ('app.lun:14', 'x'),
        '(set! co|unt': ('app.lun:4', 'count'), 'LIM|IT))': ('app.lun:3', 'LIMIT'), '"part|.lun"': ('part.lun:1', ''),
        '(ea|ch': (f"{std}/core.lun:{line('std/core.lun', '(defmacro each')}", 'each'), 'str/l|en': (f"{std}/str.lun:{line('std/str.lun', '(defn len')}", 'len'),
        '(de|f r': None, '"|a"': None}.items():
        want(f'definition of {mark}', e.definition('app.lun', mark), place)
    e.open('lib/shapes.lun', SHAPES)
    want('a type', e.definition('lib/shapes.lun', '-> Re|ct'), ('lib/shapes.lun:1', 'Rect')); want('a type in an enum', e.definition('lib/shapes.lun', '(Box Re|ct)'), ('lib/shapes.lun:1', 'Rect'))
    want('self', e.definition('lib/shapes.lun', '(* se|lf.w'), ('lib/shapes.lun:3', 'self'))
    e.close('lib/shapes.lun')

def test_types(e):
    def code(c): return f'```lisp\n{c}\n```\n'
    for mark, text in {
        '(safe-|div 10': code('(defn safe-div [a i64, b i64] -> i64\n  :requires (> b 0))') + 'safe-div', '(defn safe-|div': code('(defn safe-div [a i64, b i64] -> i64\n  :requires (> b 0))') + 'safe-div',
        '(.ar|ea r)': code('(defn area [self] -> i64\n  :ensures (>= result 0))') + 'lib/shapes/Rect.area', 'pick| true': code('(defn (pick T) [c bool, a T, b T] -> T)') + 'pick',
        '(def |r (': code('r lib/shapes/Rect') + 'a local', '(f|n [k': code('(fn ...)') + 'a built-in form', '(|f 1)': code('f (fn [i64] i64)') + 'a local',
        '(+ tot|al': code('total i64') + 'a local that can change', '(+ |k r': code('k i64') + 'a parameter', '[|k i64]': code('k i64') + 'a parameter', 'b.|h': code('h i64') + 'a field of lib/shapes/Rect',
        'set! cou|nt': code('count i64') + 'a global', 's/twi|ce': code('(defmacro twice [x])') + 'lib/shapes/twice, a macro', '(println i |x)': code('x i64') + 'a local',
        'b i|64]': code('i64') + 'a built-in type', '|s/square': 'the module lib/shapes', ' "|a")': None}.items():
        want(f'hover on {mark}', e.hover('app.lun', mark), text)
    e.change('app.lun', MAIN.replace('(/ a b))', '(/ a nope))')); want('a type in a program with an error', e.hover('app.lun', '(set! to|tal (+'), code('total i64') + 'a local that can change')
    e.change('app.lun', MAIN)

def test_names(e):
    def names(l): return [(s['name'], s['detail'], s['range']['start']['line'] + 1, s['range']['end']['line'] + 1, *([names(s['children'])] if s['children'] else [])) for s in l]
    want('the names of a file', names(e.ask('textDocument/documentSymbol', {'textDocument': {'uri': e.uri('app.lun')}})),
         [('LIMIT', 'def', 3, 3), ('count', 'var', 4, 4), ('pick', 'defn', 5, 5), ('safe-div', 'defn', 6, 8), ('main', 'defn', 9, 17)])
    e.open('lib/shapes.lun', SHAPES)
    want('methods', names(e.ask('textDocument/documentSymbol', {'textDocument': {'uri': e.uri('lib/shapes.lun')}}))[1], ('Rect', 'impl', 2, 4, [('area', 'defn', 3, 4), ('wide?', 'defn', 4, 4)]))
    e.close('lib/shapes.lun')
    e.change('app.lun', MAIN.replace('(println (.area r)', '(s/ (str/sta (lo (.area r)'))   # half of a name, and brackets that do not match
    got = e.complete('app.lun', '(s/| '); want('completion in a module', sorted(got), ['Box', 'Empty', 'Rect', 'Shape', 'square', 'twice'])
    want('the text to insert', (got['square']['textEdit']['newText'], cut(e.docs['app.lun'], got['square']['textEdit']['range'])), ('s/square', 's/'))
    want('what it is', (got['square']['detail'], got['twice']['detail']), ('(defn square [n i64] -> Rect)', '(defmacro twice [x])'))
    got = e.complete('app.lun', '(lo| ')
    want('each module of std/ is in the completion', [m for m in sorted(os.listdir('std')) if m.endswith('.lun') and m not in ('core.lun', 'defer.lun') and m[:-4] not in got], [])
    want('completion in the library', 'starts-with' in e.complete('app.lun', 'str/sta| '), True)
    got = e.complete('app.lun', '(lo| '); want('completion of a plain name', [n in got for n in ('safe-div', 'helper', 'LIMIT', 's', 'str', 'println', 'when', 'square')], [True] * 7 + [False])
    e.change('app.lun', MAIN.replace('(println (.area r)', '(println (s/Shape/ (.area r)')); want('completion in an enum', sorted(e.complete('app.lun', 's/Shape/| ')), ['Box', 'Empty'])
    want('no completion in a string', e.complete('app.lun', '"|a"'), {})
    e.change('app.lun', MAIN)

def test_paths(e):
    BACK = '(use ../lib/turn)\n(defn two [] -> i64 (+ 1 (turn/one)))'
    for f, t in (('turn', '(use ../lib/back)\n(defn one [] -> i64 1)'), ('back', BACK)): open(f'{e.dir}/lib/{f}.lun', 'w').write(t)
    e.open('round.lun', '(use lib/../lib/back :as b)\n(defn main [] (println (b/two)))'); e.errors('modules that load each other through ..', 'round.lun', [])
    want('a module behind ..', (e.definition('round.lun', 'use lib/../lib/ba|ck'), e.definition('round.lun', 'b/tw|o')), (('lib/back.lun:1', ''), ('lib/back.lun:2', 'two')))
    e.close('round.lun')

def test_bad_messages(e):
    e.raw(b'Content-Length: 5\r\n\r\n{"a":'); want('not JSON', e.next_error(), -32700)
    for junk in (b'hello\r\n\r\n', b'Content-Length: -4\r\n\r\n', b'Content-Length: 99999999999999\r\n\r\n', b'\r\n\r\n', b'Content-Length: x\r\n\r\n'): e.raw(junk)
    want('an unknown method', e.ask('textDocument/nothing', {})['code'], -32601)
    for m in ([], 1, None, {}, {'id': 7}, {'method': 5}, {'method': 'textDocument/didOpen'}, {'method': 'textDocument/didChange', 'params': {'textDocument': 3}},
              {'method': 'textDocument/didChange', 'params': {'textDocument': {'uri': e.uri('app.lun')}, 'contentChanges': []}},
              {'method': 'textDocument/didClose', 'params': {'textDocument': {'uri': 'file:///gone'}}}, {'method': '$/cancelRequest', 'params': {'id': 1}}, {'id': 1, 'result': None}): e.send(m)
    want('no position', e.ask('textDocument/hover', {}), None)
    for pos in ({'line': 10 ** 6, 'character': 0}, {'line': -5, 'character': -5}, {'line': 1, 'character': 10 ** 6}, {'line': 'a'}):
        r = e.ask('textDocument/hover', {'textDocument': {'uri': e.uri('app.lun')}, 'position': pos}); want(f'hover at {pos}', r is None or 'contents' in r, True)

def test_bad_programs(e):
    e.open('bad.lun', '(defmacro forever [] (loop2)) (comptime (defn loop2 [] (loop2)))\n(defn main [] (forever))'); e.errors('a macro without an end', 'bad.lun', [('macro_error', '(forever')])
    e.change('bad.lun', '(\n' * 10 ** 6); e.errors('a crash of the compiler', 'bad.lun', [('', '(')])
    e.change('bad.lun', '(defstruct P [a i64])\n(defn main [] (println (.has (new (Map P i64)) (P 1))))'); e.errors('an error inside the library', 'bad.lun', [('type_mismatch', '(defstruct')] * 2)
    want('it names the file', '/std/core.lun:' in e.shown[e.uri('bad.lun')][0]['message'], True)
    for text in ('', ')', '((((', '"', '(def)', '(defn)', '(impl)', '(defstruct P)', '(use)', '(match)', '(defn main [] (match))', '\0', '(defn f [x] x)', '(defenum E ())', "(use bad)", '#|', '(defn main [] (.))', '(defn main [] (. ))'):
        e.change('bad.lun', text); e.shown.clear()
        while e.uri('bad.lun') not in e.shown: e.next()
    e.change('bad.lun', '(include "bad.lun")'); e.errors('a file that includes itself', 'bad.lun', [('circular_include', '(include')])
    rnd = random.Random(7)
    for _ in range(60):                                    # each question of an editor, in a text that somebody is writing
        text = MAIN[:rnd.randrange(len(MAIN))] if rnd.random() < .5 else ''.join(c for c in MAIN if rnd.random() > .02)
        e.change('bad.lun', text)
        for m in ('hover', 'definition', 'completion', 'documentSymbol'):
            r = e.ask('textDocument/' + m, {'textDocument': {'uri': e.uri('bad.lun')}, 'position': {'line': rnd.randrange(18), 'character': rnd.randrange(40)}})
            if isinstance(r, dict) and 'code' in r: fail(f'{m} in a broken text: {r}')
    e.change('bad.lun', '(defn main [] (println 1))'); e.errors('the server still works', 'bad.lun', [])

def main():
    with tempfile.TemporaryDirectory() as d:
        d = os.path.realpath(d) + '/my project é'; os.makedirs(d + '/lib')
        for f, t in (('lib/shapes.lun', SHAPES), ('part.lun', PART), ('app.lun', MAIN.replace('main', 'old'))): open(f'{d}/{f}', 'w').write(t)
        open(f'{d}/latin.lun', 'wb').write(b'(defn f [] (println n\xe9))\n')
        e = Editor(d)
        for t in (test_errors, test_other_files, test_definitions, test_types, test_names, test_paths, test_bad_messages, test_bad_programs): t(e)
        want('shutdown', e.ask('shutdown', None), None); e.tell('exit', None); want('the status after shutdown', e.p.wait(WAIT), 0)
        e = Editor(d, 'bin/lunula', '.'); e.open('app.lun', MAIN); e.errors('started with a relative path', 'app.lun', []); e.p.stdin.close(); want('the editor is gone', e.p.wait(WAIT), 1)
main()
print(f'lunula lsp: {fails} failed'); sys.exit(fails != 0)
