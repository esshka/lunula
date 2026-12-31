// Reads docs/TUTORIAL.md. It knows only the Markdown that the tutorial uses.
//   ```lisp         a program         ```lisp test / verify   the same, for `lunula test` / `lunula verify`
//   ```text         what it prints    ```lisp start / answer  the start and the answer of the task
const escape = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const inline = s => s.split(/(`[^`]+`)/).map(p => p[0] === '`' && p.length > 1 ? `<code>${escape(p.slice(1, -1))}</code>`
  : escape(p).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/\[(.+?)\]\((.+?)\)/g, '<a href="$2">$1</a>')).join('');

// Returns [{ id, title, blocks, task }]. A block is { html } or { code, how, out }, a task { start, answer, out }.
export function lessons(md) {
  return md.split(/^## /m).slice(1).map(part => {
    const [title, ...rest] = part.split('\n'), blocks = [], task = {};
    let para = [], fence = null;
    const end = () => {
      if (!para.length) return;
      const list = para[0].startsWith('- ');
      blocks.push({ html: list ? `<ul>${para.join('\n').slice(2).split('\n- ').map(x => `<li>${inline(x)}</li>`).join('')}</ul>` : `<p>${inline(para.join('\n'))}</p>` });
      para = [];
    };
    for (const line of rest) {
      const mark = line.match(/^```(.*)$/);
      if (fence && mark) {
        const code = fence.lines.join('\n'), [lang, how = 'run'] = fence.info.split(' ');
        if (how === 'start' || how === 'answer') task[how] = code;
        else if (lang === 'lisp') blocks.push({ code, how });
        else if (lang === 'text' && task.answer) task.out = code;
        else if (lang === 'text') blocks.at(-1).out = code;
        else blocks.push({ html: `<pre>${escape(code)}</pre>` });
        fence = null;
      } else if (fence) fence.lines.push(line);
      else if (mark) { end(); fence = { info: mark[1], lines: [] }; }
      else if (!line || line.startsWith('<')) end();
      else para.push(line);
    }
    end();
    return { id: title.toLowerCase().replace(/[^a-z0-9]+/g, '-'), title, blocks, task: task.start === undefined ? null : task };
  });
}
