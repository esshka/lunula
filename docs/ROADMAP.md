# Roadmap

What comes next, and why. The order is a plan, not a promise. There are no dates.
Each item has a test for "done", so that nobody has to guess.

## 0.1 — first public release

The language is complete and tested. The open steps are in
[RELEASING.md](RELEASING.md#before-the-first-public-release).

## 0.2 — no LLVM on ARM64, effects, memory that comes back

Released. The [changelog](../CHANGELOG.md) has the list, and 0.9 and 0.10 below have the open parts of the first two.

## 0.3 — easy to start, weak references

Released. The tutorial runs in a browser. The [changelog](../CHANGELOG.md) has the list. Colors for editors moved to 0.6.

## 0.4 — no hidden errors

Released. Tests are counted, an ignored `Result` is an error, and each native build checks its releases. The [changelog](../CHANGELOG.md) has the list.
The stronger prover moved to 0.5.

## 0.5 — a stronger prover, and a new name

Released. The prover follows struct fields and functions of any size, a failed proof says what is missing, and `lunula fmt` formats the
source. The [changelog](../CHANGELOG.md) has the list. The tools for editors moved to 0.6.

## 0.6 — tools, and a larger library

Released. Editors show errors and types with `lunula lsp`, `std/net` can be a server, programs start without a shell, and `defer`, `derive` and
`--checked-arith` are there. The [changelog](../CHANGELOG.md) has the list. What was still open moved to 0.9.

## 0.7 — stricter capabilities

Released. Five ways around `:with` are closed, and `=` compares structs. The [changelog](../CHANGELOG.md) has the list.

## 0.8 — safe input

Released. Lines come in blocks, prepared keys do not make a `Map` slow, `lunula check` says `ok` only for what it read, and the prover follows `a[i + c]`.
The [changelog](../CHANGELOG.md) has the list.

## 0.9 — no LLVM

`lunula build` makes a native program with no other tool: no `clang`, `as`, `ld` or `codesign`.
This works on ARM64 for macOS and Linux and on x86-64 for Linux and Windows. [Architecture](ARCHITECTURE.md) has the parts.

**Rules**

1. The front end ends at MIR, our middle form. A code generator reads only MIR, so LLVM is one of several, and it can go away.
   On macOS and Linux, `LUNULA_BACKEND` selects a generator for host builds. Windows uses our own generator.
2. If our own generator cannot translate something, that is an error. It never uses LLVM without a message.
3. The repository gets no binary. The first build from source still goes through `boot/seed.py` and a C compiler, so that each byte
   comes from text that a person can read. Release archives have a ready `bin/lunula`, so users need no C compiler.
4. Programs call the system C library through dynamic linking. On Linux our own generator may instead use direct system calls
   for a program that calculates and prints, if it supplies every runtime function the program needs. Calls to user `extern`
   functions, sockets and other unsupported operations keep dynamic linking. macOS always uses the system library.

| # | Step | State |
|---|---|---|
| 1 | MIR: basic blocks of simple typed instructions, with a checker | done; LLVM IR comes from it too |
| 2 | An encoder for ARM64 instructions | done; `tests/arm64.txt` has the bytes from `clang` |
| 3 | Mach-O files with an ad hoc signature | done |
| 4 | The full language on macOS | done; all test groups pass, and the compiler builds itself byte for byte |
| 5 | Shared libraries for `lunula watch` | done; an edit is live after 0.2 s |
| 6 | Registers and optimizations | done; [Architecture](ARCHITECTURE.md#the-optimizer) lists the passes |
| 7 | Default for all native builds on ARM64, and test groups that compare both generators on random programs | done |
| 8 | Linux: ELF files | done for ARM64 and x86-64 |
| 9 | More speed, measured with `make bench-rust` | the original 13 programs beat their Rust twins on Apple silicon. Of the four new library programs, JSON takes longer |
| 10 | Remove LLVM: `llvm.lun`, `--emit-ir`, `emit-llvm`, `CC` | open: the word `clang` is only in `boot/` and `tests/`, and the README lists no tool that a user needs |

**Next for speed:** no count for a value that is stored and then still used in the same function, values that live in two registers
instead of on the stack, structs inside a `Vec` (see the open questions), and the fast loops of `vloop.lun` for counters with a step
other than 1.

**What needs a substitute before step 10**

- `tests/asan.sh` changes the LLVM IR to find memory errors. In its place: a debug allocator that finds a double free and a read after a
  free. It must find both in test programs that have these bugs.
- `--arch native`: use the instructions of this CPU, or remove the option.
- `wasm.lun` reads the typed AST. From MIR, it needs its blocks and loops back, but then checks and drops exist in one place only.

The Windows x86-64 target uses the same instruction generator as Linux x86-64 and writes PE executables and DLLs.

**Moved from 0.6**

| Item | Done when |
|---|---|
| Highlighting for editors | VS Code, Vim and Emacs show `.lun` files in color, with the words of `web/syntax.js` |
| Debugger information | `lldb` stops at a line of a `.lun` file and shows integer locals |
| Packages | a program can use a library from a git address with a fixed version |
| HTTPS | `std/net` reaches an `https://` address; choose first: system library or own code |
| Separate compilation | a small edit in a large program does not compile everything again |

## 0.10 — effects

`defeffect`, `handle` and `resume` work on all native targets. The continuation runs at most one time.
What is still open:

| Item | Done when |
|---|---|
| wasm32 | the programs in `tests/effects.lun` print the same as native. wasm cannot change its stack, so a pass over MIR must cut functions into steps |
| Values of stopped code | code that nobody continues frees what it owns and runs each `drop`; today only its stack is freed |
| Type parameters | `(defeffect (Gen T) (yield [x T]))` works, with a handler for each `T` |
| A fast path | a handler that only answers makes no stack switch, and costs not more than 2 times a call of a closure |
| `std/async` | timers and sockets as effects, in a program with 10,000 tasks |

## 0.11 — a small core

The syntax that the compiler knows becomes as small as in Clojure. All other forms are macros in `std/`, so a person can read
them and write new ones.

| Item | Done when |
|---|---|
| Move forms to macros | `and`, `or`, `for`, `loop`, `assert`, `str`, `print...` and `match` on plain values are in `std/core.lun`, with the same errors and the same speed |
| A list of the core | `docs/LANGUAGE.md` names each form of the compiler, and a test fails if there is one more |
| Better macros | an error in expanded code points at the macro call and at the form inside it |

## 1.0 — stable

- The language rules have no breaking change in two minor releases in a row.
- `docs/LANGUAGE.md` is exact enough to write a second compiler.
- The fuzzer runs one million programs with no wrong proof.
- At least one program that is not in this repository uses Lunula every day.

## Open questions

These need a decision before they get a place above:

- **Threads.** Capabilities and ownership can make them safe, but the output buffer, `var` globals and the wasm allocator are
  single-threaded now.
- **Windows.** The language server still uses POSIX processes. File descriptors in `os/poll` need Windows support alongside sockets.
- **SIMD.** SHA-256, CRC-32C, Base64 encoding and JSON string scans use CPU instructions where available. Measure Base64 decoding and the map before adding more.
- **Value structs.** A `Vec` of structs holds addresses, so a loop over it reads memory twice. With the structs inside the `Vec`,
  the Rust twin of `bench/nbody.lun` takes 136 ms, not 387 ms, and a drop of the `Vec` frees them too. But a value is copied
  when it is assigned, so the language gets two kinds of struct. Decide together with the rules in [Memory](LANGUAGE.md#memory).

## Not planned

- A garbage collector for compiled code. `std/lisp` has one for dynamic code.
- Implicit conversions between types.
- A GUI library in `std/`. The browser is the UI: see `std/ui`.
