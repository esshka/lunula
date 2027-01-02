#!/usr/bin/env python3
"""The command line: no command says that all is well if it left out an option, a file or a folder."""
import os, re, socket, subprocess, sys, tempfile, threading
L = os.path.abspath('bin/lunula'); fails = 0
ROOT = os.geteuid() == 0                                   # root can read and write each file

def fail(*msg):
    global fails; fails += 1; print('  FAIL', *msg)

WAIT = 300
def run(*args, cwd=None, input=None):
    """a command that takes too long is stopped with all that it started, such as the program under `lunula watch`"""
    p = subprocess.Popen([L, *args], cwd=cwd or d, stdin=subprocess.PIPE if input is not None else None, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, errors='replace', start_new_session=True)
    try: out, err = p.communicate(input, WAIT)
    except subprocess.TimeoutExpired: os.killpg(p.pid, 9); out, err = p.communicate(); err += f'stopped after {WAIT} seconds'
    return subprocess.CompletedProcess(args, p.returncode, out, err)

def good(*args, out=None, **kw):
    r = run(*args, **kw)
    if r.returncode or r.stderr or (out is not None and out not in r.stdout): fail(f'{args}: status {r.returncode}, want 0 and {out!r}\n{r.stdout[-500:]}{r.stderr[-500:]}')

def bad(*args, err, out=False, **kw):
    """status 1, each text of `err` in the message, and no output except with `out`"""
    r = run(*args, **kw)
    if r.returncode != 1 or (r.stdout and not out) or any(e not in r.stderr for e in err): fail(f'{args}: status {r.returncode}, want 1 and {err}\n{r.stdout[-500:]}{r.stderr[-500:]}')

def put(name, text): os.makedirs(os.path.dirname(f'{d}/{name}'), exist_ok=True); open(f'{d}/{name}', 'w').write(text)

ONE = ('check', 'verify', 'audit', 'expand')               # the commands that read one program and write nothing
ARGS = '(defn main [] (for [i 1 (sys/argc)] (print (sys/arg i) "|")) (println "."))\n'

def options():
    """an option counts at each place, and an unknown one is an error"""
    for c in ('check', 'verify'):
        good(c, 'f.lun'); good(c, '--checked-arith', 'f.lun'); good(c, 'f.lun', '--checked-arith')
        for a in (('--strict', 'f.lun'), ('f.lun', '--strict'), ('--checked-arith', 'f.lun', '--strict')): bad(c, *a, err=['error[unproved_check]'])
    good('verify', 'f.lun', '--checked-arith', out='overflow_elided=')
    bad('build', 'f.lun', '--strict', '-o', 'x', err=['error[unproved_check]'])
    good('test', 't.lun', out='1 test(s) passed'); good('test', 't.lun', '--checked-arith', 'sub/t.lun', out='2 test(s) passed')
    bad('fmt', '--check', 'f.lun', '--frob', err=['unknown option --frob'])
    for c in (*ONE, 'build', 'test', 'emit-llvm'):
        for a in (('--frob', 'f.lun'), ('f.lun', '--frob')): bad(c, *a, err=['unknown option --frob'])
    for c in ('run', 'watch'): bad(c, '--frob', 'f.lun', err=['unknown option --frob'])
    for c in ('repl', 'lsp'): bad(c, '--frob', err=['unknown option --frob'], input='')
    for c in ('repl', 'lsp'): bad(c, 'f.lun', err=[c, 'f.lun'], input='')
    if run('lsp', '--stdio', '--clientProcessId=1', input='').stderr: fail('an editor can give the options of the protocol')
    for c in ('audit', 'expand'): bad(c, 'f.lun', '--strict', err=['unknown option --strict'])

