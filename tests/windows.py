"""Bootstrap PE on macOS. On Windows, rebuild it, run the tests, and check the extracted distribution."""
from pathlib import Path
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile

stage = Path('build/windows')
compiler = Path('bin/lunula.exe')
hello = 'examples/hello.lun'
no_tools = dict(os.environ, PATH='', CC='no-such-compiler', LUNULA_HOME='.', LUNULA_BACKEND='own')


def run(*args, **kwargs):
    print('+', *args, flush=True)
    return subprocess.run(args, check=True, **kwargs)


def output(*args, **kwargs):
    return run(*args, stdout=subprocess.PIPE, **kwargs).stdout


def compare(a, b):
    if a.read_bytes() != b.read_bytes():
        raise SystemExit(f'{a} and {b} differ')
    print(a, hashlib.sha256(a.read_bytes()).hexdigest())


def cross():
    stage.mkdir(parents=True, exist_ok=True)
    for source, dest in [('compiler/main.lun', 'lunula.exe'), (hello, 'hello.exe'), ('tools/hot.lun', 'lunula-hot.exe')]:
        run('bin/lunula', 'build', '--target', 'windows-x86_64', source, '-o', stage / dest, env=no_tools)
    (stage / 'hello.out').write_bytes(output('bin/lunula', 'run', hello))


def pack(version, binaries):
    name = f'lunula-{version}-windows-x86_64'
    path = Path('build') / (name + '.zip')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for exe in ['lunula.exe', 'lunula-hot.exe']:
            z.write(binaries / exe, f'{name}/bin/{exe}')
        for item in [Path('README.md'), Path('CHANGELOG.md'), Path('LICENSE')]:
            z.write(item, name / item)
        for folder in ['std', 'docs', 'examples']:
            for item in sorted(Path(folder).rglob('*')):
                if item.is_file():
                    z.write(item, name / item)
    return path


