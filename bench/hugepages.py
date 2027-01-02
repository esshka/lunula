"""After make, run python3 bench/hugepages.py on native Linux with THP in madvise mode."""
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import tempfile
import time

ROUNDS = 12
THP = Path('/sys/kernel/mm/transparent_hugepage')


def setting(name):
    try:
        return (THP / name).read_text().strip()
    except OSError:
        return 'unavailable'


def environment(enabled, index):
    env = dict(os.environ, LUNULA_HASH_SEED=f'bench-{index}')
    env.pop('LUNULA_HUGEPAGES', None)
    if not enabled:
        env['LUNULA_HUGEPAGES'] = '0'
    return env


def sample(exe, enabled):
    # Reading smaps takes time. Only sample the separate warm-up runs.
    peak = 0
    with subprocess.Popen([exe], env=environment(enabled, -1), stdout=subprocess.PIPE) as child:
        rollup = Path(f'/proc/{child.pid}/smaps_rollup')
        deadline = time.monotonic() + 30
        while child.poll() is None:
            if time.monotonic() > deadline:
                child.kill()
                raise TimeoutError(exe)
            try:
                for line in rollup.read_text().splitlines():
                    if line.startswith('AnonHugePages:'):
                        peak = max(peak, int(line.split()[1]))
            except (ProcessLookupError, FileNotFoundError):
                pass  # can exit between poll and read
            time.sleep(.002)
        if child.returncode:
            raise RuntimeError(f'{exe} exited with {child.returncode}')
        return child.stdout.read(), peak


def measure(exe, usage):
    output, before = sample(exe, False)
    other, after = sample(exe, True)
    if output != other:
        raise ValueError(f'{exe.name} warm-up output differs')
    runs = [[], []]
    for i in range(ROUNDS):
        # Alternate execution order. The helper reports off, then on, in both cases.
        r = subprocess.run([usage, str(i % 2), exe], env=environment(False, i),
                           capture_output=True, check=True, timeout=60)
        if r.stdout.split(b'\0') != [output, output]:
            raise ValueError(f'{exe.name} output differs at round {i}')
        off, on = r.stderr.splitlines()
        for enabled, row in enumerate((off, on)):
            cpu, wall, rss, faults = map(int, row.split())
            runs[enabled].append([cpu, wall, rss, faults])
    print(json.dumps(dict(program=exe.name, off=runs[0], on=runs[1], anon_huge_kib=[before, after])))
    peaks = [max(row[2] for row in group) for group in runs]
    times = [median(row[0] for row in group) for group in runs]
    ratios = [b[0] / a[0] for a, b in zip(*runs)]
    ratio = median(ratios)
    wins = sum(x < 1 for x in ratios)
    losses = sum(x > 1 for x in ratios)
    print(f'{exe.name:12} CPU us {times} paired {ratio:.3f} wins {wins}/{ROUNDS} '
          f'peak KiB {peaks} AnonHugePages KiB {[before, after]}', flush=True)
    failures = []
    if not min(peaks):
        failures.append('missing peak RSS')
    elif peaks[1] * 100 > peaks[0] * 105:
        failures.append('peak RSS grew over 5%')
    if ratio > 1.05 and losses >= 10:
        failures.append('repeatable CPU slowdown')
    gain = ratio < .95 and wins >= 10 and after >= before + 2048
    return gain, failures


os.chdir(Path(__file__).resolve().parents[1])
print(platform.uname(), 'page bytes', os.sysconf('SC_PAGESIZE'), 'THP', setting('enabled'),
      'PMD bytes', setting('hpage_pmd_size'), 'load', os.getloadavg())
print('Samples are [CPU us, wall us, peak RSS KiB, minor faults]. Each pair uses the same hash seed.')
gains, errors = [], []
with tempfile.TemporaryDirectory() as folder:
    usage = Path(folder) / 'usage'
    subprocess.run(['clang', '-O2', 'bench/usage.c', '-o', usage], check=True)
    sources = sorted(Path('bench').glob('*.lun'))
    if len(sources) < 13:
        raise RuntimeError('incomplete benchmark directory')
    for src in sources:
        exe = Path(folder) / src.stem
        subprocess.run(['bin/lunula', 'build', src, '-o', exe], check=True, timeout=60)
        gain, problems = measure(exe, usage)
        if gain:
            gains.append(src.stem)
        errors.extend(f'{src.stem} {problem}' for problem in problems)
print('Programs with repeatable gains and additional huge-page backing', gains)
if not gains:
    errors.append('No verified speedup with additional THP backing. Check THP policy and runner load.')
if errors:
    raise SystemExit('\n'.join(errors))
