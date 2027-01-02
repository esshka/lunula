<h1 align="center">Lunula</h1>

<p align="center">
  <b>A compiled, statically typed Lisp.</b><br>
  No garbage collector. Contracts proved at compile time. Native and WebAssembly output.<br>
  The compiler is written in Lunula.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="https://esshka.github.io/lunula/tutorial.html">Tutorial</a> ·
  <a href="docs/LANGUAGE.md">Language</a> ·
  <a href="examples">Examples</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture</a> ·
  <a href="docs/ROADMAP.md">Roadmap</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

---

```lisp
(defn safe-div [a i64, b i64] -> i64
  :requires (> b 0)                    ; every caller must prove this
  (/ a b))                             ; so the binary has no zero check

(defn main []
  (def n (str/to-i64 (sys/arg 1)))
  (println (safe-div 100 n)))
```

`n` comes from outside and can be zero, so this does not compile:

```
bad.lun:7:12: error[octagon_contract_violation]: cannot prove `(> b 0)` required by `safe-div`
  |   (println (safe-div 100 n)))
  |            ^
  = known:   nothing about n
  = missing: (> n 0)
```

Test it once, and the proof goes through:

```lisp
  (when (> n 0) (println (safe-div 100 n)))
```

## Why Lunula

- **Checks that cost nothing.** A prover removes the bounds checks and zero checks that it can justify.
  The others stay and stop the program with a location. With `--strict`, an unproved check is a compile error.
- **Memory without a collector.** The compiler finds the owners of each value and releases it, with everything in it,
  when the last one goes away. A value with one owner needs no count.
- **Real macros.** A macro is a function from code to code. `lunula expand` shows the result.
- **Capabilities.** `:with [pure]` or `:with [fs/Read]` limits what a function can reach, also through
  everything that it calls.
- **Effects.** A function asks, and its caller answers, continues it later, or stops it. Generators, tasks and
  early exit are [library code](examples/effects.lun), not keywords.
- **No other tools.** Lunula writes native programs for ARM64 on macOS and Linux, and x86-64 on Linux and Windows.
  The compiler includes the assembler and linker. It also writes standalone `.wasm` files.
