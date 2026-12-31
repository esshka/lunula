#!/usr/bin/env python3
"""Compare Lunula with Rust: python3 bench/compare.py [runs] [names...]. Needs rustc.

Each bench/X.rs is a twin of bench/X.lun. Both must print the same text.
"""
import os, pathlib, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

os.chdir(pathlib.Path(__file__).parent.parent)
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
NAMES = sys.argv[2:] or sorted(p.stem for p in pathlib.Path("bench").glob("*.rs"))


def build(name):
    subprocess.run(["bin/lunula", "build", f"bench/{name}.lun", "-o", f"build/{name}"], check=True)
    subprocess.run(["rustc", "-Copt-level=3", "-Ccodegen-units=1", f"bench/{name}.rs", "-o", f"build/{name}-rs"], check=True)


def cpu_seconds(exe):
    # CPU time, not wall time: other programs on the machine disturb it less.
    p = subprocess.Popen([exe], stdout=subprocess.PIPE, text=True)
    out = p.stdout.read()
    _, status, use = os.wait4(p.pid, 0)
    p.returncode = os.waitstatus_to_exitcode(status)
    if p.returncode != 0:
        sys.exit(f"{exe} failed with status {p.returncode}")
    return use.ru_utime + use.ru_stime, out


with ThreadPoolExecutor(4) as pool:
    list(pool.map(build, NAMES))
print(f"best CPU time of {RUNS} runs\n\n{'':12}{'lunula':>10}{'rust':>10}{'lunula/rust':>14}")
product = 1.0
for name in NAMES:
    # Alternate the two, so that heat and load hit both.
    runs = [(cpu_seconds(f"build/{name}"), cpu_seconds(f"build/{name}-rs")) for _ in range(RUNS)]
    if len({out for pair in runs for _, out in pair}) != 1:
        sys.exit(f"{name}: the two programs print different results")
    a, b = (min(pair[k][0] for pair in runs) for k in (0, 1))
    product *= a / b
    print(f"{name:12}{a * 1000:7.0f} ms{b * 1000:7.0f} ms{a / b:13.2f}x")
print(f"{'mean':12}{product ** (1 / len(NAMES)):33.2f}x")
