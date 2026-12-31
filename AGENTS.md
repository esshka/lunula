# Rules for changes

For people and for AI agents. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains the compiler and has a
recipe for each kind of extension.

## Commands

```sh
make                          # build bin/lunula, bin/lisp, bin/lunula-hot, bin/lunula-lsp (about 10 s)
make test                     # all test groups in parallel (about 20 s)
tests/all.sh soundness wasm   # only these; the top of the file lists all groups
make fuzz N=10000             # longer verifier fuzzing
make bench-rust               # speed, compared with Rust
bin/lunula run f.lun          # try one program
bin/lunula fmt f.lun          # format a file; the test group `fmt` wants all files formatted
```

`make` runs the full bootstrap. Always use it after a change in `compiler/`, `std/` or `tools/`:
the tests use `bin/lunula`, not the sources.

## Traps

1. **The compiler uses a subset of Lunula.** `boot/seed.py` must be able to translate `compiler/*.lun`.
   So no generics, enums, closures, floats, `defmacro` or `match` there. The docstring of `seed.py` has the list.
   `std/` and `tools/` can use the full language.
2. **The compiler calls library functions by name**, for example `core/bounds-fail` and `core/Vec.push`.
   Search `compiler/` before you rename or change a function in `std/core.lun`.
3. **Native and wasm must print the same.** A change in `lower*.lun` usually needs its twin in `wasm.lun`.
   Our own backend and LLVM must also agree: after a change in the optimizer, `regs.lun` or `arm64*.lun`, run
   `python3 tests/backends.py 300`, `python3 tests/loops.py 300` and `python3 tests/names.py 300`.
4. **A wrong proof is the worst bug.** After a change in `oct.lun`, `verify.lun`, `overflow.lun` or `own.lun`, run
   `make fuzz N=10000`. If the verifier is not sure, it must answer "unknown".
5. **If ownership is not sure, count.** One more owner costs time. A value that is released too early is the worst bug after a wrong
   proof. After a change in `keep.lun`, `release.lun`, `wasm-release.lun` or a container in `std/core.lun`, run `python3 tests/memory.py 300`.
6. **Hot reload trusts `interface-key`** in `lower-program.lun`. If callers rely on a new property of a
   function, add it there.
7. **Primitives of `std/lisp` have numbers.** The order of `setup-prims` must match the ids in
   `apply-prim`, `arith`, `compare` and `small-int`. Add new ones at the end.

## Style

- One file has one purpose and fewer than 700 lines.
- A comment tells why, not what. Keep it to one line where possible.
- An error has a code and a message that tells the user what to do: `(err e "type_mismatch" "...")`.
  A new code needs a section in `docs/ERRORS.md`: the `errors` test group fails without it.
- No new dependency. The build needs a C compiler, `python3` and `make`. The tests add `clang` and `node`.
- The core of the language stays small. A new form is a macro in `std/`, if a macro can do it.

## Done means

- [ ] A test fails without the change and passes with it.
- [ ] `make test` passes.
- [ ] `docs/LANGUAGE.md` describes each change of the language or the library.
- [ ] `CHANGELOG.md` has an entry under `[Unreleased]` if a user can see the change.
