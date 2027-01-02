"""Check Linux executable selection and the kernel entry point without binutils."""
import os
from pathlib import Path
import shutil
import struct
import sys
import subprocess
import tempfile


def build(source, standalone=True, **env):
    path = root / "main.lun"
    if isinstance(source, Path):
        path = source
    else:
        path.write_text(source)
    subprocess.run(["bin/lunula", "build", path, "-o", exe], check=True,
                   env={**os.environ, **env})
    data = exe.read_bytes()
    assert data[:6] == b"\x7fELF\x02\x01"
    entry, offset = struct.unpack_from("<QQ", data, 24)
    size, count = struct.unpack_from("<HH", data, 54)
    headers = [struct.unpack_from("<II6Q", data, offset + i * size) for i in range(count)]
    kinds = {h[0] for h in headers}
    assert (2 in kinds, 3 in kinds) == (not standalone, not standalone), (source, kinds)
    assert any(h[0] == 1 and h[1] == 5 and h[3] <= entry < h[3] + h[5] for h in headers)
    assert all(h[1] & 3 != 3 for h in headers)
    if standalone:
        assert b"libc.so" not in data and b"libm.so" not in data
    else:
        assert b"libc.so" in data
    return data


def run(out, status=0, err=b"", args=(), scratch=False):
    result = subprocess.run([exe, *args], capture_output=True, timeout=10)
    assert (result.returncode, result.stdout, result.stderr) == (status, out, err), result
    if scratch and "--scratch" in sys.argv:
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(exe, Path(tmp) / "program")
            (Path(tmp) / "Dockerfile").write_text("FROM scratch\nCOPY program /program\n")
            image = subprocess.check_output(["docker", "build", "--pull=false", "--network=none",
                                             "--quiet", tmp], text=True).strip()
            result = subprocess.run(["docker", "run", "--rm", "--pull=never", "--network=none",
                                     "--cpus=1", "--memory=2g", image, "/program", *args],
                                    capture_output=True, timeout=60)
            assert (result.returncode, result.stdout, result.stderr) == (status, out, err), result


