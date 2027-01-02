// node tests/web.mjs lunula.wasm: the compiler for a browser, the REPL, the colors, and each program of docs/TUTORIAL.md.
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { Lunula } from '../web/lunula.js';
import { FORMS, around, complete, forms, highlight, indent, tokens } from '../web/syntax.js';
import { lessons } from '../web/lesson.js';
import { demos, speed } from '../web/demos.js';
import { CAPS, NAMES, acts, after, effects, macros, memory, numbers, promised, promises, refusal, tools } from '../web/chapters.js';

const L = resolve('bin/lunula'), read = f => readFileSync(f, 'utf8'), dir = mkdtempSync(join(tmpdir(), 'lunula-web-'));
const module = new WebAssembly.Module(readFileSync(process.argv[2])), web = new Lunula(module);
let count = 0, failed = 0;
function same(got, want, what) {
  count++;
  if (JSON.stringify(got) === JSON.stringify(want)) return;
  failed++;
  console.log(`FAIL  ${what}\n  got   ${JSON.stringify(got)}\n  want  ${JSON.stringify(want)}`);
}
const lun = d => readdirSync(d, { recursive: true }).filter(f => f.endsWith('.lun')).map(f => join(d, f)).sort();

// What a program prints here and natively, for how = run, test, verify or error
function here(src, how) {
  let out = '', dom = [];
  const write = (_, s) => { out += s; };
  if (how === 'verify') web.verify(src, write);
  else {
    const wasm = web.compile(src, write, { test: how === 'test' });
    if (wasm) web[how === 'test' ? 'test' : 'run'](wasm, write, ops => dom.push(...ops));
  }
  return { out: out.trimEnd(), dom };
}
function native(src, how) {
  writeFileSync(join(dir, 'main.lun'), src);
  return spawnSync('sh', ['-c', '"$0" "$@" 2>&1', L, how === 'error' ? 'run' : how, 'main.lun'], { cwd: dir, encoding: 'utf8' }).stdout
    .replace(/^  (at .+ in .+|\.\.\.)\n/gm, '').trimEnd();                  // wasm does not show the calls: see tests/calls.py
}

// the standard library inside the module is complete
same([...web.files.keys()].sort(), lun('std').map(f => `/${f}`), 'tools/web.lun has each file of std/');
for (const f of lun('std')) same(new TextDecoder().decode(web.files.get(`/${f}`)) === read(f), true, `${f} in the module`);

// the same bytes as from the native compiler, if it finds std/ at the same place
symlinkSync(resolve('std'), join(dir, 'std'));
const literals = ['123456789.123456789', '5e-324', '1e-310', '2.2250738585072011e-308', '1.7976931348623157e308', '1e99999999999', '9007199254740993.0', '-0.0', '1_000.1'];
const sources = Object.fromEntries(['hello', 'inventory', 'structs', 'counter', 'embed_lisp'].map(f => [f, read(`examples/${f}.lun`)]));
sources['f64 literals'] = `(defn main [] ${literals.map(x => `(println (raw/f64-bits ${x}))`).join(' ')})`;
for (const [f, src] of Object.entries(sources)) {
  writeFileSync(join(dir, 'main.lun'), src);
  spawnSync(L, ['build', '--target', 'wasm32', 'main.lun'], { cwd: dir, env: { ...process.env, LUNULA_HOME: '.' } });
  same(Buffer.compare(readFileSync(join(dir, 'main.wasm')), web.compile(src, () => {}) ?? Buffer.alloc(0)), 0, `the same module for ${f}`);
}

