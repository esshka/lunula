#!/usr/bin/env python3
"""Check stderr separately from stdout and check UTC and arithmetic against Python."""
import datetime
import json
import random
import subprocess
import tempfile
import time


def logs(folder):
    exe = folder + '/log'
    subprocess.run(['bin/lunula', 'build', 'tests/log.lun', '-o', exe], check=True)
    name = 'Jó "a\\b" € 😀'
    start = int(time.time())
    r = subprocess.run([exe, '--name', name], capture_output=True, text=True, check=True)
    end = int(time.time())
    assert r.stdout == '', r.stdout
    text, warning, error, final = r.stderr.split('\n')
    assert final == ''
    stamp, rest = text.split(' ', 1)
    assert rest == r'INFO step 1\nnext\r', text
    times = [stamp]
    for line, level, message in [(warning, 'WARN', 'step 2 ' + name + '\n\t\0'), (error, 'ERROR', 'step 3')]:
        obj = json.loads(line)
        times.append(obj.pop('time'))
        assert obj == dict(level=level, message=message), obj
    for stamp in times:
        utc = datetime.datetime.strptime(stamp, '%Y-%m-%dT%H:%M:%SZ')
        assert start <= utc.replace(tzinfo=datetime.timezone.utc).timestamp() <= end, stamp


def pairs():
    rng = random.Random(42)
    edges = [0, 1, 2, 10**9 - 1, 10**9, 10**9 + 1, 2**63, 10**90 - 1, 10**90, 10**90 + 1]
    for a in edges:
        for b in edges[1:]:
            yield a, b
    for bits in [8, 64, 128, 512, 2048, 4096]:
        for _ in range(12):
            a = rng.getrandbits(bits)
            b = rng.getrandbits(rng.randint(1, bits)) or 1
            yield a, b
            yield a * b, b


def integers(folder):
    exe = folder + '/bigint'
    subprocess.run(['bin/lunula', 'build', '--checked-arith', 'tests/bigint.lun', '-o', exe], check=True)
    cases = [(x, y) for a, b in pairs() for x in (a, -a) for y in (b, -b)]
    data = ''.join(f'{a} {b}\n' for a, b in cases)
    lines = subprocess.check_output([exe], input=data, text=True).splitlines()
    assert len(lines) == len(cases), (len(lines), len(cases))
    for (a, b), line in zip(cases, lines):
        want = [a + b, a - b, a * b, a // b, a % b, (a > b) - (a < b), a, b]
        assert line == ' '.join(map(str, want)), (a, b, want, line)
    print(f'{len(cases)} signed integer pairs agree with Python')


with tempfile.TemporaryDirectory() as folder:
    logs(folder)
    integers(folder)