- **Fast programs.** On an M1 Max, 16 of the 17 [benchmarks](bench) took less CPU time than their Rust twins.
  In the four library benchmarks, Lunula uses CPU extensions when available and the Rust twins use portable code. See [Speed](#speed).
- **Hot reload.** `lunula watch` puts new code into the running program on each save. State survives.
- **Small and readable.** The compiler is less than 18,000 lines of Lunula, with the code generators. It builds from source in some
  seconds, with no binary to trust.

## Quick start

You need a C compiler, `python3`, and `make`. These tools bootstrap the compiler on macOS and Linux.
The tests also need `clang`, and `node` 20 or later.
CI tests macOS on Apple silicon, Linux on ARM64 and x86-64, and Windows on x86-64.

```sh
make                                 # builds bin/lunula, bin/lisp, bin/lunula-hot and bin/lunula-lsp
bin/lunula run examples/hello.lun
bin/lunula repl
```

To use `lunula` from any folder, link it into a folder of your `PATH`:

```sh
sudo ln -s "$PWD/bin/lunula" /usr/local/bin/lunula
```

For Windows x86-64, extract the release zip and keep `bin` and `std` together.
Run `.\bin\lunula.exe run examples\hello.lun` in PowerShell. To build a Windows executable
from macOS or Linux, use `bin/lunula build --target windows-x86_64 examples/hello.lun`.
See [Windows support](docs/LANGUAGE.md#windows-x86-64).

## Learn it in your browser

Open **[esshka.github.io/lunula](https://esshka.github.io/lunula/)**. Its [tutorial](https://esshka.github.io/lunula/tutorial.html) has an editor
and a console. The compiler runs in the page, as 540 KB of WebAssembly that it made itself, so there is no server behind it. To have the
same pages on your computer:

```sh
make web
python3 -m http.server -d build/web 8000      # then open http://localhost:8000
```

## Commands

| Command | Result |
|---|---|
| `lunula run f.lun [args]` | compile and run |
| `lunula watch f.lun [args]` | run, and swap in new code on save without a restart |
| `lunula build f.lun [-o out]` | native binary; `--strict`, `--checked-arith`, `--paranoid`, `--dev`, `--arch native`, `--emit-ir`, `--emit-mir` |
| `lunula build --target wasm32 f.lun` | standalone `.wasm` |
| `lunula test f.lun folder` | run the `(deftest ...)` blocks of files and folders |
| `lunula fmt f.lun folder` | format the source; `--check` only names the files that differ |
| `lunula check f.lun` | errors only |
| `lunula verify f.lun` | errors and proof counts |
| `lunula audit f.lun` | declared and real capabilities of each function, and the shared libraries |
| `lunula expand f.lun` | the code after macros |
| `lunula repl` | interactive session, compiles each line |
| `lunula lsp` | errors, types, definitions and completion in [your editor](docs/EDITORS.md) |
| `lisp`, `lisp --watch f.scm` | REPL and hot reload for the embedded [dynamic Lisp](docs/LISP.md) |

## Learn by example

| Example | Shows |
|---|---|
| [`hello`](examples/hello.lun) | a first tour: macros, maps, closures |
| [`inventory`](examples/inventory.lun) | enums, `match`, generics, `Option`, `Result`, JSON |
| [`contracts`](examples/contracts.lun), [`strict`](examples/strict.lun) | `:requires`, `:ensures`, and a program with no runtime checks |
| [`macros`](examples/macros.lun) | hygiene, and tables built at compile time |
| [`structs`](examples/structs.lun) | methods, destructors, inline tests |
| [`effects`](examples/effects.lun) | a generator, early exit, a false clock, tasks that take turns |
| [`tree`](examples/tree.lun), [`programs`](examples/programs.lun) | a folder and all that is in it; other programs, their input and output |
| [`server`](examples/server.lun) | a web server, and what a function may do with the network |
| [`vm`](examples/vm.lun) | a tiny machine: 50 million guaranteed tail calls in constant stack |
| [`hot`](examples/hot.lun) | hot reload |
| [`embed_lisp`](examples/embed_lisp.lun) | a compiled program with a dynamic Lisp inside it |
| [`counter`](examples/counter.lun), [`calendar`](examples/calendar.lun) | a browser app, and functions for JavaScript |

## How it works

```mermaid
flowchart LR
  src[".lun source"] --> read["read and<br>expand macros"]
  read --> check["check types,<br>make generic copies"]
  check --> own["find owners,<br>add frees"]
  own --> caps["check<br>capabilities"]
  caps --> prove["prove contracts,<br>remove checks"]
  prove --> mir["MIR, the<br>middle form"]
  mir --> gen["our ARM64 or x86-64 code,<br>Mach-O, ELF or PE"] --> bin["native binary"]
  mir --> llvm["LLVM IR"] --> clang["clang"] --> bin
  prove --> wasm[".wasm"]
```

A Python script of about 300 lines translates the compiler to C one time. That first compiler compiles
the real compiler, and the result compiles itself again. The build fails if the two outputs differ by one byte.

| Folder | Contents |
|---|---|
| `compiler/` | reader, macros, type checker, ownership, verifier, MIR, and the code generators |
| `std/` | the library, all in Lunula; `core.lun` is always loaded, the rest on first use |
| `boot/` | the build from source |
| `tools/` | `bin/lisp`, `bin/lunula-hot`, the runner behind `lunula watch`, `bin/lunula-lsp`, the server behind `lunula lsp`, and the compiler for the browser |
| `examples/`, `tests/`, `bench/`, `web/` | programs, test groups, benchmarks, the tutorial for the browser |

## Speed

`make bench-rust` compares each program in `bench/` with a Rust program that does the same work and prints the same text.
CPU time on an Apple M1 Max, one core, `rustc 1.101 -Copt-level=3`:

| Program | Work | Lunula | Rust | Lunula / Rust |
|---|---|---|---|---|
| `base64` | encode and decode 65,537 bytes 256 times | 12 ms | 16 ms | 0.75 |
| `closures` | `map`, `filter` and `fold` with closures | 72 ms | 77 ms | 0.94 |
| `crc32c` | checksum 65,537 bytes 1,024 times | 10 ms | 81 ms | 0.13 |
| `fib` | recursive calls | 240 ms | 326 ms | 0.74 |
| `hashmap` | count 5M numbers in a map | 133 ms | 173 ms | 0.77 |
| `json` | validate and index 1,024 objects 256 times | 55 ms | 23 ms | 2.34 |
| `letters` | find letters and words in a text of 4M bytes, 20 times | 202 ms | 266 ms | 0.76 |
| `mandelbrot` | `f64` in a loop that ends early | 18 ms | 64 ms | 0.28 |
| `matmul` | multiply two matrices of 400 x 400 | 11 ms | 13 ms | 0.84 |
| `nbody` | structs of `f64` | 137 ms | 141 ms | 0.97 |
| `quicksort` | sort 5M numbers with hand-written code | 279 ms | 374 ms | 0.74 |
| `sha256` | digest 65,537 bytes 128 times | 6 ms | 42 ms | 0.15 |
| `sieve` | primes up to 50M | 126 ms | 184 ms | 0.68 |
| `strings` | make and free 3M short strings | 85 ms | 256 ms | 0.33 |
| `tailcall` | 50M steps with `become` | 4 ms | 9 ms | 0.39 |
| `trees` | build, count and release binary trees | 68 ms | 95 ms | 0.71 |
| `words` | cut a text into 1M words and count them | 45 ms | 56 ms | 0.82 |

The four library rows use the best CPU time of seven runs, with ratios calculated before rounding.
The Rust twins implement the portable algorithms without crates. Lunula uses the [instructions available on the CPU](docs/LANGUAGE.md#cpu).
With `LUNULA_PORTABLE=1`, SHA-256 took 62 ms, CRC-32C 52 ms, Base64 18 ms and JSON 75 ms.
The vector string scan saves 20 ms on this JSON input. Rust still parses it faster.
Repeat these measurements with `python3 bench/compare.py 7 sha256 crc32c base64 json` and again with `LUNULA_PORTABLE=1`.

Other gains come from loops that do several trips at once, searches with fewer branches and the allocator for small blocks.
`closures` and `nbody` are almost equal. The default map of Rust also protects against keys that an attacker selects, and so does ours.
These programs are small, and a large program can give a different result.

## Status

Lunula is at version 0.8. The language can still change. Know these limits before you use it:

- Values that own each other in a circle are never released, as with `Rc` in Rust. Use a `weak` reference for the way back.
- Programs are single-threaded.
- `std/net` has plain TCP and no TLS.
- There is no debugger information and no package manager.
- Linux programs that call the C library need the glibc dynamic loader.
  [Standalone executables](docs/LANGUAGE.md#linux-executables) run in an empty container.
- The Windows archive includes the compiler and watch runner. The language server still needs POSIX.

The [roadmap](docs/ROADMAP.md) shows what comes next.

## Development

```sh
make test                            # every test group, in parallel
tests/all.sh soundness wasm          # only these groups
make fuzz N=10000                    # look for wrong proofs with random programs
make bench                           # time the benchmarks
make bench-rust                      # compare them with Rust (needs rustc)
```

| Document | Contents |
|---|---|
| [Language](docs/LANGUAGE.md) | the full language |
| [Editors](docs/EDITORS.md) | how to connect Neovim, VS Code and others |
| [Error codes](docs/ERRORS.md) | what each error means, and how to fix it |
| [Dynamic Lisp](docs/LISP.md) | `std/lisp`, for scripts and live code |
| [Architecture](docs/ARCHITECTURE.md) | how the compiler works, and how to extend it |
| [Releasing](docs/RELEASING.md) | versions, and the steps of a release |
| [AGENTS.md](AGENTS.md) | rules for changes, for people and AI agents |

## Name and origin

*Lunula* is Latin for "little moon". Erasmus of Rotterdam used it for the round bracket, and a Lisp has many of them. Until version 0.4.1 the
language had the name Lichor.

## License

The code is under the [MIT license](LICENSE). The pictures in `web/home` and the Lunula logo are not: all rights reserved.
The two fonts there have the [SIL Open Font License](web/home/OFL.txt).
