#!/usr/bin/env python3
"""The temporary .ll file of a build through LLVM: it never touches a file of the user, and it goes away on each way out."""
import os, re, signal, stat, subprocess, sys, tempfile, time
L = os.path.abspath('bin/lunula'); fails = 0

def ok(good, what, out=''):
    global fails
    if not good: fails += 1; print(f'  FAIL {what}\n{out}')

def env(tmp, more): return {**{k: v for k, v in os.environ.items() if k not in ('LUNULA_KEEP', 'CC')}, 'LUNULA_BACKEND': 'llvm', 'TMPDIR': tmp, **more}
def lunula(*args, tmp=None, **more):
    r = subprocess.run([L, *args], cwd=W, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env(tmp or T, more))
    return r.returncode, r.stdout
def read(f): return open(f).read() if os.path.exists(f) else 'no such file'
def put(f, text): open(f, 'w').write(text)
def script(name, text): put(f'{D}/{name}', '#!/bin/sh\n' + text); os.chmod(f'{D}/{name}', 0o755); return f'{D}/{name}'
def same(what, out=''):
    """the files of the user are the same as before, and no temporary file is left"""
    ok(read(f'{W}/n.ll') == NOTES and read(f'{W}/out.ll') == NOTES, f'{what}: a file of the user changed', out)
    left = os.listdir(T); ok(left == [], f'{what}: left {left}', out)
    for f in ('n.ll', 'out.ll'): put(f'{W}/{f}', NOTES)
    for f in left: os.remove(f'{T}/{f}')
def wait(done):
    end = time.time() + 120
    while not done() and time.time() < end: time.sleep(0.02)
    return done()

NOTES = 'my notes\n'
with tempfile.TemporaryDirectory() as D:
    W = f"{D}/my 'work' $HOME"; T = f'{D}/a "temp" \'folder\''; os.mkdir(W); os.mkdir(T)
    put(f'{W}/n.lun', '(defn main [] (println "one"))'); put(f'{W}/m.lun', '(defn main [] (println "two"))')
    put(f'{W}/t.lun', '(deftest "t" (assert= 1 1))')
    for f in ('n.ll', 'out.ll'): put(f'{W}/{f}', NOTES)

    for args in ([], ['--dev'], ['-o', 'out'], ['-o', f'{W}/out']):
        r = lunula('build', 'n.lun', *args); ok(r == (0, ''), f'build {args}', r); same(f'build {args}')
        bin = f'{W}/out' if '-o' in args else f'{W}/n'
        ok(subprocess.run([bin], capture_output=True, text=True).stdout == 'one\n', f'the program of build {args}'); os.remove(bin)
    r = lunula('run', 'n.lun'); ok(r == (0, 'one\n'), 'run', r); same('run')
    r = lunula('test', 't.lun'); ok(r[0] == 0 and '1 test(s) passed' in r[1], 'test', r); same('test')

    lunula('build', 'n.lun', '-o', 'a'); os.rename(f'{W}/a', f'{W}/b'); lunula('build', 'n.lun', '-o', 'a')
    ok(open(f'{W}/a', 'rb').read() == open(f'{W}/b', 'rb').read(), 'two builds of one program differ')

    bad = script('bad', 'echo "clang is ill" >&2; exit 3\n')
    for what, want, out, cc in (('clang fails', 'clang is ill', 'out', bad), ('no clang', 'needs /no/clang', 'out', '/no/clang'), ('no folder for the program', '', 'no/out', 'clang')):
        r = lunula('build', 'n.lun', '-o', out, CC=cc); ok(r[0] == 1 and want in r[1], what, r); same(what, r)
    r = lunula('build', 'n.lun', '-o', 'out', tmp=f'{D}/gone')
    ok(r[0] == 1 and f'cannot write {D}/gone/' in r[1] and 'TMPDIR' in r[1], 'no folder for temporary files', r); same('no TMPDIR', r)

    for cc in ('clang', bad):
        r = lunula('build', 'n.lun', '-o', 'out', LUNULA_KEEP='1', CC=cc)
        kept = [f'{T}/{f}' for f in os.listdir(T)]
        ok(r[0] == (cc == bad) and len(kept) == 1 and f'kept {kept[0]}\n' in r[1], f'LUNULA_KEEP=1 with {cc}', (r, kept))
        for f in kept: ok('define' in read(f) and stat.S_IMODE(os.stat(f).st_mode) == 0o600, 'the kept file', f); os.remove(f)
        same('LUNULA_KEEP=1')

    # Ctrl-C while clang runs: the terminal sends the signal to each process of the group
    slow = script('slow', f': > {D}/started; exec sleep 300\n') # no `touch`: a signal while sh waits for it can be lost
    p = subprocess.Popen([L, 'build', 'n.lun', '-o', 'out'], cwd=W, env=env(T, {'CC': slow}), start_new_session=True, stderr=subprocess.DEVNULL,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)) # sh ignores it in a job with `&`, as in all.sh
    ok(wait(lambda: os.path.exists(f'{D}/started')) and len(os.listdir(T)) == 1, 'clang has a temporary file')
    os.killpg(p.pid, signal.SIGINT); ok(p.wait(60) != 0, 'Ctrl-C is not a success'); same('Ctrl-C')

    # two builds with one -o: both have their .ll file before the first clang reads it
    both = script('both', f'''for a; do case "$a" in *.ll) ll=$a;; esac; done
echo x >> {D}/here; i=0; while [ "$(wc -l < {D}/here)" -lt 2 ] && [ $i -lt 1200 ]; do sleep 0.1; i=$((i+1)); done; cat "$ll" > {D}/seen.$$\n''')
    ps = [subprocess.Popen([L, 'build', f, '-o', 'out'], cwd=W, env=env(T, {'CC': both})) for f in ('n.lun', 'm.lun')]
    ok([p.wait(200) for p in ps] == [0, 0], 'two builds at the same time')
    seen = [read(f'{D}/{f}') for f in os.listdir(D) if f.startswith('seen.')]
    texts = sorted([t for t in ('one', 'two') if t + '\\00"' in s] for s in seen)
    ok(texts == [['one'], ['two']], 'two builds with one -o mixed their files', texts)
    same('two builds')

    r = lunula('build', '--emit-ir', 'n.lun'); ok(r[0] == 0 and 'define' in read(f'{W}/n.ll'), '--emit-ir still writes n.ll', r)
print(f'temporary files of a build: {fails} failed'); sys.exit(fails != 0)
