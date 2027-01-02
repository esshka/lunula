"""Compare real library calls across backends and observe the taken branch in a private std copy."""
import base64
import ctypes
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

windows = sys.platform == 'win32'
machine = platform.machine().lower()
compiler = 'bin/lunula.exe' if windows else 'bin/lunula'
source = 'tests/cpu.lun'


def expected_features():
    if sys.platform == 'darwin' and machine == 'arm64':
        def feature(name):
            return subprocess.check_output(['sysctl', '-n', name]).strip() == b'1'
        return 2 | (64 * feature('hw.optional.arm.FEAT_SHA256')) | (128 * feature('hw.optional.armv8_crc32'))
    if sys.platform == 'linux':
        if machine == 'aarch64':
            return ctypes.CDLL(None).getauxval(16) & 194
        if machine == 'x86_64':
            flags = next(line.split() for line in Path('/proc/cpuinfo').read_text().splitlines()
                         if line.startswith('flags'))
            sha = 'sha_ni' in flags and 'ssse3' in flags
            return 2 | (4 * ('ssse3' in flags)) | (64 * sha) | (128 * ('sse4_2' in flags))
    if windows:
        if 'TEST_CPU_ECX' in os.environ:
            ecx = int(os.environ['TEST_CPU_ECX'])
            ebx = int(os.environ['TEST_CPU_EBX'])
            shuffle = bool(ecx & (1 << 9))
            sha = shuffle and bool(ebx & (1 << 29))
            return 2 | (4 * shuffle) | (64 * sha) | (128 * bool(ecx & (1 << 20)))
        # Windows exposes SSE4.2 through IsProcessorFeaturePresent, but has no SHA flag.
        present = ctypes.windll.kernel32.IsProcessorFeaturePresent
        return 2 | (4 * bool(present(36))) | (128 * bool(present(38)))
    return 0


def reference(rows):
    lengths = [*range(301), 511, 512, 513, 1000, 4095, 4096, 4097]
    assert len(rows) == len(lengths)
    for n, row in zip(lengths, rows):
        x = n + (42 if n <= 300 else 17)
        data = bytearray()
        crc = 0xffffffff
        for _ in range(n):
            x = (x * 1664525 + 1013904223) & 0xffffffff
            data.append(x >> 24)
            crc ^= data[-1]
            for _ in range(8):
                crc = (crc >> 1) ^ (0x82f63b78 if crc & 1 else 0)
        digest, actual, text, tail, _, _, _ = row.split(' ')
        assert digest == hashlib.sha256(data).hexdigest(), n
        assert int(actual) == crc ^ 0xffffffff, n
        assert text == base64.b64encode(data).decode(), n
        assert tail == hashlib.sha256(data[n//2:]).hexdigest(), n


def build(out, backend, portable, *args, home='.'):
    env = dict(os.environ, LUNULA_PORTABLE=str(int(portable)), LUNULA_BACKEND=backend, LUNULA_HOME=str(home))
    subprocess.run([compiler, 'build', *args, source, '-o', out], env=env, check=True, timeout=60)


def observe(std):
    # Mark the evaluation of an actual intrinsic operand. A feature bit alone cannot prove it ran.
    for module, operand, tag in [('crypto', 'raw/sha256-block h', 'sha'),
                                 ('hash', 'raw/crc32c p', 'crc'),
                                 ('enc', 'raw/base64 p', 'base64'),
                                 ('json', 'raw/json-scan (raw/add (core/cstr p-src) p-i)', 'json')]:
        path = std / (module + '.lun')
        code = path.read_text()
        assert code.count(operand) == 1
        op, arg = operand.split(' ', 1)
        path.write_text(code.replace(operand, f'{op} (do (eprintln "{tag}") {arg})'))


def run(exe, backend, portable, home, mask=None):
    build(exe, backend, portable, home=home)
    result = subprocess.run([exe], capture_output=True, text=True, check=True, timeout=20)
    flags, *rows = result.stdout.splitlines()
    flags = int(flags)
    expected = mask if mask is not None else (0 if portable else expected_features())
    if windows and not portable and mask is None and 'TEST_CPU_ECX' not in os.environ:
        print('Local Windows run checks SHA dispatch using the program flag. CI also compares it to CPUID.')
        expected |= flags & 64
    assert flags == expected, (flags, expected)
    hits = {tag for bit, tag in [(2, 'json'), (66, 'sha'), (128, 'crc')] if flags & bit == bit}
    if flags & (2 if machine in ('aarch64', 'arm64') else 4):
        hits.add('base64')
    observed = set(result.stderr.splitlines())
    mode = 'portable' if portable else ('restricted' if mask is not None else 'runtime')
    print(f'CPU dispatch {sys.platform} {machine} {backend} {mode} flags={flags} '
          f'observed={sorted(observed)} expected={sorted(hits)} lengths={len(rows)}', flush=True)
    assert observed == hits, (hits, result.stderr[:200])
    return rows


def cross(root):
    # A cross-build must probe the executing x86 CPU even when built on ARM.
    for target in ('linux-x86_64', 'windows-x86_64'):
        out = root / (target + '.exe')
        for portable in (False, True):
            build(out, 'own', portable, '--target', target)
            data = out.read_bytes()
            for instruction in ('0fa24989c3', '0f38cbd1', 'f2490f38f1c2', '66440fd7d0', '660f3800d1'):
                assert (bytes.fromhex(instruction) in data) != portable, (target, portable, instruction)


if not __debug__:
    raise SystemExit("CPU comparisons require Python assertions")

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    exe = root / ('cpu.exe' if windows else 'cpu')
    std = shutil.copytree('std', root / 'std')
    observe(std)
    own = windows or (sys.platform, machine) in [('darwin', 'arm64'), ('linux', 'x86_64'), ('linux', 'aarch64')]
    backends = (['own'] if own else []) + ([] if windows else ['llvm'])
    baseline = None
    for backend in backends:
        portable = run(exe, backend, True, root)
        if baseline is None:
            baseline = portable
            reference(baseline)
        assert portable == baseline
        observed = run(exe, backend, False, root)
        assert observed == baseline
        build(exe, backend, False)
        rows = subprocess.check_output([exe], text=True, timeout=20).splitlines()
        assert rows[1:] == baseline
    # Restrict real capabilities, never enabling an instruction the host may lack.
    cpu = std / 'cpu.lun'
    code = cpu.read_text()
    for allowed in (0, 2, 128):
        cpu.write_text(code.replace('(def features (detect))', f'(def features (bit-and (detect) {allowed}))'))
        fallback = run(exe, backends[0], False, root, expected_features() & allowed)
        assert fallback == baseline
    cross(root)
    wasm = root / 'cpu.wasm'
    build(wasm, 'own', False, '--target', 'wasm32')
    normal = wasm.read_bytes()
    build(wasm, 'own', True, '--target', 'wasm32')
    assert wasm.read_bytes() == normal
    out = subprocess.check_output(['node', 'tests/run-wasm.mjs', wasm], text=True, timeout=20)
    assert out.splitlines() == ['0', *baseline]
    print('cross-builds and wasm passed')
