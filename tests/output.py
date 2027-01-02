#!/usr/bin/env python3
"""A build never writes over a file that it reads: each command that writes, each name that one file can have, each kind of file."""
import os, stat, subprocess, sys, tempfile
L = os.path.abspath('bin/lunula'); fails = 0
MAC = sys.platform == 'darwin'
LIB = 'nat.dylib' if MAC else 'nat.so'

def fail(*msg):
    global fails; fails += 1; print('  FAIL', *msg)

def tree(d):
    """path -> what is there: the bytes of a file, or the target of a link"""
    out = {}
    for folder, dirs, names in os.walk(d):
        for n in names + [x for x in dirs if os.path.islink(f'{folder}/{x}')]:
            p = f'{folder}/{n}'; out[os.path.relpath(p, d)] = os.readlink(p) if os.path.islink(p) else open(p, 'rb').read()
    return out

def run(args, cwd, **env):
    return subprocess.run([L, *args], cwd=cwd, env={**os.environ, **env}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')

def refused(d, *args, names, cwd='.', **env):
    """an error that names the file and tells what to do, and no file changes"""
    before = tree(d); r = run(args, f'{d}/{cwd}', **env)
    if r.returncode != 1 or names not in r.stdout or 'different name' not in r.stdout or '-o' not in r.stdout: fail(f'{args} {env}: status {r.returncode}\n{r.stdout[-500:]}')
    after = tree(d)
    if after != before: sys.exit(f'  FAIL {args} {env} changed {[k for k in {**before, **after} if before.get(k) != after.get(k)]}') # the next cases need these files

def built(d, *args, out, head, **env):
    """the build works, and `out` starts with `head`"""
    r = run(args, d, **env)
    if r.returncode or not open(f'{d}/{out}', 'rb').read().startswith(head): fail(f'{args} {env}: status {r.returncode}\n{r.stdout[-500:]}')

HELLO = '(defn main [] (println "src"))\n'
PROGRAM = HEAD = b'\xcf\xfa\xed\xfe' if MAC else b'\x7fELF'
WAYS = [([], PROGRAM), (['--target', 'wasm32'], b'\0asm'), (['--emit-ir'], b'; '), (['--emit-mir'], b'\nfn '), (['--emit-mir-opt'], b'\nfn ')]

with tempfile.TemporaryDirectory() as d:
    def put(name, text): os.makedirs(os.path.dirname(f'{d}/{name}'), exist_ok=True); open(f'{d}/{name}', 'w').write(text)
    for f in ('a.lun', 'mine', 'm.wasm', 'm.ll', 'm.mir', 'sub/s.lun'): put(f, HELLO)
    put('mod.lun', '(use m)\n(defn main [] (println (m/f)))\n'); put('m.lun', '(include "part.lun")\n(defn f [] -> i64 (g))\n'); put('part.lun', '(defn g [] -> i64 7)\n')
    put('text.lun', '(defmacro text [] (read-file "text.txt"))\n(defn main [] (println (text)))\n'); put('text.txt', 'hello')
    put('ext.lun', f'(extern nat [i64] -> i64 :from "./{LIB}")\n(extern idle [i64] -> i64 :from "idle")\n(defn main [] (println (nat 1)))\n')
    put(LIB, 'a library'); put(LIB.replace('nat', 'idle'), 'a library')
    os.symlink('a.lun', f'{d}/link'); os.link(f'{d}/a.lun', f'{d}/hard'); os.symlink('.', f'{d}/folder'); os.symlink('m.lun', f'{d}/link-m')

    for how, _ in WAYS:
        for out in ('a.lun', './a.lun', 'sub/../a.lun', f'{d}/a.lun', 'folder/a.lun', 'link', 'hard') + (('A.LUN',) if os.path.exists(f'{d}/A.LUN') else ()):
            refused(d, 'build', *how, 'a.lun', '-o', out, names='a.lun')
        refused(d, 'build', *how, 'link', '-o', 'a.lun', names='link')
        refused(d, 'build', *how, 'mod.lun', '-o', 'm.lun', names='m.lun')
        refused(d, 'build', *how, 'mod.lun', '-o', 'part.lun', names='part.lun')
        refused(d, 'build', *how, 'mod.lun', '-o', 'link-m', names='m.lun')
        refused(d, 'build', *how, 'text.lun', '-o', 'text.txt', names='text.txt')
    for lib in (LIB, LIB.replace('nat', 'idle')): refused(d, 'build', 'ext.lun', '-o', lib, names=lib)
    refused(d, 'build', 'a.lun', '-o', 'a.lun', names='a.lun', LUNULA_BACKEND='llvm')
    refused(d, 'emit-llvm', 'a.lun', 'folder/a.lun', names='a.lun'); refused(d, 'emit-llvm', 'mod.lun', 'm.lun', names='m.lun')

    for how, _ in WAYS:                        # a device stays a device, also for root
        r = run(['build', *how, 'a.lun', '-o', '/dev/null'], d)
        if r.returncode or not stat.S_ISCHR(os.stat('/dev/null').st_mode): fail(f'{how} -o /dev/null: status {r.returncode}\n{r.stdout[-500:]}')

    # the name without -o
    refused(d, 'build', 'mine', names='mine'); refused(d, 'build', '../mine', '-o', '../mine', names='mine', cwd='sub')
    refused(d, 'build', '--target', 'wasm32', 'm.wasm', names='m.wasm')
    refused(d, 'build', '--emit-ir', 'm.ll', names='m.ll'); refused(d, 'build', '--emit-mir', 'm.mir', names='m.mir'); refused(d, 'build', '--emit-mir-opt', 'm.mir', names='m.mir')

    # the library of the compiler, in a copy
    os.mkdir(f'{d}/home'); subprocess.run(['cp', '-R', 'std', f'{d}/home/std'], check=True)
    refused(d, 'build', 'a.lun', '-o', 'home/std/core.lun', names='core.lun', LUNULA_HOME=f'{d}/home')

    # a file that this program does not read is no problem: an old program, also behind a link, and a source with the same name in another folder
    put('sub/mine', HELLO)
    r = run(['build', '../mine'], f'{d}/sub')
    if r.returncode or not open(f'{d}/sub/mine', 'rb').read().startswith(PROGRAM): fail('the default name in another folder', r.stdout)
    os.symlink('old', f'{d}/to-old')
    for how, head in WAYS:
        put('old', 'x' * 9)
        for _ in range(2): built(d, 'build', *how, 'a.lun', '-o', 'old', out='old', head=head)
        built(d, 'build', *how, 'a.lun', '-o', 'to-old', out='to-old', head=head)
    for _ in range(2): built(d, 'emit-llvm', 'a.lun', 'old.ll', out='old.ll', head=b'')
    for _ in range(2): built(d, 'build', 'a.lun', out='a', head=PROGRAM)
    if subprocess.run([f'{d}/a'], capture_output=True, text=True).stdout != 'src\n': fail('the program after a second build')

    # commands that only run or check leave every file as it is
    before = tree(d)
    for args in (['run', 'mine'], ['check', 'mine'], ['verify', 'mine'], ['audit', 'mine'], ['expand', 'mine'], ['test', 'mine'], ['fmt', '--check', 'mine']): run(args, d)
    if tree(d) != before: fail('a command that must not write changed a file')
print(f'the output of a build: {fails} failed'); sys.exit(fails != 0)
