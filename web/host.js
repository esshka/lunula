// Host for Lunula wasm modules: console output plus the std/ui command stream.
const dec = new TextDecoder();

// Reads the commands of (ui/flush) from the memory of the module.
export function decode(buffer, p, n) {
  const v = new DataView(buffer, Number(p), Number(n)), ops = [];
  let i = 0;
  const u32 = () => { i += 4; return v.getUint32(i - 4, true); };
  const str = () => { const n = u32(); i += n; return dec.decode(new Uint8Array(buffer, Number(p) + i - n, n)); };
  const shape = { 1: [u32, str], 2: [u32, str], 3: [u32, u32], 4: [u32, str], 5: [u32, str, str], 6: [u32, str, str],
                  7: [str, str], 8: [u32, str, u32], 9: [u32], 10: [u32, u32, u32, u32] };
  while (i < v.byteLength) {
    const op = v.getUint8(i++);
    if (!shape[op]) throw new Error(`bad ui opcode ${op}`);
    const args = shape[op].map(read => read());
    if (op === 10) args[3] = new Uint8ClampedArray(buffer.slice(args[3], args[3] + args[1] * args[2] * 4));
    ops.push([op, ...args]);
  }
  return ops;
}

// Returns a function that does these commands on the page of `root`. `send` gets the handler id and the value of each event.
export function page(root, send) {
  const doc = root.ownerDocument, nodes = [root];
  let sheet;
  const css = () => sheet ??= doc.head.appendChild(doc.createElement('style')).sheet;
  const act = {
    1: (e, tag) => { nodes[e] = doc.createElement(tag); },
    2: (e, tag) => { nodes[e] = doc.createElementNS('http://www.w3.org/2000/svg', tag); },
    3: (e, kid) => nodes[e].appendChild(nodes[kid]),
    4: (e, s) => { nodes[e].textContent = s; },
    5: (e, k, s) => { nodes[e].setAttribute(k, s); if (k === 'value') nodes[e].value = s; },
    6: (e, k, s) => nodes[e].style.setProperty(k, s),
    7: (selector, s) => css().insertRule(`${selector} { ${s} }`, css().cssRules.length),
    8: (e, ev, h) => nodes[e].addEventListener(ev, x => send(BigInt(h), BigInt(Math.trunc(Number(x.target.value)) || 0))),
    9: e => nodes[e].replaceChildren(),
    10: (e, w, h, px) => {
      nodes[e].width = w; nodes[e].height = h;
      nodes[e].getContext('2d').putImageData(new ImageData(px, w, h), 0, 0);
    },
  };
  return ops => { for (const [op, ...args] of ops) act[op](...args); };
}

// For the hash of a `Map`. It can run before the module has its memory.
export const random = () => crypto.getRandomValues(new BigInt64Array(1))[0];

export async function start(url, root = document.body) {
  let mem, exports;
  const show = page(root, (h, v) => exports.on_event(h, v));
  const env = {
    lunula_write(fd, p, n) {
      const s = dec.decode(new Uint8Array(mem.buffer, Number(p), Number(n)));
      (fd === 2n ? console.error : console.log)(s.replace(/\n$/, ''));
    },
    lunula_dom(p, n) { show(decode(mem.buffer, p, n)); },
    lunula_random: random,
  };
  ({ instance: { exports } } = await WebAssembly.instantiateStreaming(fetch(url), { env }));
  mem = exports.memory;
  exports.main();
  return exports;
}
