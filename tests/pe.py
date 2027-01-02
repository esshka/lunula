"""Inspect the linker output directly, including two pages of relocations and the hot data export."""
from pathlib import Path
import os, struct, subprocess, tempfile


def inspect(path, dll):
    data = path.read_bytes()
    def word(offset, fmt='I'):
        return struct.unpack_from('<' + fmt, data, offset)[0]
    def name(offset):
        return data[offset:data.index(0, offset)].decode()
    def directory(i):
        return struct.unpack_from('<II', data, opt + 112 + i * 8)

    pe = word(60)
    opt = pe + 24
    assert data[:2] == b'MZ' and data[pe:pe+4] == b'PE\0\0'
    assert word(pe + 4, 'H') == 0x8664 and word(opt, 'H') == 0x20b
    assert word(pe + 8) == 0 and bool(word(pe + 22, 'H') & 0x2000) == dll
    assert word(opt + 56) == len(data) and word(opt + 16) == (0 if dll else 4103)
    base = word(opt + 24, 'Q')
    assert word(4098, 'i') + 4102 == 8192 and word(8192) == 42
    table, size = directory(1)
    imports = {}
    slots = set()
    for d in range(table, table + size - 20, 20):
        lookup, slot = word(d), word(d + 16)
        symbols = imports[name(word(d + 12))] = []
        while word(lookup, 'Q'):
            assert word(lookup, 'Q') == word(slot, 'Q')
            symbols.append(name(word(slot) + 2))
            slots.add(slot)
            lookup += 8
            slot += 8
        assert not word(slot, 'Q')
    assert imports['ws2_32.dll'] == ['WSAStartup'] and imports['kernel32.dll'] == ['Sleep']
    assert imports['bcrypt.dll'] == ['BCryptGenRandom']
    if not dll:
        assert imports['msvcrt.dll'] == ['_setmode', '__wgetmainargs', 'exit']
    assert slots == {p + 6 + word(p + 2, 'i') for p in range(4096, 8192) if data[p:p+2] == b'\xff%'}
    reloc, size = directory(5)
    end = reloc + size
    pointers = {}
    while reloc < end:
        stop = reloc + word(reloc + 4)
        assert reloc + 8 <= stop <= end and stop % 4 == 0
        for pos in range(reloc + 8, stop, 2):
            fix = word(pos, 'H')
            if fix:
                assert fix >> 12 == 10
                loc = word(reloc) + (fix & 4095)
                pointers[loc] = word(loc, 'Q') - base
        reloc = stop
    assert pointers == {12288: 4096, 16392: 8192}
    export, size = directory(0)
    if dll:
        assert name(word(word(export + 32))) == 'lunula_hot' and word(word(export + 28)) == 12288
    else:
        assert not export and not size


with tempfile.TemporaryDirectory() as tmp:
    program = Path(tmp) / 'fixture'
    subprocess.run(['bin/lunula', 'build', 'tests/pe.lun', '-o', program], check=True)
    for kind in ('exe', 'dll'):
        path = program.with_suffix('.' + kind)
        subprocess.run([program, kind, path], check=True)
        inspect(path, kind == 'dll')
        before = path.read_bytes()
        subprocess.run([program, kind, path], check=True)
        assert path.read_bytes() == before
    term = Path(tmp) / 'term.exe'
    subprocess.run(['bin/lunula', 'build', '--target', 'windows-x86_64', 'tests/term.lun', '-o', term], check=True)
    imports = term.read_bytes()
    for required in (b'GetConsoleMode', b'SetConsoleMode', b'ReadConsoleInputW', b'GetConsoleScreenBufferInfo'):
        assert required + b'\0' in imports, required
    for forbidden in (b'ioctl', b'tcgetattr', b'tcsetattr', b'__cxa_atexit', b'select'):
        assert forbidden + b'\0' not in imports, forbidden
    # Exercise the actual target and the shared encoder with no tools on PATH.
    env = dict(os.environ, PATH='', CC='no-such-compiler', LUNULA_BACKEND='own')
    for src, extra, suffix in [('examples/hello.lun', [], '.exe'), ('examples/hot.lun', ['--hot'], '.dll')]:
        out = Path(tmp) / ('native' + suffix)
        args = ['bin/lunula', 'build', '--target', 'windows-x86_64', *extra, src, '-o', out]
        subprocess.run(args, env=env, check=True)
        data = out.read_bytes()
        assert data[:2] == b'MZ' and b'msvcrt.dll\0' in data
        assert (b'lunula_hot\0' in data) == bool(extra)
        assert (b'__wgetmainargs\0' in data) != bool(extra)
        subprocess.run(args, env=env, check=True)
        assert out.read_bytes() == data
print('PE executable and DLL, imports, exports and base relocations passed')
