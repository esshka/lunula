#!/usr/bin/env python3
"""lunula test: folders, several files, tests that fail or crash, and files with errors."""
import os, re, subprocess, sys, tempfile
L = os.path.abspath('bin/lunula'); fails = 0

def check(args, want_rc, *want):
    """each text of `want` must be in the output, in this order"""
    global fails
    r = subprocess.run([L, 'test', *args], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    at = 0
    for w in want:
        i = r.stdout.find(w, at)
        if i < 0: break
        at = i + len(w)
    else:
        if r.returncode == want_rc: return
    fails += 1; print(f'  FAIL lunula test {args}: status {r.returncode}, want {want_rc} and {want}\n{r.stdout}')

def put(name, src):
    os.makedirs(os.path.dirname(f'{d}/{name}'), exist_ok=True); open(f'{d}/{name}', 'w').write(src)

with tempfile.TemporaryDirectory() as d:
    put('p/a.lun', '''(var n 0) (deftest "one" (inc! n) (assert= n 1)) (deftest "bad" (println "out") (assert= 1 2))
(deftest "index" (def v [1]) (var i 3) (println (at v i)))
(deftest "crash" (println (raw/load i64 (as Ptr (* (sys/argc) 8)) 0)))
(deftest "own globals" (inc! n) (assert= n 1))''')
    put("p/sub/b c'd.lun", '(deftest "sub" (assert= 1 1))')
    put('p/plain.lun', '(defn main [] (println 1))')
    put('p/.hidden/h.lun', '(deftest "hidden" (assert= 1 2))')
    put('broken/x.lun', '(deftest "broken" (nope))')
    put('none/m.lun', '(defn main [] (println 1))')
    check(['p/a.lun'], 1, 'test 2/5: bad\nout\n', 'assertion failed', 'failed with status 1\n', 'out of bounds', 'test 4/5: crash\n',
          'failed with status', 'test 5/5: own globals\n2 test(s) passed, 3 failed\n')
    check(['p/sub'], 0, 'test 1/1: sub\n1 test(s) passed\n')
    check(['p'], 1, 'p/a.lun\n', "p/sub/b c'd.lun\n", '3 test(s) passed, 3 failed\n')
    check(['p/'], 1, 'p/a.lun\n'); check(['.'], 1, '\nbroken/x.lun\n'[1:], '3 test(s) passed, 3 failed, 1 file(s) with errors\n')
    check(['p/sub', 'broken/x.lun'], 1, 'undefined_function', '1 test(s) passed, 1 file(s) with errors\n')
    check(['none'], 1, 'no (deftest'); check(['p/plain.lun'], 1, 'no (deftest'); check(['p/sub', 'gone.lun'], 1, 'cannot read gone.lun')
    if sys.platform == 'linux':                            # the 64 GiB of the allocator are not in the dump of a crash
        put('maps.lun', '(defn main [] (print (fs/read-text "/proc/self/smaps")))')
        r = subprocess.run([L, 'run', f'{d}/maps.lun'], capture_output=True, text=True)
        big = re.findall(r'(?m)^Size: +(\d+) kB(?:\n(?![0-9a-f]+-).*)*?\nVmFlags:(.*)', r.stdout)
        if any(int(size) > 1 << 21 and ' dd' not in flags for size, flags in big) or not big: fails += 1; print('  FAIL a dump has the memory that the allocator only reserves', big)
print(f'lunula test: {fails} failed'); sys.exit(fails != 0)
