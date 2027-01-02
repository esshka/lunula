#!/usr/bin/env python3
"""lunula doc: declarations, comment boundaries, safe output and the checked-in library."""
from pathlib import Path
import subprocess, tempfile

root = Path.cwd()
lunula = root / 'bin/lunula'
fixture = root / 'tests/doc'

def doc(*args, rc=0):
    r = subprocess.run([lunula, 'doc', *args], cwd=work, text=True, capture_output=True)
    assert r.returncode == rc, (args, r.returncode, r.stdout, r.stderr)
    if rc:
        assert r.stderr, args
        return r.stderr
    return r.stdout

def declarations():
    page = doc(fixture / 'api.lun')
    assert not list(work.iterdir())
    for text in ('(defstruct (Box T) [value T])', '(defenum (Choice T) Empty (Full T))',
                 '(deftype Names (Vec str))', '(defcap Db read write)', 'Box.get', 'Read the value.',
                 '(defn keep [x i64] -> i64', ':requires (>= x 0)', ':strict-requires (< x 99)',
                 ':ensures (= result x)', ':with [Db/read]', '(defn (identity T) [x T] -> T)',
                 '(defmacro twice [& body])', 'Repeat the body.',
                 'Keep a nonnegative number.\nThe second line contains a ; semicolon.'):
        assert text in page, (text, page)
    for text in ('Unrelated', 'Private', 'Skipped', 'trailing', 'body-only', 'not a comment',
                 'hidden', 'skipped', 'imaginary', 'block note', '~@body', 'self.value', str(root)):
        assert text not in page, (text, page)
    missing = page.split('## Undocumented\n')[1]
    for name in ('bare', 'neighbor', 'identity', 'Names', 'Db', 'Box.reset'):
        assert f'`{name}`' in missing, missing
    for name in ('keep', 'Box', 'Choice', 'twice', 'Box.get'):
        assert f'`{name}`' not in missing, missing

def boundaries():
    src = work / 'spacing.lun'
    src.write_bytes(r'''(defn first [] ";; fake") ; belongs to first
    ; Real α
    ;;
    ; second paragraph
    ;;
    ;;     (second)
    (defn second [] \;)
;; interrupted
#| gap |# (defn third [] (do))
;; not for fourth
#_(defn gone [] (do)) (defn fourth [] (do))
;; for fifth
(defn fifth [] (do)) (defn sixth [] (do))
(comptime (defn helper [] 1))
(do
  ;; for seventh
  (defn seventh [] (do)))
'''.replace('\n', '\r\n').encode())
    page = doc(src)
    assert 'Real α\n\nsecond paragraph\n\n    (second)' in page and 'for seventh' in page, page
    for text in ('fake', 'belongs to first', 'interrupted', 'not for fourth', 'gone', 'helper'):
        assert text not in page, page
    assert page.split('## Undocumented\n')[1].strip() == '`first`, `third`, `fourth`, `sixth`', page
    src.write_text('(defn broken [x str] "not closed)')
    assert 'error[syntax]' in doc(src, rc=1)
    for args in ((), ('missing',), ('',), ('--bad', fixture), (fixture, src)):
        doc(*args, rc=1)

def pages(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*.md')}

def differences(expected, actual):
    return ([f'missing {p}' for p in sorted(expected.keys() - actual.keys())] +
            [f'changed {p}' for p in sorted(expected.keys() & actual.keys()) if expected[p] != actual[p]] +
            [f'extra {p}' for p in sorted(actual.keys() - expected.keys())])

def folders():
    folder = work / 'docs/doc'
    assert doc(fixture).splitlines() == ['docs/doc/api.md', 'docs/doc/nested/api.md']
    before = pages(folder)
    assert set(before) == {'api.md', 'nested/api.md'}
    nested = before['nested/api.md'].decode()
    for text in ('doc/nested/api', 'A separate module.', ':runs [f]', ':performs []', ':gives [Clock]'):
        assert text in nested, nested
    assert 'Box' not in nested and str(root) not in nested
    assert not doc(str(fixture) + '/') and before == pages(folder)
    # An obsolete page must fail the comparison even if regeneration left it alone.
    stale = folder / 'nested/stale.md'
    stale.write_bytes(before['api.md'])
    changed = folder / 'api.md'
    changed.write_bytes(before['api.md'] + b'extra text')
    (folder / 'nested/api.md').unlink()
    assert differences(before, pages(folder)) == ['missing nested/api.md', 'changed api.md', 'extra nested/stale.md']
    doc(fixture)
    assert differences(before, pages(folder)) == ['extra nested/stale.md']

def collisions():
    source = work / "a user's files"
    source.mkdir()
    doc(source, rc=1)
    (source / 'x.lun').write_text(';; hello\n(defn x [] (do))')
    (source / '.ignored.lun').write_text('(')
    output = work / 'docs' / source.name
    output.mkdir()
    target = output / 'x.md'
    target.write_text('handwritten')
    assert 'refusing' in doc(source, rc=1) and target.read_text() == 'handwritten'
    target.unlink()
    other = work / 'other'
    other.mkdir()
    target.symlink_to(other / 'absent')
    doc(source, rc=1)
    assert target.is_symlink() and not list(other.iterdir())
    target.unlink()
    output.rmdir()
    output.symlink_to(other)
    doc(source, rc=1)
    assert not list(other.iterdir())
    output.unlink()
    doc(source)
    assert 'hello' in target.read_text()
    (source / 'x.lun').write_text(';; changed\n(defn x [] (do))')
    (source / 'z.lun').write_text('(defn broken [')
    assert 'error[syntax]' in doc(source, rc=1) and 'hello' in target.read_text()

def library():
    # Start empty so a file that the generator stopped emitting cannot pass as current.
    doc(root / 'std')
    fresh = pages(work / 'docs/std')
    sources = {p.relative_to(root / 'std').with_suffix('.md').as_posix() for p in (root / 'std').rglob('*.lun')}
    assert sources == fresh.keys(), sources ^ fresh.keys()
    assert all(str(root).encode() not in data for data in fresh.values())
    diff = differences(fresh, pages(root / 'docs/std'))
    if diff:
        raise SystemExit('docs/std differs. Run bin/lunula doc std and review obsolete pages.\n' + '\n'.join(diff))
    print(f'{len(fresh)} standard library pages match')

with tempfile.TemporaryDirectory(dir=root / 'build') as tmp:
    work = Path(tmp)
    declarations()
    boundaries()
    folders()
    collisions()
    library()
