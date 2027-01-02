#!/usr/bin/env python3
"""Folders, programs, waiting, lines and the terminal: tests/os.lun, tests/zero.lun, tests/lines.lun and tests/term.lun, their capabilities, and the errors on wasm32."""
import fcntl, itertools, os, platform, pty, re, select, struct, subprocess, sys, tempfile, termios, time
os.chdir(os.path.dirname(os.path.abspath(__file__)) + '/..')
L = os.path.abspath('bin/lunula'); fails = 0

def check(ok, what, *show):
    global fails
    if not ok: fails += 1; print('  FAIL', what, *show)

own = f'{platform.system()}-{platform.machine()}' in ('Darwin-arm64', 'Linux-aarch64')
def programs(d):
    backs = ([{'LUNULA_BACKEND': 'own'}, {'LUNULA_HEAP': 'check'}] if own else []) + [{'LUNULA_BACKEND': 'llvm'}]
    for name, env in itertools.product(('os', 'zero', 'lines'), backs):
        src = os.path.abspath(f'tests/{name}.lun')
        r = subprocess.run([L, 'test', src], cwd=d, stdin=subprocess.DEVNULL, env={**os.environ, **env}, capture_output=True, text=True, errors='replace')
        check(r.returncode == 0 and os.listdir(d) == [], f'tests/{name}.lun with {env}', os.listdir(d), r.stdout[-2000:], r.stderr[-2000:])

def talk(fd, until, out=b''):
    """what the program writes to its terminal, up to a text; out: what is here already"""
    while until not in out:
        if not select.select([fd], [], [], 20)[0]: break
        try: part = os.read(fd, 4096)
        except OSError: break                              # Linux: the other side is closed
        if not part: break
        out += part
    return out.decode(errors='replace').replace('\r\n', '\n')

CALLS_OF_PANIC = '  at tests/term.lun:11:25 in ask\n  at tests/term.lun:17:10 in main\n' if own and os.environ.get('LUNULA_BACKEND') != 'llvm' else ''
def terminal(d):
    subprocess.run([L, 'build', 'tests/term.lun', '-o', f'{d}/term'], check=True)
    for end, want, status in (('', 'end\n', 0), ('early', 'error: cannot list /no/such/folder: No such file or directory\n', 0),
                              ('panic', 'panic: stop\n' + CALLS_OF_PANIC, 1), ('exit', '', 5)):
        ours, theirs = pty.openpty()
        fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack('4H', 33, 101, 0, 0))
        before = termios.tcgetattr(theirs)
        p = subprocess.Popen([f'{d}/term', end], stdin=theirs, stdout=theirs, stderr=theirs)
        head = talk(ours, b'ready\r\n')
        check(head == 'size 101x33\nready\n', f'the head of {end!r}', repr(head))
        now = termios.tcgetattr(theirs)
        check(not now[3] & (termios.ICANON | termios.ECHO) and now[3] & termios.ISIG, 'the mode while keys are read', now[3])
        out = ''
        for key in ('a', '\n', '\x1b[A', '\x1b[1;5C', '\x1bOP', 'é', '€', '😀', '\x1b', 'q'):
            os.write(ours, key.encode())
            got = talk(ours, b'>\r\n'); out += got
            check(got.split('\n')[0] == f'<{key.encode().hex()}>', f'the key {key!r}', repr(got))   # and no echo
        os.write(ours, b'')
        rest = talk(ours, want.replace('\n', '\r\n').encode(), out.split('<71>\n')[-1].replace('\n', '\r\n').encode())  # first, because the program waits for a reader
        check(p.wait(20) == status, f'the status of {end!r}', p.returncode)
        check(rest == want, f'the end of {end!r}', repr(rest))
        after = termios.tcgetattr(theirs)
        after[3] &= ~getattr(termios, 'PENDIN', 0)          # the kernel of macOS sets it when lines come back
        check(after == before, f'the mode of the terminal after {end!r}', before, after)
        os.close(ours); os.close(theirs)
    pid, ours = pty.fork()                                 # macOS cannot poll /dev/tty
    if pid == 0:
        os.dup2(os.open('/dev/tty', os.O_RDWR), 0); os.execv(f'{d}/term', ['term', ''])
    talk(ours, b'ready\r\n')
    os.write(ours, b'\x1b')
    got = talk(ours, b'>\r\n')
    os.write(ours, b'q'); got += talk(ours, b'end\r\n')
    os.close(ours); os.waitpid(pid, 0)                     # the hangup stops a program that still waits
    check(got == '<1b>\n<71>\nend\n', 'the key Esc from /dev/tty', repr(got))
    r = subprocess.run([f'{d}/term'], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    check(re.fullmatch('cannot find the size of the window: .+\nerror: cannot read single keys: .+\n', r.stdout), 'without a terminal', r.stdout)

# one call of each function, and the capability that `lunula audit` must show for it
CALLS = {**{f'(ignore (fs/{c}))': 'fs/Read' for c in ('list "a"', 'info "a"', 'link-info "a"', 'read-link "a"', 'cwd', 'same-file "a" "b"', 'is-device "a"', 'reader "a"', 'read-into "a" (new Bytes)')},
         **{f'(ignore (.{c}))': 'fs/Read' for c in ('line (fs/stdin)', 'line-max (fs/stdin) 9', 'bytes (fs/stdin) 9')},
         **{f'(ignore (.{c}))': 'net/Connect' for c in ('line (net/reader 0)', 'line-max (net/reader 0) 9', 'bytes (net/reader 0) 9')},
         **{f'(ignore (fs/{c}))': 'fs/Write' for c in ('make-folder "a"', 'remove "a"', 'rename "a" "b"', 'link "a" "b"', 'set-cwd "a"', 'write-temp "a" "b" "c"')},
         **{f'(ignore (proc/{c}))': 'sys/Exec' for c in ('start ["a"]', 'run ["a"] ""', 'exec ["a"]')},
         '(ignore (os/poll [0] (new (Vec i64)) 0))': 'fs/Read', '(ignore (term/size))': 'fs/Read', '(ignore (term/keys))': 'fs/Read'}
def rules(d):
    for call, cap in CALLS.items():
        open(f'{d}/a.lun', 'w').write(f'(defn use-it [] {call})\n(defn main [] (use-it))\n')
        r = subprocess.run([L, 'audit', f'{d}/a.lun'], capture_output=True, text=True)
        check(f'use-it: undeclared -> {cap}\n' in r.stdout, f'the capability of {call}', r.stdout, r.stderr)
        if any(f in call for f in ('same-file', 'is-device', 'read-into', 'write-temp')): continue # the first three work there; the host can have the third
        r = subprocess.run([L, 'build', '--target', 'wasm32', f'{d}/a.lun', '-o', f'{d}/a.wasm'], capture_output=True, text=True)
        check(r.returncode == 1 and 'error[wasm_unsupported]' in r.stderr and not os.path.exists(f'{d}/a.wasm'), f'wasm32 and {call}', r.stderr)
    open(f'{d}/a.lun', 'w').write('(defn main [] :with [pure] (ignore (proc/run ["a"] "")))')
    r = subprocess.run([L, 'check', f'{d}/a.lun'], capture_output=True, text=True)
    check('capability_violation' in r.stderr, 'a pure function that starts a program', r.stderr)

for part in (programs, terminal, rules):
    with tempfile.TemporaryDirectory() as d: part(d)
print(f'folders, programs and the terminal: {fails} failed'); sys.exit(fails != 0)
