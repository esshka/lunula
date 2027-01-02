#!/usr/bin/env python3
"""Compare the encoder to clang. --update rebuilds the table, --clang also checks it live."""
import os, struct, subprocess, sys, tempfile
from pathlib import Path

def assemble(forms):
    # One ELF section per case, so no disassembler or host-specific object tools are needed.
    src = '.intel_syntax noprefix\n' + ''.join(
        f'.section .case{i},"ax",@progbits\n{asm}\n' for i, (_, asm) in enumerate(forms))
    with tempfile.TemporaryDirectory() as d:
        obj = Path(d) / 'cases.o'
        subprocess.run([os.environ.get('CC', 'clang'), '--target=x86_64-linux-gnu', '-c',
                        '-x', 'assembler', '-', '-o', obj], input=src, text=True, check=True)
        data = obj.read_bytes()
    start, = struct.unpack_from('<Q', data, 40)
    size, n, names = struct.unpack_from('<HHH', data, 58)
    def section(i):
        pos = start + size * i
        name, = struct.unpack_from('<I', data, pos)
        a, length = struct.unpack_from('<QQ', data, pos + 24)
        return name, data[a:a+length]
    strings = section(names)[1]
    raw = {strings[k:].split(b'\0', 1)[0].decode(): b.hex() for k, b in map(section, range(n))}
    return [[raw[f'.case{i}'], asm] for i, (_, asm) in enumerate(forms)]

table = Path('tests/x64.txt')
out = subprocess.check_output(['bin/lunula', 'run', 'tests/x64.lun'], text=True)
got = [line.split(' | ') for line in out.splitlines()]
if '--update' in sys.argv or '--clang' in sys.argv:
    live = assemble(got)
    if '--update' in sys.argv:
        table.write_text(''.join(f'{b} | {s}\n' for b, s in live))
    if live != [line.split(' | ') for line in table.read_text().splitlines()]:
        sys.exit('clang disagrees with tests/x64.txt')
want = [line.split(' | ') for line in table.read_text().splitlines()]
for actual, expected in zip(got, want):
    if actual != expected: print('FAIL', actual, 'expected', expected)
print(f'{len(got)} x86-64 encodings, {len(want)} in the table')
sys.exit(not got or got != want)
