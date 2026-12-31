// The page of the tutorial: lessons on the left, a program and its console on the right.
import { complete, forms, highlight, indent } from './syntax.js';
import { lessons } from './lesson.js';
import { page } from './host.js';

const $ = id => document.getElementById(id);
const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const code = $('code'), log = $('log'), input = $('input');
// A browser can refuse to store things. Then the page only forgets them.
const store = {
  get: k => { try { return localStorage.getItem(`lunula:${k}`); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(`lunula:${k}`, v); } catch { /* see above */ } },
};

let module, worker, busy = false, events = 0, defs = [], out = '', show = null;
let all = [], now = null, place = 0;                        // place: where the reader left the lesson
const narrow = matchMedia('(max-width: 900px)'), touch = matchMedia('(pointer: coarse)');
const done = new Set((store.get('done') ?? '').split(' ').filter(Boolean));

// --- the editor ---
function paint() {
  const mine = document.activeElement === code && code.selectionStart === code.selectionEnd;
  $('editor').firstElementChild.innerHTML = `${highlight(code.value, mine ? code.selectionStart : -1)}\n`;
  follow();
}
function follow() { const pre = $('editor').firstElementChild; pre.scrollTop = code.scrollTop; pre.scrollLeft = code.scrollLeft; }
function type(field, text) {                               // like a person, so that undo works
  field.focus();
  if (!document.execCommand('insertText', false, text)) field.setRangeText(text, field.selectionStart, field.selectionEnd, 'end');
}
function load(src) {
  if (code.value === src) return;
  if (touch.matches) {                                     // focus would open the keyboard on top of the result
    code.value = src; code.scrollTop = 0;
    code.dispatchEvent(new Event('input'));
    return;
  }
  code.focus({ preventScroll: true }); code.select(); type(code, src);
  code.setSelectionRange(0, 0); code.scrollTop = 0;
  paint();
}
function newline(e, field) {
  e.preventDefault();
  type(field, `\n${' '.repeat(indent(field.value, field.selectionStart))}`);
}
function goto(line, col) {
  const at = code.value.split('\n').slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0) + col - 1;
  code.focus(); code.setSelectionRange(at, at);
  code.scrollTop = Math.max(0, (line - 4) * parseFloat(getComputedStyle(code).lineHeight));
  paint();
}

// --- the console ---
function print(text, kind = '') {
  const end = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  const e = make('span', { className: kind });
  for (const part of text.split(/(^main\.lun:\d+:\d+)/m)) {
    const m = part.match(/^main\.lun:(\d+):(\d+)$/);
    e.append(m ? make('button', { textContent: `line ${m[1]}`, title: 'Go to this place', onclick: () => goto(+m[1], +m[2]) }) : part);
  }
  log.append(e);
  while (log.childNodes.length > 2000) log.firstChild.remove();
  if (end) log.scrollTop = log.scrollHeight;
}
function fresh() {                                         // the next text starts on a new line
  if (log.textContent && !log.textContent.endsWith('\n')) print('\n');
}

// --- the worker ---
function hire() {
  worker?.terminate();
  worker = new Worker('worker.js', { type: 'module' });
  worker.onmessage = ({ data }) => {
    if (data.out) for (const [fd, text] of data.out) { print(text, fd === 2 ? 'err' : ''); out += text; }
    if (data.dom) draw(data.dom);
    if (data.done) finish(data.done);
  };
  worker.onerror = e => { print(`This page has an error: ${e.message}\n`, 'err'); state(false); };
  worker.postMessage({ module });
}
function state(on, text = '') {
  busy = on;
  for (const id of ['run', 'test', 'verify']) $(id).disabled = on;
  $('status').textContent = text;
  clearTimeout(state.timer);
  $('stop').hidden = true;
  if (on) state.timer = setTimeout(() => { $('stop').hidden = false; $('status').textContent = 'Running…'; }, 300);
}
function ask(message) {
  if (busy || !module) return;
  state(true);
  out = '';
  state.from = performance.now();
  worker.postMessage(message);
}
function go(what) {
  if (busy || !module) return;
  log.replaceChildren();
  $('page').hidden = true; show = null;
  ask({ what, src: code.value });
}
function finish({ what, code: status, bad, defs: got }) {
  if (what === 'event' && --events > 0) return;
  const ms = performance.now() - state.from;
  state(false, what === 'event' || what === 'eval' ? '' : bad ? 'Not a program yet' : status ? 'Stopped' : `${what === 'verify' ? 'Checked' : 'Compiled and run'} in ${ms < 10 ? ms.toFixed(1) : Math.round(ms)} ms`);
  if (got) defs = got;
  fresh();
  const t = now?.task;
  if (t && !status && what !== 'eval' && what !== 'event' && out.trimEnd() === t.out) solved();
}
function send(h, v) {                                      // events wait for each other, so a fast click is not lost
  if (busy && !events) return;
  if (!events++) state(true);
  worker.postMessage({ what: 'event', h, v });
}
function draw(ops) {
  const frame = $('page');
  if (!show) {
    frame.hidden = false;
    const doc = frame.contentDocument;
    doc.open(); doc.write('<!doctype html><title>Lunula</title><body>'); doc.close();
    show = page(doc.body, send);
  }
  show(ops);
}

