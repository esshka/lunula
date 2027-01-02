#!/usr/bin/env python3
"""Chosen keys do not make a Map slow: each run has a secret of its own, and nothing else of a program depends on it."""
import os, random, subprocess, sys, tempfile
from native import OWN
BACKENDS = ['own', 'llvm'] if OWN else ['llvm']
PLAIN = {k: v for k, v in os.environ.items() if k != 'LUNULA_HASH_SEED'}
fails = 0
def check(ok, what, *seen):
    global fails
    if not ok: fails += 1; print('  FAIL', what, *(str(s)[-600:] for s in seen))
def sh(*cmd, **env):
    r = subprocess.run(cmd, env={**PLAIN, **env}, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else f'status {r.returncode}: {r.stdout[-300:]}{r.stderr[-600:]}'
def build(src, out, *opts, **env):
    r = sh('bin/lunula', 'build', *opts, src, '-o', out, **env); check(not r.startswith('status'), f'build {src}', r); return out

with tempfile.TemporaryDirectory() as d:
    keys = {b: build('tests/keys.lun', f'{d}/keys-{b}', LUNULA_BACKEND=b) for b in BACKENDS}
    for b, p in keys.items():
        for seed in ['', '1', str(random.randrange(1 << 60))]:
            r = sh(p, 'old', LUNULA_HASH_SEED=seed); check(not r.startswith('status'), f'chosen keys cost too much with {b} and seed {seed!r}', r)
        # who knows the secret can still choose keys, but they are bad only for this secret
        sh(p, 'find', f'{d}/found', LUNULA_HASH_SEED='known')
        cost = lambda seed: [int(x) for x in sh(p, 'use', f'{d}/found', LUNULA_HASH_SEED=seed).split()]
        check(min(cost('known')) > 10000, 'the secret that the keys were chosen for', cost('known'))
        for seed in ['', '1', 'knows']: check(len(cost(seed)) == 2 and max(cost(seed)) <= 150, f'keys for a different secret with {b} and seed {seed!r}', cost(seed))

    # the output is the same with each secret, and right
    order = [build('tests/order.lun', f'{d}/order-{b}', LUNULA_BACKEND=b) for b in BACKENDS] + [build('tests/order.lun', f'{d}/order-hot', '--checked-arith')]
    runs = [[p] for p in order] + [['node', 'tests/run-wasm.mjs', build('tests/order.lun', f'{d}/order.wasm', '--target', 'wasm32')]]
    outs = [sh(*r, LUNULA_HASH_SEED=seed) for r in runs for seed in ['', '1', '2']]
    check(len(set(outs)) == 1 and outs[0].startswith('12 21\n'), 'the order of a Map with each backend and seed', outs[0][:300], *[o for o in outs if o != outs[0]])
    v = [0, 1, -1, 3, 2**32 - 1, 2**32, -2**32, -2**32 - 1, 6148914691236517205, -7046029254386353131, 2**63 - 1, -2**63]
    check(outs[0].splitlines()[-1].split() == [str(a * b >> 64) for a in v for b in v], 'the high half of a product', outs[0].splitlines()[-1])

    # each run has a different secret, or the one of LUNULA_HASH_SEED
    for r, arg in [(r, ['hashes']) for r in runs]:
        drawn = [sh(*r, *arg).split()[-3:] for _ in range(5)]
        check(len({h for x in drawn for h in x}) == 15, 'a different secret in each run', r, drawn)
        check(len({sh(*r, *arg, LUNULA_HASH_SEED='7') for _ in range(3)}) == 1, 'the same secret with LUNULA_HASH_SEED', r)
    check(len({sh(p, 'hashes', LUNULA_HASH_SEED='7') for p in order}) == 1, 'native backends calculate the same hash')
    bad = f"""const env = {{ lunula_write() {{}}, lunula_random: () => 5n }};
WebAssembly.instantiate(require('fs').readFileSync('{d}/order.wasm'), {{ env }}).then(() => console.log('runs'), e => console.log('stops'))"""
    check(sh('node', '-e', bad) == 'stops\n', 'a host whose numbers are all the same')

    # the compiler uses a Map for almost everything: its output is the same with each secret
    out = lambda seed, how: open(build(*how, LUNULA_HASH_SEED=seed), 'rb').read()
    full = ('compiler/main.lun', f'{d}/c') if OWN else ('compiler/main.lun', f'{d}/c.ll', '--emit-ir')
    for how in [full, ('compiler/main.lun', f'{d}/c.wasm', '--target', 'wasm32')]:
        check(len({out(seed, how) for seed in ['', '1', '2']}) == 1, 'the compiler gives the same bytes with each secret', how)

    # no cost without a Map, and no capability with one
    open(f'{d}/no.lun', 'w').write('(defn main [] (def v [1 2]) (println "hi " (.len v)))')
    open(f'{d}/pure.lun', 'w').write('(defn f [s str] -> i64 :with [pure] (def m (new (Map str i64))) (.put m s 1) (.get-or m "a" 0))\n(defn main [] :with [pure] (println (f "a")))')
    names = lambda src, *opts: [n for n in (b'getentropy', b'lunula_random', b'LUNULA_HASH_SEED') if n in open(build(f'{d}/{src}.lun', f'{d}/p', *opts), 'rb').read()]
    check(names('no') == [] and names('no', '--target', 'wasm32') == [], 'a program without a Map asks for nothing')
    native = [b'LUNULA_HASH_SEED']
    if not (OWN and sys.platform == 'linux' and os.environ.get('LUNULA_BACKEND') != 'llvm'):
        native.insert(0, b'getentropy')                      # tests/standalone.py checks the direct system call
    check(names('pure') == native and names('pure', '--target', 'wasm32') == [b'lunula_random'], 'a program with a Map', names('pure'))
    audit = sh('bin/lunula', 'audit', f'{d}/pure.lun')
    check('whole program: pure' in audit and 'main: pure -> pure' in audit, 'a Map needs no capability', audit)
    # nobody outside of std/ can read or change the secret, or another variable of the library
    for code in ['(println (core/draw-secret 0))', '(println core/secret-a)', '(set! core/secret-b 0)', '(println (core/stir 0))', '(set! core/out-len 40)', '(set! fs/input (new (Vec fs/Reader)))']:
        open(f'{d}/draw.lun', 'w').write(f'(defn main [] :with [pure] {code})')
        r = sh('bin/lunula', 'check', f'{d}/draw.lun'); check('private_symbol' in r, 'a private part of the library', code, r)
print(f'keys: {fails} failed')
sys.exit(fails != 0)
