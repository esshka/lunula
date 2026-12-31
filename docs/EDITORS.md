# Lunula in your editor

`lunula lsp` is a language server: a program that an editor starts, and that answers over stdin and stdout with the
[Language Server Protocol](https://microsoft.github.io/language-server-protocol/). It needs nothing except the folder with `bin/` and `std/`.

| In the editor | What you get |
|---|---|
| Errors | the errors of the checker and the prover, after each change, also if the file is not saved |
| Go to definition | functions, types, variants, macros, modules, globals, locals, parameters, fields, methods, and the file of an `include` |
| Hover | the type of a name, or the head of its definition with `:requires` and `:ensures` |
| Symbols of a file | its definitions, and the methods in each `impl` |
| Completion | `module/` lists the names of a module; a plain name completes to your names, the core of the library, and modules |

First put `lunula` in your `PATH`, as the [README](../README.md#quick-start) shows, or write its full path in the settings below.

## Neovim

Version 0.10 or later has a client. Put this into `init.lua`:

```lua
vim.filetype.add({ extension = { lun = 'lunula' } })
vim.api.nvim_create_autocmd('FileType', {
  pattern = 'lunula',
  callback = function(args)
    vim.lsp.start({ name = 'lunula', cmd = { 'lunula', 'lsp' }, root_dir = vim.fs.dirname(vim.api.nvim_buf_get_name(args.buf)) })
  end,
})
```

`Ctrl-]` goes to the definition, `K` shows the type, `Ctrl-X Ctrl-O` in insert mode completes a name, and
`:lua vim.lsp.buf.document_symbol()` lists the names of the file. `:checkhealth vim.lsp` tells if the server runs.

## VS Code

VS Code starts a language server only from an extension. This one is two files. Make a folder `lunula-vscode` with `package.json`:

```json
{
  "name": "lunula",
  "publisher": "local",
  "version": "0.0.1",
  "engines": { "vscode": "^1.82.0" },
  "main": "extension.js",
  "contributes": { "languages": [{ "id": "lunula", "extensions": [".lun"], "aliases": ["Lunula"] }] },
  "dependencies": { "vscode-languageclient": "^9.0.1" }
}
```

and `extension.js`:

```js
const { LanguageClient } = require('vscode-languageclient/node');
let client;
exports.activate = () => {
  const server = { command: 'lunula', args: ['lsp'] };       // or the full path of bin/lunula
  client = new LanguageClient('lunula', 'Lunula', server, { documentSelector: [{ language: 'lunula' }] });
  return client.start();
};
exports.deactivate = () => client && client.stop();
```

Then, in this folder (needs `node`):

```sh
npm install
npx @vscode/vsce package --allow-missing-repository --skip-license
code --install-extension lunula-0.0.1.vsix
```

If VS Code starts from the Dock or a menu, it can have a different `PATH`: use the full path of `bin/lunula` then.

## Other editors

Start `lunula lsp` for files that end with `.lun`. The server wants the full text after each change, and counts columns in UTF-16 units, as
the protocol says.

## Good to know

- A file that another one brings in with `include` is checked as a part of that program. The server looks for it in the same folder and in the
  folder above.
- The text in the editor counts for each open file, and the file on the disk for all others.
- An error inside the library, for example from a type that a generic function cannot take, is shown at the first line of your program.
- In a generic function that nobody calls, the types of locals are not known, because the compiler checks it once for each use.
- Each answer comes from a new run of the compiler. That takes about 10 ms for a program of some hundred lines, and 0.8 s for the errors of the
  compiler itself, with 16,000 lines.
