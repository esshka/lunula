#!/usr/bin/env python3
"""Build on any host. On Linux x86-64 also check execution and the default against LLVM."""
import os, platform, struct, subprocess, tempfile
from pathlib import Path

linux = (platform.system(), platform.machine()) == ('Linux', 'x86_64')
with tempfile.TemporaryDirectory() as tmp:
    if linux:
        work = Path(tmp) / 'work'
        work.mkdir()
        for command, text, want in [('run', '(defn main [] (println 42))', b'42'),
                                    ('test', '(deftest "answer" (assert= 42 42))', b'1 test(s) passed')]:
            case = Path(tmp) / 'case.lun'
            case.write_text(text)
            result = subprocess.run(['bin/lunula', command, case if command == 'run' else tmp],
                                    env={**os.environ, 'PATH': '/nonexistent', 'TMPDIR': str(work)},
                                    capture_output=True, check=True)
            assert want in result.stdout and not result.stderr, result
            assert not list(work.iterdir())
        case.write_text('(defn main []   (println 42))\n')
        for args in [[case], ['--check', tmp]]:
            result = subprocess.run(['bin/lunula', 'fmt', *args], capture_output=True, check=True,
                                    env={**os.environ, 'PATH': '/nonexistent', 'TMPDIR': str(work)})
            assert not result.stderr and not list(work.iterdir()), result
        assert case.read_text() == '(defn main [] (println 42))\n'
    src = Path('tests/x64-elf.lun')
    def build(name, *opts, source=src, **env):
        path = Path(tmp) / name
        subprocess.run(['bin/lunula', 'build', source, '-o', path, *opts],
                       env={**os.environ, **env}, check=True)
        return path

    elf = build('elf', '--target', 'linux-x86_64', PATH='/nonexistent', LUNULA_BACKEND='own')
    def inspect(path):
        data = path.read_bytes()
        assert data[:6] == b'\x7fELF\x02\x01'
        kind, machine, version, entry, ph = struct.unpack_from('<HHIQQ', data, 16)
        assert (kind, machine, version) == (3, 62, 1)
        step, n = struct.unpack_from('<HH', data, 54)
        headers = [struct.unpack_from('<II6Q', data, ph + step*i) for i in range(n)]
        assert any(t == 1 and f == 5 and start <= entry < start + size
                   for t, f, _, start, _, size, _, _ in headers)
        assert all(f & 3 != 3 for t, f, *_ in headers)
        return data, headers

    data, headers = inspect(elf)
    assert all(t not in (2, 3) for t, *_ in headers)
    linked_src = Path(tmp) / 'dynamic.lun'
    linked_src.write_text(src.read_text().replace('(defn main []', '(defn main [] (ignore (sys/pid))'))
    dynamic = build('dynamic', '--target', 'linux-x86_64', source=linked_src, PATH='/nonexistent', LUNULA_BACKEND='own')
    linked, headers = inspect(dynamic)
    assert any(t == 3 and linked[p:p+size] == b'/lib64/ld-linux-x86-64.so.2\0'
               for t, _, p, _, _, size, _, _ in headers)
    if linux:
        # Exercise both directions of the closure ABI without a live edit or a timing race.
        hot = subprocess.run(['bin/lunula-hot', 'tests/x64-hot.lun'], capture_output=True, timeout=60,
                             env={**os.environ, 'LUNULA': str(Path('bin/lunula').resolve()),
                                  'LUNULA_HOT_TMP': str(work), 'LUNULA_BACKEND': 'llvm'})
        assert hot.returncode == 0 and hot.stdout == b'eight ticks\n', hot
        default = build('default', PATH='/nonexistent', LUNULA_BACKEND='')
        assert default.read_bytes() == data
        for program in [default, dynamic, build('llvm', LUNULA_BACKEND='llvm')]:
            assert subprocess.check_output([program], timeout=60) == b'Linux native\n9000000\n'
