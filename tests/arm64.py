#!/usr/bin/env python3
"""The ARM64 encoder against tests/arm64.txt, a table made by clang. `tests/arm64.py --update` makes the table again."""
import os, re, subprocess, sys, tempfile
got = [l.split(' | ') for l in subprocess.run(['bin/lunula', 'run', 'tests/arm64.lun'], capture_output=True, text=True, check=True).stdout.splitlines()]
table = 'tests/arm64.txt'
if '--update' in sys.argv:
    with tempfile.TemporaryDirectory() as d:
        out = []
        for _, asm in got:
            open(f'{d}/a.s', 'w').write(asm.replace('; ', '\n') + '\n')
            subprocess.run([os.environ.get('CC', 'clang'), '--target=arm64-apple-macos', '-c', f'{d}/a.s', '-o', f'{d}/a.o'], check=True)
            text = subprocess.run(['objdump', '-d', f'{d}/a.o'], capture_output=True, text=True).stdout
            out.append(' '.join(re.findall(r'^\s*[0-9a-f]+: ([0-9a-f]{8})', text, flags=re.M)) + ' | ' + asm)
    open(table, 'w').write('\n'.join(out) + '\n')
want = [l.split(' | ') for l in open(table).read().splitlines()]
bad = [(g, w) for g, w in zip(got, want) if g != w]
for g, w in bad: print('  FAIL', g[1], 'is', g[0], 'but clang has', w[0])
if len(got) != len(want): print(f'  FAIL {len(got)} instructions, but the table has {len(want)}')
print(f'{len(got)} instruction forms, {len(bad)} wrong')
sys.exit(bool(bad) or len(got) != len(want))