def memory_use():
    # Measure the child itself. Builds and Python can have a higher peak than the program.
    with subprocess.Popen([exe]) as child:
        _, status, used = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
        assert child.returncode == 0
        return used


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    exe = root / "program"
    hello = build(Path("examples/hello.lun"))
    print(f"{os.uname().machine} hello.lun: {len(hello)} bytes")
    run(b"hello, world\nlisp lisp lisp \n  code: 2\n  is: 2\n  data: 1\nsum of squares: 30\n", scratch=True)
    build('''
(defn main [] -> i64
  (var sum 0)
  (for [i 1 (+ 100 (sys/argc))] (+= sum (* i i)))
  (println (sys/arg 1) " " sum)
  (eprint "done")
  (print "last")
  37)
''')
    run(b"squares 348551\nlast", 37, b"done", ["squares"], scratch=True)
    build('(defn main [] (print "before") (sys/exit 23))')
    run(b"before", 23)
    build('(defn main [] (println (sys/env "LUNULA_SAMPLE")))')
    check_env = subprocess.check_output([exe], env={"LUNULA_SAMPLE_": "other", "LUNULA_SAMPLE": "yes"})
    assert check_env == b"yes\n"
    assert subprocess.check_output([exe], env={}) == b"\n"
    build('(defn main [] (println "lambda"))', False, LUNULA_HEAP="keep")
    run(b"lambda\n")
    build('(defn main [] (println 1.25))', False)
    run(b"1.25\n")
    build('(defn main [] (net/close -1))', False)
    run(b"")
    build('(extern getpid [] -> i32) (defn main [] (println (> (getpid) 0)))', False)
    run(b"true\n")

    # Even an extern with the name and signature of a supported runtime call needs libc.
    build('(extern (len "strlen") [Ptr] -> i64) (defn main [] (println (len (core/cstr "abc"))))', False)
    run(b"3\n")
    build('(defn main [] (println "fallback"))', False, LUNULA_BACKEND="llvm")
    run(b"fallback\n")
    build('(defn main [] (println "checked"))', False, LUNULA_HEAP="check")
    run(b"checked\n")

    dead = build('''
(extern getpid [] -> i32)
(defn unused [x i64] (println "unreachable branch" (getpid)) (unused (+ x 1)))
(defn main [] (when false (unused 0)) (println "live"))
''')
    assert b"unreachable branch" not in dead
    run(b"live\n")

    # Grow across the small-block cutoff and the output buffer. Both copies overlap.
    build('''
(defn main []
  (def v [1 2 3])
  (.insert v 0 9)
  (ignore (.remove v 1))
  (println (at v 0) (at v 1) (at v 2))
  (def b (new Bytes))
  (for [i 0 80000] (.push b (+ 65 (% i 26))))
  (print "start" (.to-str b) "end"))
''')
    run(b"923\nstart" + bytes(65 + i % 26 for i in range(80000)) + b"end")

    # A hint on just part of the mapping would break the next mremap.
    data = build('''
(defn main []
  (def pooled (new Bytes 8192))
  (.push pooled 73)
  (.reserve pooled 2097152)
  (.reserve pooled 8388608)
  (assert= (at pooled 0) 73)
  (def b (new Bytes 2097152))
  (def v (new (Vec i64) 131072))
  (for [i 0 262145] (.push v i))
  (.push b 42)
  (.reserve b 4194304)
  (.reserve b 8388608)
  (def growing (new Bytes 65536))
  (.push growing 81)
  (.reserve growing 134217728)
  (.reserve growing 268435456)
  (assert= (at growing 0) 81)
  (println (at b 0) " " (at v 131072)))
''')
    assert b"LUNULA_HUGEPAGES" in data
    run(b"42 131072\n")
    assert subprocess.check_output([exe], env={"LUNULA_HUGEPAGES": "0"}) == b"42 131072\n"

    # Substitute an invalid syscall number in a disposable copy to exercise the failure path.
    random = bytes.fromhex("c82280d2 010000d4")  # mov x8, #278; svc #0
    invalid = bytes.fromhex("e8ff9fd2 010000d4")
    if os.uname().machine == "x86_64":
        random = bytes.fromhex("b8 3e010000 0f05")  # mov eax, 318; syscall
        invalid = bytes.fromhex("b8 ffffffff 0f05")
    assert random not in dead
    for src in [Path("tests/secrets.lun"), Path("examples/hello.lun")]:
        data = build(src)
        assert data.count(random) == 1
        if src.name == "secrets.lun":
            first = subprocess.check_output([exe])
            assert len(first) == 1201 and first != subprocess.check_output([exe])
        exe.write_bytes(data.replace(random, invalid))
        result = subprocess.run([exe], capture_output=True, timeout=10,
                                env={k: v for k, v in os.environ.items() if k != "LUNULA_HASH_SEED"})
        assert result.returncode == 1 and not result.stdout and b"no random bytes" in result.stderr, result

    build(Path("tests/standalone-memory.lun"))
    run(b"ok\n", scratch=True)

    # One mapping per buffer takes about 240 MiB on a 4 KiB kernel.
    build('''
(defn main []
  (def v (new (Vec Bytes)))
  (for [i 0 60000] (def b (new Bytes 600)) (.push b 65) (.push v b))
  (var s 0)
  (each [b v] (+= s (at b 0)))
  (assert= s 3900000))
''')
    live = memory_use()
    assert live.ru_maxrss < 96 * 1024, live

    build('''
(defn main []
  (var s 0)
  (for [i 0 50000] (def b (new Bytes 1000)) (.push b (% i 256)) (+= s (at b 0)))
  (assert= s 6367960))
''')
    churn = memory_use()
    assert churn.ru_minflt < 4096, churn

    print(f"60,000 live buffers: {live.ru_maxrss} KiB peak, 50,000 replacements: {churn.ru_minflt} minor faults")
    if "--scratch" in sys.argv:
        build('''
(defn main []
  (def b (new Bytes))
  (for [i 0 1000000] (.push b (% i 256)))
  (def c (new Bytes))
  (for [i 0 300] (.clear c) (.append c b))
  (assert= (.len c) 1000000)
  (assert= (at c 999999) 63))
''')
        copy = memory_use()
        print(f"300 MB copy benchmark: {copy.ru_utime + copy.ru_stime:.6f} CPU seconds")