// --- the lessons ---
function sample(src, how, text) {
  const run = make('button', { textContent: { verify: 'Show the proofs', test: 'Run the tests' }[how] ?? 'Run this' });
  run.onclick = () => { load(src); toWork(); go(how === 'error' ? 'run' : how); };
  const box = make('div', { className: 'sample' }, make('pre', { innerHTML: highlight(src) }));
  if (text) box.append(make('pre', { className: 'out', textContent: text }));
  box.append(run);
  return box;
}
function toWork() { if (narrow.matches) { place = scrollY; $('work').scrollIntoView(); } }
function solved() {
  const box = document.querySelector('.task');
  if (!done.has(now.id)) { done.add(now.id); store.set('done', [...done].join(' ')); menu(); }
  if (box.classList.contains('done')) return;
  box.classList.add('done');
  const top = $('work').offsetTop;
  box.append(make('p', { className: 'praise', textContent: 'Done. Your program prints the right thing.' }));
  if (narrow.matches) scrollBy(0, $('work').offsetTop - top);   // the new line is above the program: keep the program in place
  print('Right! This task is done.\n', 'note');
}
function menu() {
  const tasks = all.filter(l => l.task);
  $('lessons').replaceChildren(...all.map((l, i) => make('option', { value: l.id, textContent: `${i + 1}. ${l.title}${done.has(l.id) ? ' ✓' : ''}`, selected: l === now })));
  $('progress').textContent = `${tasks.filter(l => done.has(l.id)).length} of ${tasks.length} tasks done`;
}
function open() {
  const id = decodeURIComponent(location.hash.slice(1)) || store.get('lesson');
  now = all.find(l => l.id === id) ?? all[0];
  store.set('lesson', now.id);
  const i = all.indexOf(now), text = $('lesson'), { task } = now;
  text.replaceChildren(make('p', { className: 'folio' }, make('b', { textContent: String(i + 1).padStart(2, '0') }), 'Lesson'), make('h2', { textContent: now.title }));
  let box = text;
  for (const b of now.blocks) {
    if (b.html?.startsWith('<p><strong>Your task.')) text.append(box = make('section', { className: 'task' }));
    if (b.code) box.append(sample(b.code, b.how, b.out)); else box.insertAdjacentHTML('beforeend', b.html);
  }
  if (task) {
    box.append(make('button', { className: 'main', textContent: 'Start the task', onclick: () => { load(task.start); toWork(); } }),
      make('details', {}, make('summary', { textContent: 'Show the answer' }), sample(task.answer, task.out.startsWith('verified:') ? 'verify' : 'run')));
  }
  const link = (l, label) => make('button', { textContent: label, onclick: () => { location.hash = l.id; } });
  text.append(make('nav', {}, i ? link(all[i - 1], 'Back') : make('span'), i < all.length - 1 ? link(all[i + 1], `Next: ${all[i + 1].title}`) : ''));
  text.scrollTop = 0;
  place = 0;
  if (narrow.matches) scrollTo(0, 0);
  menu();
  code.value = store.get(`code:${now.id}`) ?? now.blocks.find(b => b.code)?.code ?? '(defn main []\n  (println "Hello!"))';
  code.setSelectionRange(0, 0);
  code.blur();                                             // Safari gives the focus to a field with a new selection
  paint();
}

// --- events ---
code.addEventListener('input', () => { paint(); store.set(`code:${now.id}`, code.value); });
code.addEventListener('scroll', follow);
code.addEventListener('blur', paint);
document.addEventListener('selectionchange', () => { if (document.activeElement === code) paint(); });
code.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.isComposing && !(e.ctrlKey || e.metaKey)) newline(e, code);
});
document.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); go('run'); } });
for (const id of ['run', 'test', 'verify']) $(id).onclick = () => go(id);
$('stop').onclick = () => { hire(); show = null; events = 0; fresh(); print('Stopped.\n', 'err'); state(false); };
$('back').onclick = () => scrollTo(0, place);
$('lessons').onchange = e => { location.hash = e.target.value; };
addEventListener('hashchange', () => { open(); $('lesson').focus({ preventScroll: true }); });

const said = [];
let back = 0;
const grow = () => { input.rows = input.value.split('\n').length; };
input.addEventListener('input', grow);
input.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.isComposing && !(e.ctrlKey || e.metaKey)) {
    const text = input.value;
    if (!complete(text)) { newline(e, input); grow(); return; }
    e.preventDefault();
    if (busy || !text.trim()) return;
    said.push(text); back = said.length;
    print(`> ${text}\n`, 'in');
    log.scrollTop = log.scrollHeight;
    input.value = ''; grow();
    ask({ what: 'eval', defs, input: text });
  } else if ((e.key === 'ArrowUp' && back > 0 && !input.value.slice(0, input.selectionStart).includes('\n')) ||
             (e.key === 'ArrowDown' && back < said.length && !input.value.slice(input.selectionEnd).includes('\n'))) {
    e.preventDefault();
    back += e.key === 'ArrowUp' ? -1 : 1;
    input.value = said[back] ?? ''; grow();
  }
});
$('console').addEventListener('click', e => { if (e.target === $('console') || (e.target === log && !String(getSelection()))) input.focus(); });

// --- start ---
try {
  const get = async f => { const r = await fetch(f); if (!r.ok) throw new Error(`${f}: ${r.status}`); return r; };
  const text = get('tutorial.md').then(r => r.text()), bytes = get('lunula.wasm').then(r => r.arrayBuffer());
  all = lessons(await text);
  open();
  module = await WebAssembly.compile(await bytes);
  hire();
  state(false);
  input.disabled = false;
  print('Type a form here to see its value. After Run, the console knows the functions of your program.\n', 'note');
} catch (e) {
  $('status').textContent = '';
  $('lesson').append(make('p', { textContent: `The page did not load (${e.message}). Build it with \`make web\`, and open it through a web server, not as a file.` }));
}
