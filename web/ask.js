// Questions to the compiler in the worker, one after the other.
const LIMIT = 4000;                                        // ms: an edited program can have a loop without an end
const waiting = new Map();
let module, worker, now = null;

export async function load() {
  const r = await fetch('lunula.wasm');
  if (!r.ok) throw new Error(r.status);
  module = await WebAssembly.compile(await r.arrayBuffer());
  start(); next();
}
function start() {
  worker = new Worker('worker.js', { type: 'module' });
  worker.postMessage({ module });
  worker.onmessage = ({ data }) => {
    if (data.out) now.text += data.out.map(o => o[1]).join('');
    if (data.done) finish(data.done);
  };
}
function next() {
  if (!module || now || !waiting.size) return;
  const [who, { what, src, answer }] = waiting.entries().next().value;
  waiting.delete(who);
  now = { answer, text: '', timer: setTimeout(() => {
    worker.terminate(); start();
    now.text += '\nStopped: the program ran for 4 seconds.\n';
    finish({ code: 1 });
  }, LIMIT) };
  worker.postMessage({ what, src });
}
function finish({ code, bad = false }) {
  const { answer, text, timer } = now;
  clearTimeout(timer);
  now = null;
  answer({ code, bad, text });
  next();
}
// `answer` gets { code, bad, text }. A new question of the same chapter takes the place of one that still waits.
export function ask(who, what, src, answer) { waiting.set(who, { what, src, answer }); next(); }
