#!/usr/bin/env python3
"""Run with a checkout of github.com/toml-lang/toml-test (see docs/LANGUAGE.md)."""
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def compare(actual, wanted):
    if isinstance(wanted, list):
        return (isinstance(actual, list) and len(actual) == len(wanted)
                and all(compare(a, w) for a, w in zip(actual, wanted)))
    if not isinstance(wanted, dict) or not isinstance(actual, dict) or actual.keys() != wanted.keys():
        return False
    if not isinstance(wanted.get('type'), str):
        return all(compare(actual[k], w) for k, w in wanted.items())
    kind = wanted['type']
    if actual['type'] != kind:
        return False
    a, w = actual['value'], wanted['value']
    if kind == 'float':
        a, w = float(a), float(w)
        return (math.isnan(a) and math.isnan(w)) or (a == w and math.copysign(1, a) == math.copysign(1, w))
    if kind in ('datetime', 'datetime-local', 'time-local'):
        # e.g. .6 and .600 are the same fraction of a second.
        def trim(text):
            return re.sub(r'\.\d+', lambda m: m[0].rstrip('0').rstrip('.'), text)
        return trim(a) == trim(w)
    return a == w


def run(folder, version, tmp):
    paths = [folder / line for line in (folder / ('files-toml-' + version)).read_text().splitlines()
             if line.endswith('.toml')]
    # Embed the original bytes, including invalid UTF-8 and NUL, on both targets.
    src = tmp / 'fixtures.lun'
    with src.open('w') as f:
        f.write((ROOT / 'tests/toml-test.lun').read_text())
        for i, path in enumerate(paths):
            if i % 40 == 0:
                print(f'(defn part{i} []', file=f)
            data = ''.join(f'\\x{b:02x}' for b in path.read_bytes())
            modern = 'true' if version == '1.1.0' else 'false'
            print(f'(fixture "{data}" {modern})', file=f)
            if i % 40 == 39 or i == len(paths) - 1:
                print(')', file=f)
        print('(defn main []', *(f'(part{i})' for i in range(0, len(paths), 40)), ')', file=f)
    lunula = str(ROOT / 'bin/lunula')
    native = subprocess.check_output([lunula, 'run', src])
    wasm = tmp / 'fixtures.wasm'
    subprocess.run([lunula, 'build', '--target', 'wasm32', src, '-o', wasm], check=True)
    other = subprocess.check_output(['node', ROOT / 'tests/run-wasm.mjs', wasm])
    if native != other:
        raise SystemExit(f'{version}: wasm32 output differs from native')
    lines = native.splitlines()
    if len(lines) != len(paths) or not lines:
        raise SystemExit(f'{version}: got {len(lines)} results for {len(paths)} fixtures')
    passed = [0, 0]
    total = [0, 0]
    for path, line in zip(paths, lines):
        actual = json.loads(line)
        valid = path.relative_to(folder).parts[0] == 'valid'
        total[valid] += 1
        wanted = json.loads(path.with_suffix('.json').read_bytes()) if valid else None
        if compare(actual, wanted) if valid else isinstance(actual, str):
            passed[valid] += 1
        else:
            print('FAIL', path.relative_to(folder), str(actual)[:400], 'expected', str(wanted)[:400])
    print(f'TOML {version} native == wasm32, valid + round trip {passed[1]}/{total[1]}, invalid {passed[0]}/{total[0]}')
    return passed == total


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as d:
        results = [run(Path(sys.argv[1]) / 'tests', v, Path(d)) for v in ('1.0.0', '1.1.0')]
        sys.exit(not all(results))
