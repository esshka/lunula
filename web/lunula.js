// The Lunula compiler and its programs in a browser or in node. Nothing here touches the page.
import { decode, random } from './host.js';
import { forms } from './syntax.js';

const enc = new TextEncoder();
class Exit extends Error { constructor(code) { super(`exit ${code}`); this.code = code; } }

// What a module can import: the output, and the C functions behind std/fs, std/sys, std/time and std/crypto. Files live in a Map.
function system(files, write, dom) {
  let mem;
  const open = [null, null, null], text = [null, new TextDecoder(), new TextDecoder()];
  const bytes = (p, n) => new Uint8Array(mem.buffer, Number(p), Number(n));
  const cstr = p => { const b = new Uint8Array(mem.buffer, Number(p)); return new TextDecoder().decode(b.subarray(0, b.indexOf(0))); };
  const path = p => new URL(cstr(p), 'file:///').pathname;
  const put = f => BigInt(open.push(f) - 1);
  const env = {
    lunula_write: (fd, p, n) => { if (mem) write(Number(fd), text[Number(fd)].decode(bytes(p, n), { stream: true })); },
    lunula_dom: (p, n) => dom(decode(mem.buffer, p, n)),
    exit: code => { throw new Exit(Number(code)); },
    strlen: p => BigInt(new Uint8Array(mem.buffer, Number(p)).indexOf(0)),
    getenv: () => 0n,
    realpath: p => p,
    access: p => files.has(path(p)) ? 0n : -1n,
    open: p => files.has(path(p)) ? put({ data: files.get(path(p)), at: 0 }) : -1n,
    read: (fd, to, n) => {
      const f = open[Number(fd)];
      if (!f) return 0n;
      const part = f.data.subarray(f.at, f.at += Number(n));
      bytes(to, part.length).set(part);
      return BigInt(part.length);
    },
    close: () => 0n,
    fopen: p => { files.set(path(p), new Uint8Array()); return put({ name: path(p) }); },
    fwrite: (p, size, n, f) => {
      const { name } = open[Number(f)], old = files.get(name), add = bytes(p, size * n), all = new Uint8Array(old.length + add.length);
      all.set(old); all.set(add, old.length);
      files.set(name, all);
      return n;
    },
    fclose: () => 0n,
    unlink: p => files.delete(path(p)) ? 0n : -1n,
    lunula_random: random,
    getentropy: (p, n) => { crypto.getRandomValues(bytes(p, n)); return 0n; },
    clock_gettime: (_, p) => {
      const ns = BigInt(Math.round(performance.now() * 1e6));
      new BigInt64Array(mem.buffer, Number(p), 2).set([ns / 1000000000n, ns % 1000000000n]);
      return 0n;
    },
  };
  return { env, use: m => { mem = m; } };
}

// Calls `f`. A stop of the program is a normal result: it already printed why, except for the cases below.
function guard(write, f) {
  try { f(); return 0; } catch (e) {
    if (e instanceof Exit) return e.code;
    if (e instanceof RangeError || /call stack|recursion/i.test(e.message)) write(2, 'The program stopped: too many calls inside calls. Does this recursion end?\n');
    else if (!(e instanceof WebAssembly.RuntimeError)) throw e;
    else if (!/unreachable/.test(e.message)) write(2, `The program stopped: ${e.message}\n`);
    return 1;
  }
}

export class Lunula {
  constructor(module) {
    this.module = module;                                  // of build/web/lunula.wasm
    this.files = new Map();
    this.#call(() => {}, x => x.unpack());
  }
  #call(write, f) {
    const sys = system(this.files, write), { exports } = new WebAssembly.Instance(this.module, { env: sys.env });
    sys.use(exports.memory);
    let r;
    guard(write, () => { r = f(exports); });
    return r;
  }
  // Returns the bytes of a wasm module, or null after an error, which `write(fd, text)` got.
  compile(src, write, { test = false } = {}) {
    this.files.set('/main.lun', enc.encode(src));
    return this.#call(write, x => x.compile(test ? 1n : 0n)) ? this.files.get('/main.wasm') : null;
  }
  verify(src, write) {
    this.files.set('/main.lun', enc.encode(src));
    this.#call(write, x => x.verify());
  }
  // Runs a compiled program. Returns { code, event }: `event` sends an event of the page, if the program wants them.
  run(wasm, write, dom, entry = 'main') {
    const module = new WebAssembly.Module(wasm), sys = system(new Map(), write, dom);
    const missing = WebAssembly.Module.imports(module).map(i => i.name).filter(name => !(name in sys.env));
    if (missing.length) { write(2, `This program needs \`${missing[0]}\` from the system, and a browser does not have it.\n`); return { code: 1 }; }
    let x;
    const code = guard(write, () => {
      x = new WebAssembly.Instance(module, sys).exports;
      sys.use(x.memory);
      if (!x[entry]) { write(2, 'This program has no (defn main [] ...), so there is nothing to start.\n'); throw new Exit(1); }
      x[entry]();
    });
    if (code && !x) write(2, 'The program stopped before `main`: look at the first values of its globals.\n');
    return { code, event: code === 0 && x.on_event ? (h, v) => guard(write, () => x.on_event(h, v)) : null };
  }
  // Runs each test in a new instance, so a test that stops does not stop the others. Prints the same as `lunula test`.
  test(wasm, write, dom) {
    const names = WebAssembly.Module.exports(new WebAssembly.Module(wasm)).map(e => e.name).filter(n => n.startsWith('test:'));
    if (!names.length) { write(2, 'lunula: no (deftest ...) to run\n'); return { code: 1 }; }
    let failed = 0;
    names.forEach((entry, i) => {
      write(1, `test ${i + 1}/${names.length}: ${entry.replace(/^test:\d+:/, '')}\n`);
      const { code } = this.run(wasm, write, dom, entry);
      if (code) { failed++; write(1, `  failed with status ${code}\n`); }
    });
    write(1, `${names.length - failed} test(s) passed${failed ? `, ${failed} failed` : ''}\n`);
    return { code: failed ? 1 : 0, event: null };
  }
  // One input of the REPL. `defs` are the definitions so far; returns the new ones. A definition replaces an older one with its name.
  eval(defs, input, write, dom) {
    const say = (fd, s) => write(fd, s.replace(/^main\.lun:\d+:\d+: /gm, ''));
    for (const f of forms(input)) {
      if (f.def) {
        const next = [...defs.filter(d => !f.name || d.name !== f.name), f];
        if (this.compile(program(next, '(do)'), say)) defs = next;
      } else {                                             // print the value if there is one, otherwise only run it
        const wasm = this.compile(program(defs, `(println\n${f.text}\n)`), () => {}) ?? this.compile(program(defs, `\n${f.text}\n(do)`), say);
        if (wasm) this.run(wasm, say, dom, 'repl_line');
      }
    }
    return defs;
  }
}
const program = (defs, body) => `${defs.map(d => d.text).join('\n')}\n(defn repl-line [] ${body})`;
