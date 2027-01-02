# Architecture

How the compiler works, and where to change it.

## From source to binary

`front` in `compiler/main.lun` runs these passes in this order. Each pass reads and changes the same global
tables: `g-defs` (declarations), `g-tys` (types), `g-fns` (functions), `g-globals`.

| Step | File | Job |
|---|---|---|
| 1 | `reader.lun` | text to S-expressions, each with file, line and column; error output |
| 2 | `macro.lun` | the compile-time Lisp that runs macros |
| 3 | `types.lun` | the tables above, and the typed AST (`Node`, `N-...`) |
| 3 | `spot.lun` | only for `lunula lsp`: texts that are not saved, and what the name under the cursor means |
| 4 | `source.lun` | the text of a file of the program, from the editor or the disk; why it cannot be read |
| 4 | `modules.lun` | load modules, declare names, resolve names |
| 5 | `instance.lun` | types and functions for each set of type arguments; scopes |
| 6 | `check.lun`, `forms.lun` | type-check names, calls, methods and built-in forms, including the internal CPU operations, to produce the typed AST |
| 7 | `program.lun` | the driver of steps 4 to 6 |
| 8 | `own.lun` | use after `take`; which names can reach the same value |
| 8 | `holds.lun`, `keep.lun` | what is inside each type; who owns each value, and where it is released: see [Memory](#memory) |
| 9 | `caps.lun` | what each function can reach; the order of global initializers |
| 10 | `oct.lun`, `verify.lun`, `contracts.lun` | the octagon domain; the prover that runs functions over it; calls and their contracts |
| 10 | `overflow.lun` | `--checked-arith`: which operations have a check, and the proof that a result fits; the largest length of a container |
| 10 | `places.lun`, `packs.lun`, `explain.lun` | the fields that the prover can follow, and who changes them; which variables each run gets; the text of a failed proof |
| 10 | `output.lun` | after the last check: is the output of the command a file that the compiler read? |
| 11 | `mir.lun` | MIR: functions of basic blocks with simple typed instructions; its checker and printer |
| 12 | `lower.lun`, `lower-program.lun` | typed AST to MIR: expressions and checks; whole programs and hot builds |
| 12 | `libraries.lun` | `extern` with `:from`: the lookup at the first call, and the list for `lunula audit` |
| 12 | `callbacks.lun` | `raw/callback`: a small function with the rules of C that calls a function of the program |
| 12 | `trace.lun` | the place of each call in the source, for the calls that a program shows when it stops |
| 12 | `checked.lun` | the code of an overflow check, in MIR and in wasm |
| 12 | `release.lun` | the code that counts owners and releases values |
| 12 | `owncheck.lun` | a second look at the releases: see [Memory](#memory) |
| 13 | `opt.lun` and the files in [The optimizer](#the-optimizer) | faster MIR |
| 14 | `regs.lun` | a register or a stack slot for each value |
| 14 | `cpu.lun` | binds internal CPU calls to local symbols and emits only the native helpers the program calls |
| 14 | `arm64-cpu.lun` | emits ARM64 SHA-256, CRC-32C and NEON helpers for Base64 encoding and JSON string scans |
| 14 | `x64-cpu.lun` | emits the x86-64 CPUID probe and helpers for SHA-256, CRC-32C, Base64 encoding and JSON string scans |
| 14 | `arm64.lun`, `arm64-gen.lun`, `arm64-vec.lun` | ARM64 instructions; MIR to these instructions |
| 14 | `x64.lun`, `x64-abi.lun`, `x64-gen.lun`, `x64-vec.lun` | [x86-64 instructions, calls and relocations](X64.md) |
| 15 | `macho.lun`, `elf.lun`, `standalone.lun`, `arm64-linux.lun`, `x64-linux.lun`, `sha256.lun` | program files and shared libraries for macOS and Linux, and the signature |
| 15 | `pe.lun`, `windows.lun` | Windows executables, hot DLLs and native driver commands |
| 13 | `llvm.lun` | or LLVM IR from MIR, for `clang` |
| 11 | `wasm.lun`, `wasm-release.lun` | or a WebAssembly module, with no other tool |

`fmt.lun` is not a step: it is all of `lunula fmt`, from text to text. The reader drops comments, so it has a scanner of its own.

Macros expand during step 6, when the checker finds one. Generic functions are checked again for each set of types.
Output starts at `main` and follows calls, so unused code costs nothing.

**MIR is the border.** The passes before it know no target. The code generators after it know no Lunula: they read MIR and
symbols, never the typed AST. So LLVM is one of the generators, and a new processor needs no change in the front end.
`wasm.lun` is older and still reads the typed AST. `lunula build --emit-mir f.lun` shows the MIR of a program, and
`--emit-mir-opt` the same after the optimizer.

`LUNULA_BACKEND` is `own` or `llvm`. The default is `own` on macOS and Linux ARM64 and on Linux and Windows x86-64.
Only the built-in generator supports Windows and cross-compilation.

## Memory

Each expression *gives* its value, *lends* it, or has a constant that nobody releases. A field, an element, a global and a local that
must keep a value need a given one. `keep.lun` looks at the whole program and repeats until nothing changes:

- **Parameters.** A function gets a parameter to own if it stores it. Otherwise it only borrows, and the caller releases.
- **Moves.** The last use of a local gives its value away. If the local is used again, that place counts one more owner (`F-KEEP`).
- **Borrowed locals** cost nothing while their owner surely lives. `roots` are the locals that a borrowed value depends on, and
  `kills` are the types that a called function can release. If the owner can go away first, the local gets a reference of its own.
- **Counts.** Only a struct type with an `F-KEEP` somewhere has a count, one word at its end. Strings, enums and closures keep it in
  the unused half of their first number. The count of constant data is 0, and it never changes.

- **`defer`** is a macro: a hidden local whose `drop` calls a closure. The compiler knows its type (`is-defer`). A local that the closure uses is
  used at the end of the scope: `own.lun` refuses `take`, and `keep.lun` does not move it (`later`). No program can name this type: its
  release needs no capability, because what the closure does counts where the `defer` is.
- **Weak references.** `weak` is code in `std/core.lun`. Only two things are in the compiler: `raw/side`, the address of one more word
  that each value of such a type has, and the release, which writes 0 into the `Weak` that this word leads to.

If the analysis is not sure, it counts. So a mistake in its precision costs time, but a missing event costs a dangling pointer: each new
node that can store or release a value needs a case in `kw-kind`. Functions that are called through an address, and all functions of a hot
build, follow fixed rules: they borrow their parameters and give their result.

**The check.** `owncheck.lun` reads the MIR of each native build and stops it if a value is released two times or used after its release, also
if it is an address inside a container that changed. It knows nothing of `keep.lun`: it follows registers and counts the references that a
function adds and gives back. It is a net and not a proof. It says nothing about unknown code, about functions with more than `OC-LIMIT` registers
times blocks, and about wasm. `tests/owncheck.lun` puts errors into MIR to see that it finds them. A false report is a bug of the check: it stops a good program.

`own.lun` answers another question, for the verifier only: can another name change the length of this container?

## The optimizer

Only our own generator uses it. `opt.lun` runs the passes in two parts: first each function alone, called functions before their
callers, so that small ones can be copied; then the functions that are left, with everything about loops.

MIR has two forms. In *plain code* a register can be set in many places, so a pass can copy and connect blocks freely. In *SSA form* each
register has one definition, and a phi selects a value where paths meet: good for analysis. `ssa.lun` changes the form in both
directions. A pass that changes loops makes a plan in SSA form, then changes plain code.

| File | Job |
|---|---|
| `flow.lun`, `ssa.lun` | order of blocks, dominators, loops, rare paths; SSA form and back |
| `inline.lun`, `recur.lun` | copies of functions in place of calls; recursion to loops |
| `gvn.lun`, `fold.lun`, `memory.lun` | one calculation instead of two equal ones, known results, what memory holds, dead code |
| `hoist.lun`, `promote.lun` | work moves out of loops; a field that a loop writes lives in a register |
| `combine.lun` | two calculations in one instruction, short branches to selections |
| `ranges.lun` | several tests of one integer against numbers, such as `(and (>= c 65) (<= c 90))`, become one test without a branch |
| `loops.lun` | the test goes to the end; short loops become straight code; a loop with a test on its counter becomes two |
| `vops.lun`, `vector.lun`, `vloop.lun` | loops that do several trips at once |
| `jam.lun`, `lockstep.lun` | nested loops: several rows at once; several points at once that stop at different trips |
| `scan.lun` | searches that test four elements without a branch, with an index check or a limit that proved it |
| `slp.lun` | pairs of `f64` in one register |
| `heap.lun` | small blocks from the allocator in `std/core/heap.lun`, not from `malloc` |

**Rules.** The result is the same bit for bit: no pass changes the order of `f64` operations. A fast loop never replaces the old one: it
comes in front of it, behind a test that no index leaves its array and that no arrays overlap. So a program that stops with an error
does it at the same place, with the same message. If a pass is not sure, it changes nothing. A pass can read a field or the tag of an enum on a path
that did not read it only if `is-good` in `memory.lun` accepts the read. What is inside an enum is read only after the test of its tag.

## The calls after an error

`fail-exit` in `std/core.lun` calls `trace` in `std/core/trace.lun`. It follows the frames through x29 and looks for each address in a table that
`trace.lun` made: from the address behind a call to its function, file and line. Nothing reads this table before an error. The rules that keep it right:

- `gen` keeps the position of the expression in `m-pos`, and each call in MIR gets it as its place, in `w`. No pass of the optimizer looks at it.
- If a pass copies a function in place of a call, the place of each copied call leads to the place of the replaced one (`place-in`).
- Each function that calls has a frame with x29 and x30. If its calls never return, only these calls make one, so the normal path costs nothing.
- An address outside the code of the program ends the list, because there x29 can be anything. The first function of a fiber returns to 1, and its
  x29 leads to the stack of the handler.

## Effects

The compiler has five small parts for effects, and [`std/effect.lun`](../std/effect.lun) has the rest: macros and a library.

| Part | Where | Job |
|---|---|---|
| `raw/switch` | `M-SWITCH` in each native generator | save the stack pointer, continue on a different stack |
| `defcap`, `:gives` | `caps.lun` | an operation is a capability; a handler gives it; `main` must not need one |
| `:runs [f]` | `caps.lun` | a function runs its argument `f` and does not say so; if `f` is not made in the same place, this is an indirect call |
| closures without types | `check-generic` in `check.lun` | the macro `handle` does not know the types of an operation |
| `become` for function values | `forms.lun`, `lower.lun` | a loop of operations needs no stack |

A `handle` runs its body on a stack of its own. A continuation is a fiber number with the number of its uses, so an old
one is found and refused. For the prover and the analysis of owners, an operation is a call of unknown code.

## Types for macros

A macro sees only the code that it gets. `(fields T)` is the one question that it can ask the compiler: `ct-fields` in `instance.lun`.
[`std/derive.lun`](../std/derive.lun) is built on it.

- A name in the answer keeps its definition (`n` in its `Sexp`, see `resolve`), so it means the same in each module.
- Top-level macros run while the file is read, so they see only the types above them. A macro in a body runs when all types are known, and
  one time for each set of type arguments. So `derive` writes methods with a macro as the body.

## Bootstrap

```
compiler/*.lun --seed.py--> C --any C compiler--> stage 0
compiler/*.lun --stage 0--> stage 1 = bin/lunula
compiler/*.lun --stage 1--> stage 2, must be equal to stage 1 byte for byte
```

This is on macOS ARM64 and Linux ARM64 and x86-64. On other Unix hosts, stages 1 and 2 are LLVM IR, and `clang` makes `bin/lunula` from the first.
For Windows, `tests/windows.py cross` runs on macOS. The Windows job uses that PE compiler to rebuild itself,
the watch runner and the first example. It compares all three files byte for byte with the cross-build.

If the last step says that the stages differ, the output depends on something that is not the source,
or stage 0 and stage 1 compile the same code in different ways.

## What the tests prove

`tests/all.sh` runs these groups:

| Group | Checks |
|---|---|
| `examples` | the examples run; the benchmarks compile; a build through LLVM leaves the files of the user alone |
| `fmt` | all files of the repository are formatted and keep their tokens; random spaces come back; a file with errors does not change |
| `runner` | `lunula test` with folders and failures; a build never writes over a file that it reads; each option, file and folder on the command line counts, or there is an error |
| `calls` | the calls that a program shows when it stops: closures, handlers, tests, hot builds, deep recursion |
| `errors` | each code has a section in `ERRORS.md`, and the programs there do what the page says |
| `standalone` | Linux ELF headers, startup, output, system calls and automatic dynamic linking |
| `pe` | Windows executables and hot DLLs, including imports, exports, relocations and reproducibility |
| `wasm` | native and wasm print the same; exports work |
| `web` | the compiler as wasm makes the same bytes as the native one; its console; each program of the tutorial, here and natively |
| `asan` | no memory error under AddressSanitizer |
| `memory` | when values go away; no leak in the examples; random programs that store, share and drop values |
| `defer` | every way out of a scope with each backend and as wasm; programs with `defer` that must not compile |
| `lisp` | `std/lisp`, each case also with a collection before every step |
| `url` | `std/url`: the examples of RFC 3986, bad URLs, random URLs; natively and as wasm |
| `json` | which key `std/json` finds: quotes, escapes, cut documents, random documents; natively and as wasm |
| `octagon` | the fast closure against the textbook algorithm and known solutions |
| `soundness` | programs that must be refused, must stop, or must print an exact result |
| `effects` | generators, early exit, state, tasks and nested handlers, with both native backends |
| `derive` | what `std/derive` writes, with each target; what it must refuse; `fields` in macros |
| `arm64`, `x64` | each instruction form against a table that `clang` made |
| `backends` | random programs print the same from our own backend, from LLVM, and with calls replaced by effects |
| `loops` | a program for each pass of the optimizer; counters that go past the end of `i64`; reads that only happen after a test; tests of one value that become one test; random loops, and random objects with several names, that must do the same as with LLVM; what a message or a handler sees after a loop that stops |
| `overflow` | `--checked-arith`: fixed programs, `std/` with the option, and random programs from our own backend, LLVM and wasm against exact integers |
| `net` | `std/net`: a client, a server, and a client and a server in Lunula that talk to each other |
| `os` | folders, programs, `os/poll`, and the terminal in a pty; the capability of each function, and its error on wasm32; readers of lines on files, pipes, a terminal and sockets, and each way around their capability |
| `libraries` | calls into a shared library, what happens without it, and calls from C to the program, with both native backends and in a hot build |
| `crypto` | known vectors, observed CPU dispatch and portable results compared across native backends and wasm |
| `compress` | `std/compress` against zlib of Python and `gzip`, in both directions; hand-made, cut, changed and random streams; natively and as wasm |
| `regex` | `std/regex` against a small matcher that goes back, `re` of Python and RegExp of node; bad patterns; the time for longer texts; natively and as wasm |
| `keys` | chosen keys do not make a `Map` slow; each run has a different secret, and the output of programs and of the compiler does not depend on it |
| `hot` | edits to a running program |
| `lsp` | a small editor talks with `lunula lsp`: errors, definitions, types, names, and messages and programs that are broken |
| `fuzz` | random programs with `--paranoid`: a check that was "proved" must never fire |

## The tutorial in a browser

`make web` puts a page into `build/web`. It needs no server program, only a place for files.

| File | Purpose |
|---|---|
| `tools/web.lun` | the compiler as a wasm module: the front end, `wasm.lun`, and the text of `std/`. The native backends are not in it |
| `web/lunula.js` | gives a module its files and its output; compiles, runs, and does one step of the console. It also works in node |
| `web/worker.js` | calls it away from the page, so that a program without an end can be stopped |
| `web/syntax.js` | tokens, colors, indentation |
| `web/lesson.js`, `web/learn.js` | read `docs/TUTORIAL.md`, and show it with an editor and the console |
| `web/host.js` | does the commands of `std/ui` on a page, also for your own programs |

The compiler keeps its state in globals, so each compilation gets a new instance of the module. That takes some milliseconds.

## The editor server

`lunula lsp` starts `bin/lunula-lsp`, which is `tools/lsp.lun` with the compiler as a module. [EDITORS.md](EDITORS.md) is the page for users.

| File | Purpose |
|---|---|
| `tools/lsp.lun` | the protocol, the open files, which programs to check, and the errors |
| `tools/lsp/names.lun` | hover, definition, symbols and completion |
| `tools/lsp/text.lun` | lines and columns in UTF-16 units, and URIs |
| `compiler/spot.lun` | the two questions to the checker that it needs |

The compiler keeps its state in globals and works once in a process. So the server never runs it: for each check and each question it makes a
child with `fork`, which has the texts of the editor in its memory and sends its answer through a pipe. A child that crashes gives an error
in the editor, and the server goes on. The errors are the lines that `lunula check` prints.

Most names need no help from the checker, because `resolve` finds them in the tables. Only it knows locals and the types in front of a `.`,
so it reports those: `see-local` and `see-member`.

## How to add something

**A lesson.** Write it in `docs/TUTORIAL.md`. The first lines of `web/lesson.js` list the kinds of code blocks. The `web` test runs all of them.

**A library function.** Write it in the file of its module in `std/`. Add `:performs [...]` if it touches the
outside world through `extern`. Test it in `tests/stdlib.lun`.

**A library module.** Create `std/name.lun`. It loads at the first use of `name/...`, with no registration.
Add the name to the lists in `docs/LANGUAGE.md` and `tools/lsp/names.lun`, and each file to the list in `tools/web.lun`. For a large module, put parts in `std/name/` and `include`
them, as `std/lisp.lun` does.

**A macro for everyone.** Add a `defmacro` to `std/core.lun`, and its name to the lists in `web/syntax.js`, which color and indent code. If it takes a body, also to `FM-BODY` in `fmt.lun`. First ask if a function is sufficient.

**A built-in form.** Only if a macro cannot do it.

1. `forms.lun`: add an `X-...` number, register the name in `check-init` and in `web/syntax.js`, and add a case in `check-special`.
2. If existing nodes can express the form, build them there. You are done.
3. If not, add an `N-...` number in `types.lun` and handle it in each of these:
   `gen` in `lower.lun`, `wgen` in `wasm.lun`, `ev` in `verify.lun`, `kw-kind` in `keep.lun`, and the walks in `own.lun`.
   If it touches memory or the outside world, also `node-eff` in `caps.lun`.
4. Test it in `tests/soundness.lun`: one program that works, and one for each error.

**A capability.** Add it to `cap-bit` and `cap-names` in `types.lun`, and use it with `:performs` in `std/`.

**A command.** Add it to `main` and `usage` in `main.lun`, and to the table in `README.md`.

**An error code.** Report it with `(err form "new_code" "message")`, and add a section to `docs/ERRORS.md` with a
program that gives it and a fix.

**A processor.** `arm64.lun` and `arm64-gen.lun` are the model: an encoder with a table in `tests/`, and a generator that reads MIR,
fills the register lists of `regs.lun`, and leaves words and relocations for `macho.lun` or `elf.lun`.

## How to debug

- `lunula expand f.lun` shows the code after macros.
- `lunula build --emit-mir f.lun` writes the MIR, and `--emit-ir` the LLVM IR. A build through LLVM has its `.ll` file
  in `TMPDIR` (or `/tmp`) and removes it. `LUNULA_KEEP=1` keeps it, and prints its path on stderr.
- A wrong result: build with `LUNULA_BACKEND=own` and with `llvm`. If only one is wrong, the error is after MIR.
- `LUNULA_CHECK=1` checks the MIR after each pass of the optimizer and names the first bad one.
- `python3 tests/backends.py 300 SEED`, `python3 tests/loops.py 300 SEED` and `python3 tests/names.py 300 SEED` compare both on random programs. `objdump -d` shows our functions with their names on macOS.
- `lunula build --paranoid f.lun` keeps the checks that the prover removed. If one fires, it prints `VERIFIER BUG`.
- `LUNULA_HEAP=check` builds a program with another allocator (`check-alloc` in `std/core/heap.lun`). The program stops at a second release or a
  write after a release, and at its end if a block is still in use. Released memory is filled with `0xDD` and never used again.
- "a value is released two times" from the compiler: look at `--emit-mir`, at the function and the block that it names. The check sees only native builds.
- `python3 tests/memory.py 200 SEED` looks for such errors with random programs. `LUNULA_COUNT=1` gives each value a count, as in a hot build.
- `tests/asan.sh f.lun` runs a program with AddressSanitizer, through LLVM. On Linux, `LEAKS=1` also reports leaks.
- `python3 tests/fuzz.py 200 SEED` repeats a fuzzing run.
- `LUNULA_HOME=dir` uses the `std/` in another folder.
