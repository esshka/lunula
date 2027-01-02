// The landing page: each chapter shows a program and what Lunula says about it.
import { highlight } from './syntax.js';
import { demos, speed } from './demos.js';
import { CAPS, NAMES, acts, after, clause, commands, effects, macros, memory, numbers, promised, promises, refusal, tools } from './chapters.js';
import { ask, load } from './ask.js';

const $ = id => document.getElementById(id);
const make = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const words = s => s.split('`').map((t, k) => k % 2 ? make('code', { textContent: t }) : t);
const paint = (pre, src) => { pre.innerHTML = `${highlight(src, -1)}\n`; };

// Tabs for `items`, with the arrow keys. `show(item, i)` fills the panel.
function tabs(list, panel, items, show) {
  let now = 0;
  panel.id ||= `${list.parentElement.id}-view`;
  const choose = i => {
    now = i;
    [...list.children].forEach((t, k) => { t.ariaSelected = k === i; t.tabIndex = k === i ? 0 : -1; });
    panel.setAttribute('aria-labelledby', list.children[i].id);
    show(items[i], i);
  };
  list.append(...items.map((d, i) => make('button', { id: `${panel.id}-${i}`, role: 'tab', textContent: d.name, onclick: () => choose(i) })));
  for (const t of list.children) t.setAttribute('aria-controls', panel.id);
  list.onkeydown = e => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (step) { choose((now + step + items.length) % items.length); list.children[now].focus(); }
  };
  choose(0);
}

// the first screen
const line = document.querySelector('#commands .cmd');
tabs(document.querySelector('#commands .tabs'), document.querySelector('#commands .view'), commands, c => { line.textContent = c.code; $('copy').textContent = 'Copy'; });
$('copy').onclick = async () => {
  try { await navigator.clipboard.writeText(line.textContent); $('copy').textContent = 'Copied'; } catch { getSelection().selectAllChildren(line); }
};
$('proved-count').textContent = $('proved-all').textContent = numbers.proved;
$('megabytes').textContent = numbers.megabytes;
$('hello').textContent = numbers.hello;

// 01: the closing arc arrives when a proof is found
let demo;
const clock = () => { const d = new Date(); return `${d.toTimeString().slice(0, 8)}.${String(d.getMilliseconds()).padStart(3, '0')}`; };
function check() {
  $('sent').textContent = clock();
  ask('proved', 'run', $('code').value, ({ code, bad, text }) => verdict(code === 0 ? 'good' : bad ? 'bad' : 'stopped', text));
}
function verdict(state, text) {
  $('orbit').dataset.state = state;
  $('heard').textContent = state === 'good' ? clock() : 'no answer';
  const fact = name => text.match(new RegExp(`= ${name}: +(.*)`))?.[1];
  const refused = text.match(/error\[(\w+)\]: ([^\n]*)/);
  $('word').textContent = state === 'good' ? demo.word : state === 'stopped' ? 'It compiled, then stopped' : fact('missing') ? 'No proof' : 'It does not compile';
  const facts = state !== 'bad' ? [] : fact('missing') ? [['Known', fact('known')], ['Missing', fact('missing')]] : [['Why', refused?.[2] ?? text]];
  $('facts').replaceChildren(...facts.flatMap(([k, v]) => [make('dt', { textContent: k }), make('dd', { textContent: v })]));
  $('output').textContent = text.trimEnd();
}
function put(src) {
  $('code').value = src;
  $('reset').hidden = src === demo.bad;
  $('fix').hidden = src === demo.good;
  paint($('editor').firstElementChild, src); check();
}
let typing;
$('code').oninput = () => {
  paint($('editor').firstElementChild, $('code').value);
  $('reset').hidden = $('fix').hidden = false; clearTimeout(typing); typing = setTimeout(check, 350);
};
$('code').onscroll = () => { const p = $('editor').firstElementChild; p.scrollLeft = $('code').scrollLeft; p.scrollTop = $('code').scrollTop; };
$('fix').onclick = () => { put(demo.good); $('reset').focus({ preventScroll: true }); $('verdict').scrollIntoView({ block: 'nearest' }); };
$('reset').onclick = () => { put(demo.bad); $('fix').focus({ preventScroll: true }); };
tabs($('tabs'), $('bench'), demos, d => {
  demo = d;
  clearTimeout(typing);
  $('say').replaceChildren(...words(d.say));
  $('fix').textContent = d.button;
  put(d.bad);
});