def names():
    """one program for each command; an unknown command is not a missing file"""
    for c in (*ONE, 'build'):
        for a in ('bad.lun', 'missing.lun', 'f.lun', ''): bad(c, 'f.lun', a, err=['one file', 'f.lun'])
        bad(c, err=['missing input file']); bad(c, 'missing.lun', err=['cannot read missing.lun: there is no such file'])
        bad(c, '', err=['cannot read'])
    bad('build', 'bad.lun', 'f.lun', '-o', 'x', err=['one file', 'bad.lun', 'f.lun'])
    if os.path.exists(f'{d}/x'): fail('build with two files wrote one')
    for a in ((), ('f.lun',), ('f.lun', 'a.ll', 'b.ll')): bad('emit-llvm', *a, err=['emit-llvm'])
    for a in (('frob',), ('frob', 'f.lun'), ('frob', '--strict', 'f.lun')): bad(*a, err=['unknown command `frob`'])
    bad('--frob', 'f.lun', err=['unknown option --frob'])
    for a in ((), ('--help',), ('-h',), ('help',)): good(*a, out='lunula check')
    for a in ('--version', '-V', 'version'): good(a, out='lunula 0.')

def program_arguments():
    """all that comes after the file of `run` and `watch` is for the program"""
    rest = ['--strict', '--frob', '--', '-x', '--checked-arith', 'f.lun', '', '--help']
    good('run', 'args.lun', *rest, out='|'.join(rest) + '|.\n')
    good('run', '--checked-arith', 'args.lun', *rest, out='|'.join(rest) + '|.\n')
    p = subprocess.Popen([L, 'watch', 'args.lun', *rest], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    timer = threading.Timer(WAIT, os.killpg, (p.pid, 9)); timer.start()
    line = p.stdout.readline()
    timer.cancel(); os.killpg(p.pid, 9); p.wait()
    if line != '|'.join(rest) + '|.\n': fail('the arguments under `lunula watch`', repr(line))

def reading():
    """a folder and a file without permission are not an empty program, but an empty file and a pipe are programs"""
    wrong = [('folder', 'it is a folder'), ('folder/', 'it is a folder'), ('to-folder', 'it is a folder')] + ([] if ROOT else [('noread.lun', 'permission')])
    wrong += [('socket', 'not a normal file'), ('f.lun/x', '`f.lun` is not a folder')] + ([] if ROOT else [('closed/x', '`closed` is not a folder that you can open')])
    for f, why in wrong:
        for c in (*ONE, 'run', 'watch', 'build'): bad(c, f, err=[f'cannot read {f}: ', why])
        bad('emit-llvm', f, 'x.ll', err=[f'cannot read {f}: ', why])
    where = [('(use lib)', 'lib.lun', 'module_not_found'), ('(include "lib.lun")', 'lib.lun', 'module_not_found'),
             ('(defmacro t [] (read-file "lib.lun"))\n(defn main [] (println (t)))', 'lib.lun', 'macro_error')]
    for i, (src, f, code) in enumerate(where):
        for kind in ['folder'] + ([] if ROOT else ['closed']):
            put(f'{kind}{i}/main.lun', '; line 1\n' + src)
            if kind == 'folder': os.mkdir(f'{d}/folder{i}/lib.lun')
            else: put(f'closed{i}/lib.lun', '(defn f [] 1)'); os.chmod(f'{d}/closed{i}/lib.lun', 0)
            line = 3 if i == 2 else 2
            for c in ONE: bad(c, 'main.lun', out=c == 'expand', err=[f'main.lun:{line}:', f'error[{code}]', f, 'it is a folder' if kind == 'folder' else 'permission'], cwd=f'{d}/{kind}{i}')
    if not ROOT:
        r = run('test', 'some')
        if r.returncode != 1 or 'cannot read some/closed.lun: ' not in r.stderr or '1 test(s) passed, 1 file(s) with errors' not in r.stdout: fail('a folder with a test that nobody can read', r)
        bad('fmt', 'noread.lun', err=['cannot read noread.lun: ', 'permission'])

    for c, out in (('check', 'ok\n'), ('verify', 'verified: fns=0'), ('audit', 'whole program: pure'), ('expand', '')): good(c, 'empty.lun', out=out)
    bad('run', 'empty.lun', err=['no (defn main'])
    put('uses-empty/main.lun', '(use e)\n(include "e.lun")\n(defmacro t [] (read-file "e.lun"))\n(defn main [] (println "[" (t) "]"))'); put('uses-empty/e.lun', '')
    good('run', 'main.lun', cwd=f'{d}/uses-empty', out='[]\n')
    hello = '(defn main [] (println "from a pipe"))\n'
    good('check', '/dev/stdin', input=hello, out='ok\n'); good('check', '/dev/stdin', input='', out='ok\n'); good('run', '/dev/stdin', input=hello, out='from a pipe\n')
    bad('check', '/dev/stdin', input='(defn main [] (nope))', err=['undefined_function']); good('verify', '/dev/stdin', input=hello, out='fns=1')
    good('expand', '/dev/stdin', input=hello, out='from a pipe'); good('build', '/dev/stdin', '-o', 'piped', input=hello)
    if subprocess.run([f'{d}/piped'], capture_output=True, text=True).stdout != 'from a pipe\n': fail('a build from a pipe')
    for text in (hello, ''):                               # a second open of a named pipe would wait forever
        os.mkfifo(f'{d}/fifo')
        t = threading.Thread(target=lambda: open(f'{d}/fifo', 'w').write(text), daemon=True); t.start()
        good('check', 'fifo', out='ok\n')
        os.remove(f'{d}/fifo')

def in_a_program():
    """`fs/read-into` adds to what is there, and tells an empty file from one that it cannot read"""
    files = ['args.lun', 'empty.lun', 'folder', 'gone', 'a\\0b'] + ([] if ROOT else ['noread.lun'])
    put('into.lun', f"""(defn main [] (each [f [{' '.join(f'"{f}"' for f in files)}]] (def b (Bytes/from-str ">")) (def ok (fs/read-into f b)) (print ok " " (.to-str b) "|")))""")
    good('run', 'into.lun', out=f'true >{ARGS}|true >|' + 'false >|' * (len(files) - 2))

def writing():
    """an output that cannot be written has a message"""
    outs = ['no/x', 'folder'] + ([] if ROOT else ['shut/x']) + (['/dev/full'] if os.path.exists('/dev/full') else [])
    for o in outs:
        for how in ([], ['--target', 'wasm32'], ['--emit-ir'], ['--emit-mir'], ['--emit-mir-opt']):
            if how or ARM: bad('build', 'f.lun', *how, '-o', o, err=[f'lunula: cannot write {o}\n'])
        bad('emit-llvm', 'f.lun', o, err=[f'lunula: cannot write {o}\n'])
ARM = re.search('arm64|aarch64', os.uname().machine)       # LLVM has its own message

with tempfile.TemporaryDirectory() as d:
    put('f.lun', '(defn f [v (Vec i64), i i64] -> i64 (+ (at v i) 1))\n(defn main [] (println (f [1 2] 1)))\n'); put('bad.lun', '(defn main [] (+ 1 "a"))\n')
    put('t.lun', '(deftest "one" (assert= 1 1))\n'); put('sub/t.lun', '(deftest "two" (assert= 1 1))\n'); put('args.lun', ARGS); put('empty.lun', '')
    os.mkdir(f'{d}/folder'); os.symlink('folder', f'{d}/to-folder')
    put('noread.lun', '(defn main [])\n'); os.chmod(f'{d}/noread.lun', 0); os.mkdir(f'{d}/shut', 0o555)
    os.mkdir(f'{d}/closed', 0); socket.socket(socket.AF_UNIX).bind(f'{d}/socket')
    put('some/open.lun', '(deftest "open" (assert= 1 1))\n'); put('some/closed.lun', '(deftest "closed" (assert= 1 2))\n'); os.chmod(f'{d}/some/closed.lun', 0)
    for part in (options, names, program_arguments, reading, in_a_program, writing): part()
print(f'the command line: {fails} failed'); sys.exit(fails != 0)
