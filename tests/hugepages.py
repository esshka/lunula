"""Large Linux buffers. Observe libc hints even on kernels with THP disabled."""
import os
from pathlib import Path
import resource
import subprocess
import tempfile

source = '''
(defn main []
  (ignore (sys/pid))
  (def small (new Bytes 2097151))
  (def b (new Bytes 2097152))
  (.push b 42)
  (def v (new (Vec i64) 524288))
  (.push v 17)
  (def m (new (Map i64 i64) 262144))
  (.put m 7 99)
  (println (as i64 small.data) " " (as i64 b.data) " " (as i64 v.data) " "
           (as i64 m.slots) " " (as i64 m.keys.data) " " (as i64 m.vals.data))
  (.reserve b 8388608)
  (println (at b 0) " " (at v 0) " " (.get-or m 7 0)))
'''

# Force a libc build even with our own backend. Simulate a kernel refusing all advice.
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    src, exe, hook = root / 'main.lun', root / 'main', root / 'hint.so'
    subprocess.run(['clang', '-x', 'c', '-', '-shared', '-fPIC', '-o', hook], input=r'''
#include <stdio.h>
#include <sys/mman.h>
int madvise(void *p, size_t len, int mode) {
    if (mode == MADV_HUGEPAGE) fprintf(stderr, "%lu %zu\n", (unsigned long)p, len);
    return -1;
}
''', text=True, check=True)
    page = os.sysconf('SC_PAGESIZE')
    for backend in ('own', 'llvm'):
        src.write_text(source)
        subprocess.run(['bin/lunula', 'build', src, '-o', exe], check=True,
                       env={**os.environ, 'LUNULA_BACKEND': backend})
        for enabled in (True, False):
            env = dict(os.environ, LD_PRELOAD=str(hook))
            env.pop('LUNULA_HUGEPAGES', None)
            if not enabled:
                env['LUNULA_HUGEPAGES'] = '0'
            result = subprocess.run([exe], env=env, capture_output=True, text=True, check=True)
            pointers, values = result.stdout.splitlines()
            assert values == '42 17 99'
            small, b, v, slots, keys, vals = map(int, pointers.split())
            assert all(p % 16 == 0 for p in (small, b, v, slots, keys, vals))
            hints = [tuple(map(int, line.split())) for line in result.stderr.splitlines()]
            expected = []
            if enabled:
                for p in (b, v, slots, keys, vals):
                    size = 4194304 if p == v else 2097152
                    start = (p + page - 1) // page * page
                    expected.append((start, (p + size) // page * page - start))
            assert sorted(hints) == sorted(expected), (backend, hints, expected)

        # Bound the child so even an overcommitting kernel refuses the request.
        def limit():
            resource.setrlimit(resource.RLIMIT_AS, (128 << 20, 128 << 20))

        for initial in (2097152, 1073741824):
            src.write_text(f'''
(defn main []
  (ignore (sys/pid))
  (def b (new Bytes {initial}))
  (.push b 42)
  (.reserve b 1073741824)
  (println (at b 0)))
''')
            subprocess.run(['bin/lunula', 'build', src, '-o', exe], check=True,
                           env={**os.environ, 'LUNULA_BACKEND': backend})
            result = subprocess.run([exe], capture_output=True, preexec_fn=limit)
            assert result.returncode == 1 and b'panic: out of memory' in result.stderr, result
