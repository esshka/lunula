// The text of Lunula code: tokens, colors, top-level forms and indentation. The same tokens as compiler/reader.lun.
const TOKEN = /(?<space>[\s,]+)|(?<comment>;[^\n]*|#\|[^]*?(?:\|#|$))|(?<string>"(?:[^"\\]|\\[^])*"?)|(?<char>\\[^][^\s()[\]";,]*)|(?<open>[([])|(?<close>[)\]])|(?<quote>~@|['`~]|#_)|(?<atom>[^\s()[\]";,]+)/gy;

// These take a body, so a new line in them starts two columns to the right.
const BODY = new Set(('comptime def defcap defeffect defenum defer defmacro defn defn- defstruct deftest deftype do dotimes doto each extern fn for ' +
  'handle if-target impl let loop match unless var when while').split(' '));
export const FORMS = new Set([...BODY, ...('-> ->> and as assert assert= at become break cond continue else hash-of if ignore inst new not or panic print ' +
  'println derive eprint eprintln quasiquote quote resume return set! some! str swap! take the try! unquote use inc! dec! += -= *= wrap+ wrap- wrap* abs min max').split(' ')]);
const TYPES = new Set('i64 f64 bool str never u8 i32 u32'.split(' '));
const DEFINES = /^(def|defn-?|defstruct|defenum|deftype|defmacro|defcap|defeffect|deftest|var|use|impl|extern|comptime)$/;
const NAMELESS = /^(use|impl|extern|comptime)$/;

export function tokens(src) {
  const out = [];
  for (const m of src.matchAll(TOKEN)) {
    const kind = Object.keys(m.groups).find(k => m.groups[k] !== undefined);
    out.push({ kind, text: m[0], at: m.index });
  }
  return out;
}

const color = (text, head, defines) =>
  head ? (FORMS.has(text) ? 'form' : 'call')
    : defines ? 'name'
    : /^[-+]?\d/.test(text) || text === 'true' || text === 'false' ? 'number'
    : /^:./.test(text) ? 'key'
    : TYPES.has(text) || /^[A-Z]/.test(text) ? 'type' : '';
const escape = s => s.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]);

// The innermost form around the caret, or the one that the caret touches: [index of its first token, index of its last token].
export function around(ts, caret) {
  const stack = [];
  let best = null;
  ts.forEach((t, i) => {
    if (t.kind === 'open') stack.push(i);
    if (t.kind === 'close' && stack.length) {
      const from = stack.pop();
      if (!best && ts[from].at <= caret && caret <= t.at + 1) best = [from, i];
    }
  });
  return best;
}

export function highlight(src, caret = -1) {
  const ts = tokens(src), here = caret >= 0 ? around(ts, caret) : null;
  let html = '', head = false, defines = false;
  ts.forEach((t, i) => {
    if (here?.[0] === i) html += '<mark>';
    const c = t.kind === 'atom' ? color(t.text, head, defines) : t.kind === 'open' || t.kind === 'close' ? 'paren' : t.kind;
    html += c && c !== 'space' ? `<span class="${c}">${escape(t.text)}</span>` : escape(t.text);
    if (here?.[1] === i) html += '</mark>';
    if (t.kind === 'space' || t.kind === 'comment') return;
    defines = (head && DEFINES.test(t.text)) || (defines && t.text === '(');
    head = t.text === '(' && !defines;
  });
  return html;
}

// The top-level forms: { text, def: is it a definition, name }. Comments between them are left out.
export function forms(src) {
  const out = [];
  let depth = 0, from = -1, words = [], skip = false;
  for (const t of tokens(src)) {
    if (t.kind === 'space' || t.kind === 'comment') continue;
    if (from < 0) { from = t.at; words = []; skip = t.text === '#_'; }
    if (words.length < 4 && t.kind !== 'open') words.push(t.text);
    if (t.kind === 'open') depth++;
    if (t.kind === 'close') depth--;
    if (depth > 0 || t.kind === 'quote') continue;
    const def = src[from] === '(' && DEFINES.test(words[0]);
    if (!skip) out.push({ text: src.slice(from, t.at + t.text.length), def, name: def && !NAMELESS.test(words[0]) ? words[1] : '' });
    depth = 0; from = -1;
  }
  if (from >= 0) out.push({ text: src.slice(from), def: false, name: '' });
  return out;
}

// Is every bracket and string closed?
export function complete(src) {
  let depth = 0;
  for (const t of tokens(src)) {
    if (t.kind === 'open') depth++;
    if (t.kind === 'close') depth--;
    if (t.kind === 'string' && !/^"(?:[^"\\]|\\[^])*"$/.test(t.text)) return false;
  }
  return depth <= 0;
}

// How many spaces a new line at `pos` starts with.
export function indent(src, pos) {
  const ts = tokens(src.slice(0, pos)), stack = [];
  ts.forEach((t, i) => { if (t.kind === 'open') stack.push(i); if (t.kind === 'close') stack.pop(); });
  if (!stack.length) return 0;
  const i = stack.at(-1), col = at => at - (src.lastIndexOf('\n', at - 1) + 1), here = col(ts[i].at);
  const head = ts[i + 1], arg = ts[i + 3];
  if (ts[i].text === '[' || head?.kind !== 'atom') return here + 1;
  if (BODY.has(head.text)) return here + 2;
  return arg && arg.kind !== 'comment' && !ts[i + 2].text.includes('\n') ? col(arg.at) : here + 1;
}