// a program that stops says why, as the native one does
for (const [what, src] of Object.entries({
  bounds: '(defn main [] (def v [1 2]) (for [i 0 9] (println (at v i))))',
  division: '(defn main [] (for [i 0 3] (println (/ 6 (- 2 i)))))',
  assert: '(defn main [] (assert (= (+ 1 1) 3)))',
  panic: '(defn main [] (println "a") (panic "no way"))',
  test: '(deftest "good" (assert= 1 1)) (deftest "a-bad (one)" (assert= 1 2)) (deftest "after it" (assert= 2 2))',
})) { const how = what === 'test' ? 'test' : 'run'; same(here(src, how).out, native(src, how), `why it stops: ${what}`); }
same(/too many calls/.test(here('(defn f [n i64] -> i64 (+ 1 (f (+ n 1)))) (defn main [] (println (f 0)))', 'run').out), true, 'recursion without an end');
same(/needs `\w+` from the system/.test(here('(defn main [] (println (net/connect "localhost" 80)))', 'run').out), true, 'a program that needs the network');
same(here('(defn main [] (def a (crypto/random-bytes 300)) (println (.len a) " " (crypto/equal? a (crypto/random-bytes 300))))', 'run').out, '300 false', 'random bytes');
same(here('(defn main [] (fs/write-text "a.txt" "hi ") (println (fs/read-text "a.txt") (fs/exists "b.txt")) (sys/exit 3) (println "no"))', 'run').out, 'hi false', 'files and exit');
same(here('(defn main [] (sys/exit 1)', 'run').out, native('(defn main [] (sys/exit 1)', 'run'), 'a bracket that is never closed');
same(/no \(defn main/.test(here('(defn f [] 1)', 'run').out), true, 'a program without main');
same(here('(defn main [] (+ 1 "a"))', 'run').out, native('(defn main [] (+ 1 "a"))', 'run'), 'a type error');

// the REPL
{
  let defs = [], out = '';
  const say = input => { out = ''; defs = web.eval(defs, input, (_, s) => { out += s; }, () => {}); return out; };
  same(say('(+ 1 2)'), '3\n', 'REPL: a value');
  same(say('(defn f [x i64] -> i64 (* x 2))'), '', 'REPL: a definition');
  same(say('(f 21) (f 1)'), '42\n2\n', 'REPL: two forms');
  same(say('(defn f [x i64] -> i64 (* x 3))') + say('(f 21)'), '63\n', 'REPL: a new definition replaces the old one');
  same(say('(println "hi")'), 'hi\n', 'REPL: a form without a value');
  same(say('(+ 1 "a")').split('\n')[0], 'error[type_mismatch]: expected i64, got str', 'REPL: an error has no place in a file');
  same(say('(defn f [x i64] -> str x)') !== '' && say('(f 2)'), '6\n', 'REPL: a wrong definition changes nothing');
  same(say('(defn main [] (println "main"))') + say('(main)'), 'main\n', 'REPL: call main');
  same(say('[1 2') !== '' && say('(.len [1 2])'), '2\n', 'REPL: after a syntax error');
}

// the text of the code
for (const f of ['std', 'compiler', 'examples', 'tests', 'tools'].flatMap(lun)) {
  const src = read(f), plain = highlight(src, 40).replace(/<[^>]*>/g, '').replace(/&(lt|gt|amp);/g, (_, x) => ({ lt: '<', gt: '>', amp: '&' })[x]);
  same(tokens(src).map(t => t.text).join('') === src && plain === src, true, `the colors keep the text of ${f}`);
  same(complete(src), true, `the brackets of ${f}`);
}
const words = [...read('compiler/forms.lun').matchAll(/\(sp "([^"]+)"/g), ...read('std/core.lun').matchAll(/^\(defmacro (\S+)/gm)].map(m => m[1]);
same(words.filter(w => /^[a-z]/.test(w) && !/^(raw\/|bit-)/.test(w) && !FORMS.has(w)), [], 'web/syntax.js knows each form');
same(forms('; a\n(use x) #_(def z 1) (defn (f T) [a T] a) "s" (var n 0) 5 \'(a)').map(f => [f.text, f.def, f.name]),
  [['(use x)', true, ''], ['(defn (f T) [a T] a)', true, 'f'], ['"s"', false, ''], ['(var n 0)', true, 'n'], ['5', false, ''], ["'(a)", false, '']], 'top-level forms');
same(['(a (b)', '(a "x)', '(a "\\")")', '(a \\()', '; (', '#| ( |# a'].map(complete), [false, false, true, true, true, true], 'is the input complete');
same([['(defn f []', 2], ['(println "a"', 9], ['(f', 1], ['[1', 1], ['(if (= a', 6], ['(+ 1 2)', 0], ['(def x\n  (g 1', 5]].map(([s]) => indent(s, s.length)),
  [2, 9, 1, 1, 7, 0, 5], 'indentation');
same((ts => around(ts, 7).map(i => ts[i].at))(tokens('(a (b c) d)')), [3, 7], 'the form around the caret');

// the tutorial
const all = lessons(read('docs/TUTORIAL.md'));
same(all.length > 10 && new Set(all.map(l => l.id)).size === all.length, true, 'lessons have different names');
for (const { title, blocks, task } of all) {
  for (const [i, b] of blocks.filter(b => b.code).entries()) {
    const what = `${title}, program ${i + 1}`, r = here(b.code, b.how);
    if (b.out === undefined) { same(r.dom.length > 0, true, `${what} makes a page`); continue; }
    const cut = s => b.how === 'error' ? s.trimEnd().split('\n').filter(l => !l.startsWith('  |')).join('\n') : s; // without the source line
    same(cut(r.out), b.out, what);
    same(cut(native(b.code, b.how)), b.out, `${what}, native`);
  }
  if (!task) continue;
  const how = task.out.startsWith('verified:') ? 'verify' : task.answer.includes('(defn main') ? 'run' : 'test';
  same(here(task.answer, how).out, task.out, `${title}, the answer`);
  same(native(task.answer, how), task.out, `${title}, the answer, native`);
  same(here(task.start, how).out === task.out, false, `${title}: the task is not done at the start`);
}

// the landing page: the programs and the numbers that it shows
for (const { name, bad, good, code, out } of demos) {
  same(here(bad, 'run').out.match(/error\[(\w+)\]/)?.[1], code, `home page, ${name}`);
  same(here(good, 'run').out, out.trimEnd(), `home page, ${name}, after the change`);
}
same(`${native(read('web/logo.lun'), 'run')}\n`, read('web/home/logo.svg'), 'web/logo.lun draws web/home/logo.svg');
same(Object.entries(speed).map(([p, row]) => `${p} ${row.join(' ')}`), [...read('README.md').matchAll(/^\| `(\w+)` \|[^|]*\| (\d+) ms \| (\d+) ms \| ([\d.]+) \|/gm)].map(m => m.slice(1).join(' ')), 'the home page has the times of README.md');
same(Object.keys(speed).sort(), lun('bench').map(f => f.slice(6, -4)), 'home page: every benchmark');
const wins = Object.values(speed).filter(([, , ratio]) => ratio < 1).length;
same(read('web/index.html').includes(`<dt>${wins} of ${Object.keys(speed).length}</dt>`), true, 'home page: speed count');
for (const caps of [[], ...CAPS.map(c => [c]), CAPS]) {
  const { out } = here(promised(caps), 'verify');
  same(promises.map(p => refusal(out, p.name) ?? null), promises.map(p => caps.includes(p.needs) ? null : p.needs), `home page, capabilities [${caps}]`);
}
same(here(memory([]), 'run').out, 'end of main, with bob\nreleased ann\nreleased bob\nreleased cat', 'home page, memory');
same(here(memory(['replace', 'pop', 'add', 'clear']), 'run').out, 'released ann\nreleased cat\nreleased eve\nreleased dan\nend of main, with bob\nreleased bob', 'home page, memory after four buttons');
same(after(Object.keys(acts)).used < NAMES.length, true, 'home page, each button works one time');
const app = s => s.replaceAll('app.lun', 'main.lun').replace(/^  at .+ in .+\n?/gm, '').trimEnd();   // `native` shows no calls
for (const { name, code, out } of effects) same(native(code, 'run'), out, `home page, effects, ${name}`);
const plain = s => s.replace(/__\d+/g, '').replace(/\s+/g, ' ').replace(/ \)/g, ')');                // without line breaks and the numbers of new names
for (const { name, code, out } of macros) same(plain(native(code, 'expand')), plain(out), `home page, macros, ${name}`);
for (const { name, code, out } of tools) {
  if (name === 'watch') same(native(code, 'check'), native('(defn main [])', 'check'), 'home page, lunula watch');    // tests/hot.py runs it
  else same(native(code, name), app(out), `home page, lunula ${name}`);
}
const proofs = lun('bench').flatMap(f => [...spawnSync(L, ['verify', f], { encoding: 'utf8' }).stdout.matchAll(/elided=(\d+)\/(\d+)/g)]);
same([1, 2].map(k => proofs.reduce((n, m) => n + Number(m[k]), 0)), [numbers.proved, numbers.proved], 'home page: the proved checks of bench/');
same((readFileSync(process.argv[2]).length / 1e6).toFixed(1), String(numbers.megabytes), 'home page: the size of the compiler');
same(web.compile('(defn main [] (println "Hello!"))', () => {}).length, numbers.hello, 'home page: the size of a small program');
const lines = lun('compiler').reduce((n, f) => n + read(f).split('\n').length - 1, 0);
for (const f of ['web/index.html', 'README.md']) {
  const limit = read(f).match(/The compiler is less than ([\d,]+) lines of Lunula/);
  same(lines < Number(limit?.[1].replaceAll(',', '')), true, `${f}: the compiler has ${lines} lines`);
}
same([...read('web/index.html').matchAll(/tutorial\.html#([\w-]+)/g)].map(m => m[1]).filter(id => !all.some(l => l.id === id)), [], 'home page: links to lessons');
rmSync(dir, { recursive: true });
console.log(`web: ${count} checks, ${failed} failed`);
process.exit(failed ? 1 : 0);
