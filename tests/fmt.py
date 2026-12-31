#!/usr/bin/env python3
"""lunula fmt: all .lun files of the repository keep their tokens and line breaks, a second run changes nothing, random spaces come back."""
import os, random, re, shutil, stat, subprocess, sys, tempfile
L = os.path.abspath('bin/lunula'); fails = 0

def fail(msg):
    global fails; fails += 1; print('  FAIL', msg)

def fmt(*args, rc=0, cwd=None):
    r = subprocess.run([L, 'fmt', *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode != rc: fail(f'lunula fmt {args}: status {r.returncode}, want {rc}\n{r.stdout[:2000]}')
    return r.stdout

def read(p): return open(p, encoding='utf-8', newline='').read()
def write(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w', encoding='utf-8', newline='').write(s)

# Our own tokens, not those of the compiler. A mark in front of `#_` makes it an atom, so `'#_x` needs no case: both ways give the same text.
END = r'[^\x00-\x20()\[\]";,]'
TOKEN = re.compile(r'(?P<gap>[\x00-\x20]+)|(?P<line>;[^\n]*)|(?P<block>#\|[^\0]*?\|#)|(?P<string>"(?:[^"\\]|\\[^\0])*")|(?P<char>\\[^\0]' + END + r'*)|'
                   r'(?P<open>[(\[])|(?P<close>[)\]])|(?P<comma>,)|(?P<mark>~@|[\'`~]|#_)|(?P<atom>' + END + '+)')
def tokens(src):
    """[kind, text, newlines in front, spaces in front]; two newlines stand for more"""
    out, at, nl, gap = [], 0, 0, ''
    while at < len(src):
        m = TOKEN.match(src, at); assert m, src[at:at + 40]
        at = m.end()
        if m.lastgroup == 'gap': nl += m[0].count('\n'); gap += m[0]; continue
        out.append((m.lastgroup, m[0].rstrip() if m.lastgroup == 'line' else m[0], min(nl, 2) if out else 0, gap)); nl, gap = 0, ''
    return out
def shape(src): return [t[:3] for t in tokens(src)]
def no_columns(src): return ''.join('\n' * nl + ('' if k == 'line' else gap.split('\n')[-1]) + s for k, s, nl, gap in tokens(src))

def shake(src, rnd):
    """other spaces, the same tokens and line breaks"""
    out, last, end = [], 'open', ''
    for k, s, nl, gap in tokens(src):
        blank = lambda: rnd.choice(['', ' ', '  ', '\t', '       ', '\r'])
        if nl: gap = blank() + '\n' + ''.join(blank() + '\n' for _ in range(rnd.randint(1, 3) if nl > 1 else 0)) + ' ' * rnd.randint(0, 40)
        elif gap or last in ('open', 'mark') or k in ('close', 'comma'):
            free = k in ('open', 'close', 'comma', 'string', 'line') or last in ('open', 'close', 'comma', 'string', 'mark')
            gap = rnd.choice(['', ' ', '   ', '\t']) if free else ' ' * rnd.randint(1, 5)
            if end == '~' and s[0] == '@': gap = ' '
        out.append(gap + s); last, end = k, s
    return ''.join(out) + rnd.choice(['', '\n', ' \n\n\n'])

def repository(d):
    files = []
    for top in ('compiler', 'std', 'tools', 'tests', 'examples', 'bench'):
        for folder, _, names in os.walk(top): files += [os.path.join(folder, n) for n in sorted(names) if n.endswith('.lun')]
    if len(files) < 100: fail(f'only {len(files)} files found')
    for f in files: write(f'{d}/a/{f}', read(f))
    changed = set(fmt('a', cwd=d).split('\n')) - {''}
    if fmt('--check', 'a', cwd=d): fail('a second run changes something')
    for f in files:
        src, new = read(f), read(f'{d}/a/{f}')
        if shape(src) != shape(new): fail(f'{f}: other tokens or line breaks')
        if (src != new) != (f'a/{f}' in changed): fail(f'{f}: changed, but not named, or named and not changed')
        if src != new: fail(f'{f} is not formatted: run bin/lunula fmt {f}')
        if any(l != l.rstrip() for l in no_columns(new).split('\n') if '"' not in l) or not new.endswith('\n') or new.endswith('\n\n'): fail(f'{f}: spaces at an end')
    rnd = random.Random(int(os.environ.get('SEED', '1')))
    for f in files: write(f'{d}/b/{f}', shake(read(f), rnd))
    fmt('b', cwd=d)
    if fmt('--check', 'b', cwd=d): fail('a second run changes something after random spaces')
    for f in files:
        a, b = read(f'{d}/a/{f}'), read(f'{d}/b/{f}')
        if shape(a) != shape(b): fail(f'{f}: other tokens after random spaces')
        for n, (x, y) in enumerate(zip(no_columns(a).split('\n'), no_columns(b).split('\n')), 1):
            if x != y: fail(f'{f}: random spaces do not come back, near line {n}\n    {x}\n    {y}'); break
    print(f'  {len(files)} files')

CASES = [
    ('bodies', '(defn f [x i64]->i64\n(when (> x 0)\n(return x))\n      (let [a 1\nb 2]\n(+ a b)))', '(defn f [x i64] ->i64\n  (when (> x 0)\n    (return x))\n  (let [a 1\n        b 2]\n    (+ a b)))\n'),
    ('calls', '(f a\nb)\n(f\na\n    b)\n((g) a\nb)\n((g)\na)\n[a b\nc]\n(do a\nb)\n(do\na)', '(f a\n   b)\n(f\n  a\n  b)\n((g) a\n     b)\n((g)\n a)\n[a b\n c]\n(do a\n    b)\n(do\n  a)\n'),
    ('clauses', '(cond ((a) b\nc)\n((d)\ne)\n(else\nf))\n(cond\n(when b\nc))\n(match x\n(None a\nb))\n(match (for a\nb)\n(1\n2))',
     '(cond ((a) b\n           c)\n      ((d)\n       e)\n      (else\n       f))\n(cond\n  (when b\n        c))\n(match x\n  (None a\n        b))\n(match (for a\n         b)\n  (1\n   2))\n'),
    ('handlers', '(handle (g a\nb)\n(ask [x] k\n(resume k x)))', '(handle (g a\n           b)\n  (ask [x] k\n    (resume k x)))\n'),
    ('macros of the file', '(twice 1\n2)\n(defmacro twice [a & body] b)\n(defmacro same [a & rest] b)\n(same 1\n2)', '(twice 1\n  2)\n(defmacro twice [a & body] b)\n(defmacro same [a & rest] b)\n(same 1\n      2)\n'),
    ('spaces', '( f  a ,b ,  c )( g[ 1  2 ]"s"\'x )', "(f a, b, c) (g [1 2] \"s\" 'x)\n"),
    ('blank lines', '\n\n(a)\n \n\t\n\n(b)\n\n(c)\n\n\n', '(a)\n\n(b)\n\n(c)\n'),
    ('windows', '(a\r\nb) ; c\r\n', '(a\n  b) ; c\n'),
    ('strings', '(f "a  (\n   ; \\" b\\\\"   x\n"é"   y)', '(f "a  (\n   ; \\" b\\\\" x\n   "é" y)\n'),
    ('characters', '(f \\(   \\)  \\;  \\"  \\   \\space \\,\n\\[)', '(f \\( \\) \\; \\" \\  \\space \\,\n   \\[)\n'),
    ('a newline as a character', '(f \\\n   a)', '(f \\\n a)\n'),
    ('skipped forms', '(f #_ (a   b)\n#_c d #_\ne)\n#_(x\ny)', '(f #_(a b)\n   #_c d #_\n   e)\n#_(x\n    y)\n'),
    ('marks', "`(a ~ b ~@ c ~ @d ' e)\n'#_x\n'(a\nb)\n(f '(a) 1\n2)", "`(a ~b ~@c ~ @d 'e)\n'#_x\n'(a\n   b)\n(f '(a) 1\n   2)\n"),
    ('atoms with marks inside', "(a'b   x#   c#|d a~b)", "(a'b x# c#|d a~b)\n"),
    ('comments', ';;  a  \n(f ;b\n      ; c\n)   ;d', ';;  a\n(f ;b\n  ; c\n  ) ;d\n'),
    ('comments keep their column', '(f)          ; a\n    (g)      ; b\n             ; c\n   ; d\n(long-name x y z); e', '(f)          ; a\n(g)          ; b\n             ; c\n; d\n(long-name x y z) ; e\n'),
    ('block comments', '(f #| a  (\n  b |#   x)\n(g x #| c |#\n#| d |# y)', '(f #| a  (\n  b |# x)\n(g x #| c |#\n   #| d |# y)\n'),
    ('only a comment', '; a', '; a\n'), ('nothing', '', ''), ('only spaces', ' \n\n', ' \n\n'),
]
BROKEN = [
    ('(f\n  (g x)\n', '1:1: error[syntax]: this `(` is never closed'), ('(a)\n (b [c)', '2:7: error[syntax]: mismatched'), ('(a))\n', '1:4: error[syntax]: unexpected closing'),
    ('(a)\n  (f "b\n)', '2:6: error[syntax]: unterminated string'), ('(a)\n #| b', '2:2: error[syntax]: unterminated #|'), ('[a', '1:1: error[syntax]: this `[`'), ('(f "a\\', '1:4: error'), ('(f \\', '1:4: error'),
]

def cases(d):
    p = f'{d}/c.lun'
    for name, src, want in CASES:
        write(p, src); out = fmt('--check', p, rc=int(src != want))
        if out != (p + '\n' if src != want else '') or read(p) != src: fail(f'{name}: --check\n{out}')
        out = fmt(p)
        if read(p) != want: fail(f'{name}: got\n{read(p)}want\n{want}')
        if ''.join(t[1] for t in tokens(src)) != ''.join(t[1] for t in tokens(want)): fail(f'{name}: the case itself loses text')
        if fmt(p): fail(f'{name}: a second run changes something')
    for src, want in BROKEN:
        for option in ([], ['--check']):
            write(p, src); out = fmt(*option, p, rc=1)
            if f'c.lun:{want}' not in out or read(p) != src: fail(f'broken input {src!r}: {out}')

def commands(d):
    bad, good = '(a  b)', '(a b)\n'
    for f in ('x.lun', 'y/z.lun', "y/b c'd.lun", '.h/h.lun', 'n.txt'): write(f'{d}/p/{f}', bad)
    write(f'{d}/p/broken.lun', '(a  b'); write(f'{d}/p/good.lun', good); os.utime(f'{d}/p/good.lun', (1, 1))
    os.chmod(f'{d}/p/x.lun', 0o640); os.symlink('../x.lun', f'{d}/p/y/link.lun')
    listed = "p/x.lun\np/y/b c'd.lun\np/y/z.lun\n"
    out = fmt('--check', 'p', rc=1, cwd=d)
    if out.split('p/broken.lun:')[0] + out[out.rfind('^') + 2:] != listed or read(f'{d}/p/x.lun') != bad: fail(f'--check on a folder\n{out}')
    fmt('p/y/link.lun', cwd=d)
    if not os.path.islink(f'{d}/p/y/link.lun') or read(f'{d}/p/x.lun') != good: fail('a symlink')
    fmt('p/broken.lun', 'p/y', rc=1, cwd=d)
    if any(read(f'{d}/p/{f}') != good for f in ('x.lun', 'y/z.lun', "y/b c'd.lun")): fail('one bad file stops the others')
    if any(read(f'{d}/p/{f}') != bad for f in ('.h/h.lun', 'n.txt')): fail('a file that nobody asked for')
    if stat.S_IMODE(os.stat(f'{d}/p/x.lun').st_mode) != 0o640: fail('the permissions are lost')
    fmt('p/good.lun', cwd=d)
    if os.stat(f'{d}/p/good.lun').st_mtime != 1: fail('a file without changes is written')
    if os.geteuid():
        write(f'{d}/q/r.lun', bad); os.chmod(f'{d}/q', 0o555)
        if 'cannot write' not in fmt('q', rc=1, cwd=d) or read(f'{d}/q/r.lun') != bad: fail('a folder that cannot change')
        os.chmod(f'{d}/q', 0o755); os.chmod(f'{d}/q/r.lun', 0o444)
        if 'cannot write' not in fmt('q', rc=1, cwd=d) or read(f'{d}/q/r.lun') != bad: fail('a file that cannot change')
        os.chmod(f'{d}/q/r.lun', 0)
        if 'cannot read' not in fmt('q', rc=1, cwd=d): fail('a file that nobody can read')
    left = [f for folder, _, names in os.walk(d) for f in names if f.startswith('.lunula')]
    if left: fail(f'left behind: {left}')
    os.mkdir(f'{d}/empty')
    for args, want in ((['gone.lun'], 'cannot read gone.lun'), (['--chek', 'p'], 'unknown option --chek'), (['--check'], 'no .lun file'), (['empty'], 'no .lun file'), ([], 'missing input')):
        if want not in fmt(*args, rc=1, cwd=d): fail(f'lunula fmt {args}')

words = lambda path, pattern: set(' '.join(re.findall("[\"']([^\"']*)[\"']", re.search(pattern, read(path), re.S)[1])).split())
if words('compiler/fmt.lun', r'\(def FM-BODY (.*?)\)\n') != words('web/syntax.js', r'const BODY = new Set\(\((.*?)\.split') - {'do'}: fail('FM-BODY and web/syntax.js have different words')
for part in (repository, cases, commands):
    with tempfile.TemporaryDirectory() as d: part(d)
print(f'lunula fmt: {fails} failed'); sys.exit(fails != 0)
