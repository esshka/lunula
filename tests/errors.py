#!/usr/bin/env python3
"""docs/ERRORS.md: each code of the compiler has a section, its first program gives that error first, its second compiles."""
import glob, re, subprocess, sys, tempfile
fails = 0

def fail(msg):
    global fails; fails += 1; print('  FAIL', msg)

def codes_of(src, d):
    """compile one program from the page; returns (exit status, the first error code, stderr)"""
    open(f'{d}/p.lun', 'w').write(src)
    first = src.split('\n')[0]
    cmd = ['build', '--target', 'wasm32', '-o', f'{d}/p.wasm'] if 'wasm32' in first else ['check', '--strict'] if '--strict' in first else ['check']
    r = subprocess.run(['bin/lunula', *cmd, f'{d}/p.lun'], capture_output=True, text=True)
    m = re.search(r'error\[(\w+)\]', r.stderr)
    return r.returncode, m and m.group(1), r.stderr

known = {c for f in glob.glob('compiler/*.lun') for c in re.findall(r'\((?:err|fail|diag|unproved)\s[^"]*"([a-z][a-z0-9_]*)"', open(f).read())}
page = re.split(r'^### `(\w+)`$', open('docs/ERRORS.md').read(), flags=re.M)[1:]
sections = dict(zip(page[::2], page[1::2]))
for c in sorted(known - set(sections)): fail(f'{c} is not on the page')
for c in sorted(set(sections) - known): fail(f'{c} is on the page, but the compiler never reports it')
with tempfile.TemporaryDirectory() as d:
    for c, text in sections.items():
        progs = re.findall(r'^```lisp\n(.*?)^```$', text, flags=re.M | re.S)
        if len(progs) != 2: fail(f'{c} needs a bad program and a fix, has {len(progs)}'); continue
        rc, got, out = codes_of(progs[0], d)
        if rc == 0 or got != c: fail(f'{c}: the bad program gave {got or "no error"}\n{out}')
        rc, got, out = codes_of(progs[1], d)
        if rc or out: fail(f'{c}: the fix does not compile\n{out}')
print(f'{len(sections)} error codes, {fails} failed')
sys.exit(fails != 0)
