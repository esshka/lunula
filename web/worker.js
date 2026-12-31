// Compiles and runs programs away from the page, so that a loop without an end stops with the worker.
import { Lunula } from './lunula.js';
import { forms } from './syntax.js';

const LIMIT = 1_000_000;                                   // characters that one run can print
class TooMuch extends Error {}
let lunula, event, out = [], printed = 0, sent = 0;

function flush() {
  if (out.length) postMessage({ out });
  out = []; sent = performance.now();
}
function write(fd, text) {
  if (!text) return;
  if ((printed += text.length) > LIMIT) throw new TooMuch();
  if (out.at(-1)?.[0] === fd) out.at(-1)[1] += text; else out.push([fd, text]);
  if (performance.now() - sent > 40) flush();
}
const dom = ops => { flush(); postMessage({ dom: ops }); };

function act({ what, src, defs, input, h, v }) {
  if (what === 'event') return { code: event?.(h, v) ?? 0 };
  if (what === 'eval') return { code: 0, defs: lunula.eval(defs, input, write, () => write(2, 'Only Run can draw a page.\n')) };
  event = null;
  if (what === 'verify') { lunula.verify(src, write); return { code: 0 }; }
  const all = forms(src), test = what === 'test' || (!all.some(f => f.name === 'main') && all.some(f => f.text.startsWith('(deftest')));
  const wasm = lunula.compile(src, write, { test });
  if (!wasm) return { code: 1, bad: true };
  const r = test ? lunula.test(wasm, write, dom) : lunula.run(wasm, write, dom);
  event = r.event;
  return { code: r.code, defs: all.filter(f => f.def) };
}

onmessage = ({ data }) => {
  if (data.module) { lunula = new Lunula(data.module); return; }
  printed = 0; sent = performance.now();
  let r = { code: 1 };
  try { r = act(data); } catch (e) {
    printed = 0;
    write(2, e instanceof TooMuch ? '\nStopped: the program printed one million characters.\n' : `This page has an error: ${e.message}\n`);
  }
  flush();
  postMessage({ done: { what: data.what, ...r } });
};
