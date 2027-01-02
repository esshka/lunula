"""Measure the effect of automatic standalone selection on the same Linux program."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile


def dynamic_only(source):
    switch = '(if (on-target "linux") (linux-order all) all)'
    if source.count(switch) != 1:
        raise ValueError("cannot isolate Linux standalone selection")
    return source.replace(switch, 'all')


def inspect(data, arch, dynamic):
    machine, loader = {
        'aarch64': (183, b'/lib/ld-linux-aarch64.so.1'),
        'x86_64': (62, b'/lib64/ld-linux-x86-64.so.2'),
    }[arch]
    assert data[:6] == b'\x7fELF\x02\x01' and struct.unpack_from('<H', data, 18)[0] == machine
    offset, = struct.unpack_from('<Q', data, 32)
    step, count = struct.unpack_from('<HH', data, 54)
    segments = {}
    for i in range(count):
        kind, _, start, _, _, size, _, _ = struct.unpack_from('<II6Q', data, offset + i * step)
        segments[kind] = data[start:start + size]
    if not dynamic:
        assert 2 not in segments and 3 not in segments and b'libc.so' not in data
        return
    assert segments[3] == loader + b'\0'
    tags = list(struct.iter_unpack('<QQ', segments[2]))
    # The ELF writer maps its string table in the first segment at file offset zero.
    strings = next(value for tag, value in tags if tag == 5)
    needed = [data[strings + value:].split(b'\0', 1)[0] for tag, value in tags if tag == 1]
    assert b'libc.so.6' in needed, needed


def measure(root, control, env):
    arch = os.uname().machine
    exe = root / 'hello'
    sizes, outputs = [], []
    for compiler in (control, Path('bin/lunula')):
        subprocess.run([compiler, 'build', 'examples/hello.lun', '-o', exe], env=env, check=True)
        data = exe.read_bytes()
        inspect(data, arch, compiler == control)
        sizes.append(len(data))
        outputs.append(subprocess.check_output([exe], timeout=10))
    assert outputs[0] == outputs[1] and outputs[0].startswith(b'hello, world\n')
    before, after = sizes
    print(f"{arch} LUNULA_HOME={env['LUNULA_HOME']} examples/hello.lun: "
          f"dynamic {before}, standalone {after}, delta {after - before:+} bytes")


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('ELF checks require Python assertions')
    with tempfile.TemporaryDirectory(dir='build') as folder:
        root = Path(folder)
        env = dict(os.environ, LUNULA_HOME='.', LUNULA_BACKEND='own', PATH='/nonexistent')
        main = shutil.copytree('compiler', root / 'compiler') / 'main.lun'
        main.write_text(dynamic_only(main.read_text()))
        control = root / 'dynamic-only'
        subprocess.run(['bin/lunula', 'build', main, '-o', control], env=env, check=True)
        # Pin both paths explicitly because the comparison compiler lives outside bin/.
        for home in ('.', 'bin/..'):
            measure(root, control, dict(env, LUNULA_HOME=home))
