// The landing page: the compiler in a worker, and the closing arc that arrives when a proof is found.
import { highlight } from './syntax.js';
import { demos, speed } from './demos.js';

const $ = id => document.getElementById(id);
const make = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const LIMIT = 4000;                                        // ms: an edited program can have a loop without an end
let module, worker, busy = false, again = false, timer, now = 0, text = '';

function start() {
  worker = new Worker('worker.js', { type: 'module' });
  worker.postMessage({ module });
  worker.onmessage = ({ data }) => {
    if (data.out) text += data.out.map(o => o[1]).join('');
    if (data.done) finish(data.done);
  };
}
function check() {
  if (!module) return;
  if (busy) { again = true; return; }
  busy = true; text = '';
  $('sent').textContent = clock();
  worker.postMessage({ what: 'run', src: $('code').value });
  timer = setTimeout(() => { worker.terminate(); start(); text += '\nStopped: the program ran for 4 seconds.\n'; finish({ code: 1 }); }, LIMIT);
}
function finish({ code, bad }) {
  clearTimeout(timer);
  busy = false;
  if (again) { again = false; check(); return; }
  show(code === 0 ? 'good' : bad ? 'bad' : 'stopped');
}
function show(state) {
  $('orbit').dataset.state = state;
  $('heard').textContent = state === 'good' ? clock() : 'no answer';
  const fact = name => text.match(new RegExp(`= ${name}: +(.*)`))?.[1];
  const refused = text.match(/error\[(\w+)\]: ([^\n]*)/);
  $('word').textContent = state === 'good' ? demos[now].word : state === 'stopped' ? 'It compiled, then stopped'
    : fact('missing') ? 'No proof' : refused?.[1] === 'capability_violation' ? 'It breaks its promise' : 'It does not compile';
  const facts = state !== 'bad' ? [] : fact('missing') ? [['Known', fact('known')], ['Missing', fact('missing')]] : [['Why', refused?.[2] ?? text]];
  $('facts').replaceChildren(...facts.flatMap(([k, v]) => [make('dt', { textContent: k }), make('dd', { textContent: v })]));
  $('output').textContent = text.trimEnd();
}
const clock = () => { const d = new Date(); return `${d.toTimeString().slice(0, 8)}.${String(d.getMilliseconds()).padStart(3, '0')}`; };
function paint() { $('editor').firstElementChild.innerHTML = `${highlight($('code').value, -1)}\n`; }
function put(src) {
  $('code').value = src;
  $('reset').hidden = src === demos[now].bad;
  $('fix').hidden = src === demos[now].good;
  paint(); check();
}
function choose(i) {
  now = i;
  [...$('tabs').children].forEach((t, k) => { t.ariaSelected = k === i; t.tabIndex = k === i ? 0 : -1; });
  $('bench').setAttribute('aria-labelledby', `tab-${i}`);
  $('say').replaceChildren(...demos[i].say.split('`').map((s, k) => k % 2 ? make('code', { textContent: s }) : s));
  $('fix').textContent = demos[i].button;
  put(demos[i].bad);
}

$('tabs').append(...demos.map((d, i) => make('button', { id: `tab-${i}`, role: 'tab', textContent: d.name, onclick: () => choose(i) })));
[...$('tabs').children].forEach(t => t.setAttribute('aria-controls', 'bench'));
$('tabs').onkeydown = e => {
  const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (step) { choose((now + step + demos.length) % demos.length); $('tabs').children[now].focus(); }
};
let typing;
$('code').oninput = () => { paint(); $('reset').hidden = $('fix').hidden = false; clearTimeout(typing); typing = setTimeout(check, 350); };
$('code').onscroll = () => { const p = $('editor').firstElementChild; p.scrollLeft = $('code').scrollLeft; p.scrollTop = $('code').scrollTop; };
$('fix').onclick = () => { put(demos[now].good); $('reset').focus({ preventScroll: true }); $('verdict').scrollIntoView({ block: 'nearest' }); };
$('reset').onclick = () => { put(demos[now].bad); $('fix').focus({ preventScroll: true }); };

$('rows').append(...Object.entries(speed).sort((a, b) => a[1][0] / a[1][1] - b[1][0] / b[1][1]).map(([name, [ours, rust]]) => {
  const bar = make('i', {});
  bar.style.width = `${100 * ours / rust}%`;
  return make('tr', {}, make('th', { scope: 'row', textContent: name }),
    make('td', { className: 'bar' }, make('span', {}, bar)), make('td', { textContent: `${ours} ms` }), make('td', { textContent: `${rust} ms` }));
}));

choose(0);
try {
  const r = await fetch('lunula.wasm');
  if (!r.ok) throw new Error(r.status);
  module = await WebAssembly.compile(await r.arrayBuffer());
  start(); $('fix').disabled = false; check();
} catch {
  $('word').textContent = 'The compiler did not load';
  $('facts').replaceChildren(make('dd', { textContent: 'Open this page through a web server. In the repository: make web' }));
}