// 02
const maxRatio = Math.max(1, ...Object.values(speed).map(row => row[2]));
$('rows').style.setProperty('--rust-time', `${100 / maxRatio}%`);
$('rows').append(...Object.entries(speed).sort((a, b) => a[1][2] - b[1][2]).map(([name, [ours, rust, ratio]]) => {
  const bar = make('i', {});
  bar.style.width = `${100 * ratio / maxRatio}%`;
  return make('tr', {}, make('th', { scope: 'row', textContent: name }), make('td', { className: 'bar' }, make('span', {}, bar)),
    ...[`${(1 / ratio).toFixed(1)}×`, `${ours} ms`, `${rust} ms`].map(textContent => make('td', { textContent })));
}));

// 03
let caps = ['fs/Read'];
function promise() {
  $('clause').textContent = clause(caps);
  for (const b of $('caps').children) b.ariaPressed = caps.includes(b.textContent);
  ask('promised', 'verify', promised(caps), ({ text }) => promises.forEach(({ name }, i) => {
    const row = $('promises').children[i], needs = refusal(text, name);
    row.dataset.state = needs ? 'bad' : 'good';
    row.lastElementChild.textContent = needs ? `Refused: it needs ${needs}` : 'Kept';
  }));
}
$('caps').append(...CAPS.map(c => make('button', { textContent: c, onclick: () => { caps = CAPS.filter(x => (x === c) !== caps.includes(x)); promise(); } })));
$('promises').append(...promises.map(({ name, does }) => make('li', {},
  make('p', {}, make('code', { textContent: name }), make('span', {}, ...words(does))), make('i', { ariaHidden: 'true' }), make('p', { className: 'verdict', textContent: '…' }))));
promise();

// 04
let done = [];
function release() {
  const { used, size } = after(done);
  Object.entries(acts).forEach(([, a], i) => { $('acts').children[i].disabled = used + a.uses > NAMES.length || (a.size < 1 && size === 0) || done.length === 8; });
  $('acts').lastElementChild.disabled = !done.length;
  paint($('memory-code'), memory(done));
  ask('memory', 'run', memory(done), ({ text }) => {
    const before = text.split('end of main')[0];
    $('cells').replaceChildren(...NAMES.map((n, i) => {
      const state = i >= used ? 'free' : before.includes(`released ${n}\n`) ? 'gone' : 'live';
      const li = make('li', {}, make('b', { textContent: state === 'free' ? '' : n }), { free: '', gone: 'released', live: 'in use' }[state]);
      li.dataset.state = state;
      return li;
    }));
    $('memory-out').textContent = text.trimEnd();
  });
}
$('acts').append(...Object.entries(acts).map(([id, a]) => make('button', { className: 'quiet', textContent: a.label, onclick: () => { done = [...done, id]; release(); } })),
  make('button', { className: 'plain', textContent: 'Start again', onclick: () => { done = []; release(); } }));
release();

// 05, 06, 07: a program, and what a command says about it
function split(id, items, command) {
  const at = s => $(id).querySelector(s);
  tabs(at('.tabs'), at('.view'), items, d => {
    at('.say').replaceChildren(...words(d.say));
    paint(at('.code'), d.code.trimEnd());
    at('.cmd').textContent = `lunula ${command ?? d.name} app.lun`;
    if (command === 'expand') paint(at('.out'), d.out); else at('.out').textContent = d.out;
  });
}
split('answered', effects, 'run');
split('unfolded', macros, 'expand');
split('inside', tools);

try { await load(); $('fix').disabled = false; } catch {
  $('word').textContent = 'The compiler did not load';
  $('facts').replaceChildren(make('dd', { textContent: 'Open this page through a web server. In the repository: make web' }));
  $('memory-out').textContent = 'The compiler did not load.';
  for (const b of document.querySelectorAll('#caps button, #acts button')) b.disabled = true;
}