def archive(expected):
    version = output(compiler, '--version').decode().split()[1]
    path = pack(version, compiler.parent)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path) as z:
        z.extractall(tmp)
        root = Path(tmp) / path.stem
        if output(root / compiler, 'run', root / hello, cwd=tmp) != expected:
            raise SystemExit('hello from the extracted archive differs')
    path.with_suffix('.zip.sha256').write_text(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n')


def examples(expected):
    for example in 'hello inventory contracts structs effects vm macros embed_lisp strict tree programs'.split():
        run(compiler, 'run', f'examples/{example}.lun', stdout=subprocess.DEVNULL)
    run(compiler, 'test', 'examples/structs.lun')
    run(compiler, 'check', 'examples/hot.lun')
    for source in sorted(Path('bench').glob('*.lun')):
        run(compiler, 'check', '--strict', source)
    if subprocess.run([compiler, 'build', hello, '-o']).returncode != 1:
        raise SystemExit('missing output name was accepted')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        link = root / 'lc.exe'
        link.symlink_to(compiler.resolve())
        second = root / 'lc2.exe'
        second.symlink_to(link)
        env = dict(os.environ, PATH=tmp + os.pathsep + os.environ['PATH'])
        if output(second, 'run', hello) != expected or output('cmd.exe', '/d', '/c', 'lc.exe', 'run', hello, env=env) != expected:
            raise SystemExit('cannot run through a link or PATH')
        source = root / 'two words ü.lun'
        source.write_text('(deftest "a" (assert true))\n(deftest "b" (assert true))')
        if b'2 test(s) passed' not in output(compiler, 'test', root):
            raise SystemExit('test discovery failed')
        same = root / 'alias'
        os.link(source, same)
        if subprocess.run([compiler, 'build', '--test', source, '-o', same]).returncode != 1:
            raise SystemExit('overwrote input through a hard link')


def platform_tests(audit):
    run(sys.executable, 'tests/calls.py')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cc = compiler.resolve()
        term = root / 'term.exe'
        run(cc, 'build', 'tests/term.lun', '-o', term)
        text = output(term, stdin=subprocess.DEVNULL).decode()
        if not re.fullmatch(r'cannot find the size of the window: .+\nerror: cannot read single keys: .+\n', text):
            raise SystemExit(f'unexpected redirected terminal result {text!r}')
        run(sys.executable, 'tests/win-console.py', term, creationflags=subprocess.CREATE_NEW_CONSOLE, timeout=150)
        program = root / 'OS test ü.exe'
        run(cc, 'build', 'tests/win-os.lun', '-o', program)
        run(program, cwd=root, timeout=90)
        # Batch aliases must fail even when the last component looks executable.
        script = root / 'test.CmD'
        script.write_text('@echo off\r\necho bad>ran\r\n')
        (root / 'alias.exe').symlink_to(script)
        src = root / 'alias.lun'
        src.write_text('(defn main [] (assert (not (.ok? (proc/exec ["./alias.exe"])))))')
        run(cc, 'run', src, cwd=root)
        if (root / 'ran').exists():
            raise SystemExit('a batch file ran through an executable alias')
        missing = root / 'missing.lun'
        missing.write_text('(extern absent [] -> i32 :from "kernel32") (defn main [] (println (absent)))')
        result = subprocess.run([cc, 'run', missing], capture_output=True, text=True)
        if result.returncode != 1 or 'has no function \x60absent\x60' not in result.stderr:
            raise SystemExit(f'unexpected DLL diagnostic {result.stderr!r}')
    with tempfile.TemporaryDirectory() as empty:
        run(cc, 'test', Path('tests/zero.lun').resolve(), cwd=empty, env=audit)
        if list(Path(empty).iterdir()):
            raise SystemExit('the NUL tests left files behind')
    for heap in ['', 'check']:
        run(cc, 'test', 'tests/memory.lun', env=dict(os.environ, LUNULA_HEAP=heap))
        run(cc, 'run', 'tests/win64.lun', 'hello "world" & ü\\', '', '%PATH%', env=dict(os.environ, LUNULA_HEAP=heap))


def bootstrap():
    if sys.platform != 'win32' or not __debug__:
        raise SystemExit('native tests require Windows and enabled Python assertions')
    os.environ.pop('LUNULA_HOME', None)
    os.environ.pop('LUNULA_BACKEND', None)
    Path('tmp').mkdir(exist_ok=True)
    compiler.parent.mkdir(exist_ok=True)
    expected = (stage / 'hello.out').read_bytes()
    if not expected.startswith(b'hello, world\n') or output(stage / 'hello.exe') != expected:
        raise SystemExit('cross-built hello differs')
    run(stage / 'lunula.exe', 'build', 'compiler/main.lun', '-o', compiler, env=no_tools)
    compare(stage / 'lunula.exe', compiler)
    run(compiler, 'build', 'tools/hot.lun', '-o', 'bin/lunula-hot.exe', env=no_tools)
    compare(stage / 'lunula-hot.exe', Path('bin/lunula-hot.exe'))
    # The call table includes source paths. Keep them relative in both builds.
    run(compiler, 'build', hello, env=dict(os.environ, LUNULA_HOME='.', PATH=''))
    compare(stage / 'hello.exe', Path('hello.exe'))
    if output(compiler, 'run', hello, env=no_tools) != expected:
        raise SystemExit('native run differs')


def acceptance():
    if sys.platform != 'win32' or not __debug__:
        raise SystemExit('native tests require Windows and enabled Python assertions')
    os.environ.pop('LUNULA_HOME', None)
    os.environ.pop('LUNULA_BACKEND', None)
    expected = (stage / 'hello.out').read_bytes()
    # The audit uses Git Bash pipelines. The NUL tests also pass binary data through cat.exe.
    bash = Path(os.environ['ProgramFiles']) / 'Git/usr/bin/bash.exe'
    if not bash.is_file():
        raise SystemExit('the soundness audit requires Git Bash')
    audit = dict(os.environ, LUNULA_TEST_BASH=str(bash), PATH=str(bash.parent) + os.pathsep + os.environ['PATH'])
    groups = [
        ('examples', lambda: examples(expected)),
        ('errors', lambda: run(sys.executable, 'tests/errors.py')),
        ('platform', lambda: platform_tests(audit)),
        ('cpu', lambda: run(sys.executable, 'tests/cpu.py')),
        ('compress', lambda: (run(compiler, 'run', 'tests/compress.lun'), run(sys.executable, 'tests/compress.py'))),
        ('regex', lambda: (run(compiler, 'run', 'tests/regex.lun'), run(sys.executable, 'tests/regex.py'))),
        ('soundness', lambda: run(compiler, 'run', 'tests/soundness.lun', env=audit)),
        ('sockets', lambda: run(compiler, 'test', 'tests/sockets.lun')),
        ('net', lambda: run(sys.executable, 'tests/net.py')),
        ('hot', lambda: run(sys.executable, 'tests/hot.py')),
        ('archive', lambda: archive(expected)),
    ]
    failed = []
    for name, check in groups:
        try:
            check()
        except (Exception, SystemExit):
            traceback.print_exc()
            failed.append(name)
    if failed:
        raise SystemExit('Failed Windows checks: ' + ', '.join(failed))


def native():
    bootstrap()
    acceptance()


def bench():
    if sys.platform != 'win32':
        raise SystemExit('native Windows required')
    sources = sorted(Path('bench').glob('*.lun'))
    if not sources:
        raise SystemExit('no benchmarks found')
    for source in sources:
        program = Path('build') / (source.stem + '.exe')
        run(compiler, 'build', source, '-o', program, env=no_tools)
        start = time.perf_counter()
        run(program, timeout=180)
        print(f'{source.stem} {time.perf_counter() - start:.3f} s', flush=True)


if __name__ == '__main__':
    {'cross': cross, 'native': native, 'bootstrap': bootstrap, 'acceptance': acceptance, 'bench': bench}[sys.argv[1]]()
