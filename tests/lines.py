#!/usr/bin/env python3
"""fs/Reader on a pipe and a terminal that stay open, with signals, and with a broken input; then who can read with less than the right capability."""
import os, pty, select, subprocess, sys, tempfile
os.chdir(os.path.dirname(os.path.abspath(__file__)) + '/..')
fails = 0

def check(ok, what, *show):
    global fails
    if not ok: fails += 1; print('  FAIL', what, *show)

def until(fd, end):
    """what comes up to the text `end`"""
    out = b''
    while not out.endswith(end) and select.select([fd], [], [], 20)[0]:
        try: part = os.read(fd, 4096)
        except OSError: break                              # Linux: the other side is closed
        if not part: break
        out += part
    return out

def streams(p):
    ready = b'ready '                                      # no newline: it must come before the program waits
    for args in [], ['alarms']:
        r = subprocess.Popen([p, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        got = [until(r.stdout.fileno(), ready)]
        for piece, end in (b'a\n', b'<a>\n'), (b'b', b''), (b'c\r', b''), (b'\nd\n\ne', b'<d>\n<>\n'):
            if args: select.select([r.stdout], [], [], 0.1)     # some signals come while it waits
            r.stdin.write(piece)
            if end: got.append(until(r.stdout.fileno(), end))
        r.stdin.close()
        got.append(until(r.stdout.fileno(), b'end\n'))
        check(b'|'.join(got) == b'ready |<a>\n|<bc>\n<d>\n<>\n|<e>\nend\n' and r.wait() == 0, f'a pipe that stays open {args}', got, r.returncode)

    ours, theirs = pty.openpty()
    r = subprocess.Popen([p], stdin=theirs, stdout=subprocess.PIPE)
    got = [until(r.stdout.fileno(), ready)]
    for key, end in (b'one\n', b'<one>\n'), (b'two\n', b'<two>\n'), (b'\x04', b'end\n'):   # Ctrl-D
        os.write(ours, key)
        got.append(until(r.stdout.fileno(), end))
    check(b'|'.join(got) == b'ready |<one>\n|<two>\n|end\n' and r.wait() == 0, 'a terminal', got)
    os.close(ours); os.close(theirs)

    run = lambda *a, **k: subprocess.run([p, *a], stdout=subprocess.PIPE, timeout=60, **k).stdout
    check(run('', '3', input=b'12\n3\n') == b'ready 3\n<3>\nend\n', 'bytes, then a line, from one buffer')
    with open('/dev/zero') as f: check(run(stdin=f) == b'ready cannot read a line from stdin: it has more than 16777216 bytes\n', 'a line with no end')
    d = os.open('.', os.O_RDONLY)
    check(run(stdin=d) == b'ready cannot read stdin: Is a directory\n', 'an input that cannot be read')
    os.close(d)
    check(run(preexec_fn=lambda: os.close(0)) == b'ready cannot read stdin: Bad file descriptor\n', 'no input')
    a, b = __import__('socket').socketpair()               # the input of a program that node starts is a socket
    b.sendall(b'x\n'); b.close()
    check(run(stdin=a) == b'ready <x>\nend\n', 'an input that is a socket')

PURE = '(defn f [r fs/Reader] :with [pure] {}) (defn main [] (f (fs/stdin)))'
READS = '(ignore (.line r))'
EFFECT = '(use std/effect [defeffect handle resume]) (defeffect Ask (ask [] -> i64)) (defn g [] -> i64 :with [Ask] (ask)) '
REFUSED = {  # each way around a capability, and the error
    'a method': (PURE.format(READS), 'fs/Read'),
    'a limit': (PURE.format('(ignore (.line-max r 5))'), 'fs/Read'),
    'bytes': (PURE.format('(ignore (.bytes r 5))'), 'fs/Read'),
    'a closure': (PURE.format(f'(def g (fn [] {READS})) (g)'), 'fs/Read'),
    'a closure from outside': ('(defn f [g (fn [])] :with [pure] (g)) (defn main [] (def r (fs/stdin)) (f (fn [] (ignore (.line r)))))', 'indirect'),
    'a function value': (PURE.format('(def g fs/Reader.line) (ignore (g r))'), 'fs/Read'),
    'a generic function': ('(defn (g T) [r T] (ignore (.line r))) ' + PURE.format('(g r)'), 'fs/Read'),
    'a macro': (f'(defmacro m [r] `(ignore (.line ~r))) ' + PURE.format('(m r)'), 'fs/Read'),
    'defer': (PURE.format(f'(defer {READS})'), 'fs/Read'),
    'a weak reference': (PURE.format('(match (.get (weak r)) ((Some r) (ignore (.line r))) (None (do)))'), 'fs/Read'),
    'a drop': (f'(defstruct D [r fs/Reader]) (impl D (defn drop [self] (ignore (.line self.r)))) ' + PURE.format('(def d (D r)) (do)'), 'fs/Read'),
    'the release of a reader': ('(defn f [v (Vec fs/Reader)] :with [pure] (.clear v)) (defn main [] (f [(fs/stdin)]))', 'fs/Read'),
    'a show': ('(impl fs/Reader (defn show [self] -> str (match (.line self) ((Ok _) "a") ((Err _) "b")))) ' + PURE.format('(println r)'), 'fs/Read'),
    'a global': ('(var g (.line (fs/stdin))) (defn f [] :with [pure] (ignore g)) (defn main [] (f))', 'fs/Read'),
    'a global reader': ('(var r (fs/stdin)) (defn f [] :with [pure] (ignore (.line r))) (defn main [] (f))', 'fs/Read'),
    'the reader of std/fs': ('(defn f [] :with [pure] (ignore (.line (at fs/input 0)))) (defn main [] (f))', 'private_symbol'),
    'a clause of a handler': (EFFECT + PURE.format(f'(ignore (handle (g) (ask [] k {READS} (resume k 1))))'), 'fs/Read'),
    'the body of a handler': (EFFECT + PURE.format(f'(ignore (handle (do {READS} (g)) (ask [] k (resume k 1))))'), 'fs/Read'),
    'stdin': ('(defn f [] :with [pure] (ignore (fs/stdin))) (defn main [] (f))', 'fs/Read'),
    'a file': ('(defn f [] :with [net/Connect] (ignore (fs/reader "a"))) (defn main [] (f))', 'fs/Read'),
    'a file with the network': ('(defn f [r fs/Reader] :with [net/Connect] (ignore (.line r))) (defn main [] (f (fs/stdin)))', 'fs/Read'),
    'a new socket reader': ('(defn f [] :with [fs/Read] (ignore (net/reader 0))) (defn main [] (f))', 'net/Connect'),
    **{f'a socket with the files: {c}': (f'(defn f [r net/Reader] :with [fs/Read] (ignore ({c}))) (defn main [] (f (net/reader 0)))', 'net/Connect')
       for c in ('.line r', '.line-max r 5', '.bytes r 5')},
    'a reader by hand': ('(defn f [] :with [fs/Read] (ignore (.line (fs/Reader 5 "x" (raw/null) 0 0 0 false)))) (defn main [] (f))', 'private_field'),
    'a socket reader by hand': ('(defn f [] :with [pure] (ignore (net/Reader 5 "x" (raw/null) 0 0 0))) (defn main [] (f))', 'private_field'),
    'a different number': ('(defn f [r fs/Reader] :with [fs/Read] (set! r.fd 5) (ignore (.line r))) (defn main [] (f (fs/stdin)))', 'private_field'),
    'a reader from JSON': ('(use std/derive [derive]) (derive fs/Reader [json]) (defn main [] (ignore (fs/Reader/from-json "{}")))', 'error['),
    'the bytes that wait in a reader': (PURE.format('(println (raw/load8 r.data r.from))'), 'ffi/Raw'),
    'the bytes that wait in the input': ('(defn f [] :with [pure] (println (core/str-from (.data (fs/stdin)) 9))) (defn main [] (ignore (.line (fs/stdin))) (f))', 'ffi/Raw'),
    'a copy': ('(use std/derive [derive]) (derive fs/Reader [copy]) (defn main [] (ignore (.copy (fs/stdin))))', 'error['),
    'a reader of its own type': ('(defstruct R [fd i64, name str, data Ptr, from i64, end i64, cap i64]) (defn f [] :with [pure] (ignore (os/next-line (R 0 "x" (raw/null) 0 0 0) 9 false))) (defn main [] (f))', 'private_symbol'),
    'the part below': ('(defn f [r fs/Reader] :with [pure] (ignore (os/more r false))) (defn main [] (f (fs/stdin)))', 'private_symbol'),
}
def rules(src):
    for what, (program, want) in REFUSED.items():
        open(src, 'w').write(program)
        r = subprocess.run(['bin/lunula', 'check', src], capture_output=True, text=True)
        code = want if want.startswith('private') or want == 'error[' else 'capability_violation'
        check(r.returncode == 1 and code in r.stderr and want in r.stderr, what, r.stdout, r.stderr)
        if want not in ('fs/Read', 'net/Connect') or what in ('a closure', 'a function value'): continue   # an indirect call is refused anyway
        for old in '[pure]', '[net/Connect]', '[fs/Read]': program = program.replace(f':with {old}', f':with [{want}]')
        open(src, 'w').write(program)
        r = subprocess.run(['bin/lunula', 'check', src], capture_output=True, text=True)
        check(r.returncode == 0, f'{what}, with the right capability', r.stderr)

with tempfile.TemporaryDirectory() as d:
    subprocess.run(['bin/lunula', 'build', 'tests/lines.lun', '-o', f'{d}/p'], check=True)
    streams(f'{d}/p')
    rules(f'{d}/a.lun')
print(f'lines: {fails} failed'); sys.exit(fails != 0)
