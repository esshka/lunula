# Changelog

This file lists the changes that a user of Lunula can see. The entries up to 0.4.1 use the old name, Lichor.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
[docs/RELEASING.md](docs/RELEASING.md) gives the version rules.

## [Unreleased]

### Security

- `net/close` closes only a socket, and does nothing for any other number. Before, code with only network rights could close a file or the input of the
  program. The next connection then got its number, and a reader of the file gave what came from the network.

### Added

- [`std/regex`](docs/LANGUAGE.md#regex) searches text with patterns: test, find, find all, replace and split, with groups. The time grows in proportion
  to the length of the text, whatever the pattern is. A bad pattern gives an error with its position.

- [`std/compress`](docs/LANGUAGE.md#compress) reads and writes DEFLATE, zlib and gzip. Each reader takes a limit for the size of its output and gives a `Result`.

- Native SHA-256 and CRC-32C use CPU instructions when available on ARM64 and x86-64.
  Base64 encoding and JSON string scans use vectors. [`std/cpu`](docs/LANGUAGE.md#cpu) reports support.
  Build with `LUNULA_PORTABLE=1` to use the portable code. The four benchmarks have Rust twins.

- Linux programs request transparent huge pages for fresh buffers of 2 MiB or more.
  Standalone programs request them on resize only from 128 MiB up. Libc resizes get no new hint.
  Set `LUNULA_HUGEPAGES=0` to skip the hints.

- Linux x86-64 now defaults to Lunula's own code generator and ELF writer, including hot reload and source traces.
  `lunula build --target linux-x86_64` works from other hosts too. Linux and macOS host builds can still select LLVM with `LUNULA_BACKEND=llvm`.
- On Linux ARM64 and x86-64, `lunula build` automatically makes [standalone executables](docs/LANGUAGE.md#linux-executables)
  for programs that calculate and print. They run in an empty container. Programs that need the system C library still load it.
  Standalone executables pool medium buffers and copy large ranges in wider chunks, including overlapping slices.
  We built `examples/hello.lun` from the repository root with the built-in generator. The dynamic comparison used
  the same compiler sources with automatic standalone selection disabled in a temporary copy. The call table records
  source paths, so each row uses the same library path for both builds. Sizes are in bytes.

  | Linux target | Library path | Dynamic | Standalone | Change |
  | --- | --- | ---: | ---: | ---: |
  | ARM64 | `LUNULA_HOME=.` | 17,784 | 16,720 | −1,064 |
  | x86-64 | `LUNULA_HOME=.` | 22,288 | 21,112 | −1,176 |
  | ARM64 | `bin/..` (default for `bin/lunula`) | 17,872 | 16,792 | −1,080 |
  | x86-64 | `bin/..` (default for `bin/lunula`) | 22,376 | 21,184 | −1,192 |

- Windows x86-64 support for PE executables and hot DLLs, wide-character file names and arguments, child processes, clocks and Winsock.
  Use `(if-target windows a b)` to select Windows code.

- `lunula doc file.lun` prints a Markdown API reference with signatures, contracts, capabilities and comments.
  `lunula doc std` regenerates the [standard library pages](docs/std/). See [API reference](docs/LANGUAGE.md#api-reference).
- `args` parses flags, values, commands and positional arguments. It builds `--help` from the same declarations and suggests the nearest name for a misspelled option.
- `time/now` reads Unix seconds, also in pure code. `time` converts between seconds, UTC calendar dates and ISO 8601 text.
- `log` writes timestamped text or JSON to stderr. Disabled levels skip the function that builds the message.
- `bigint` reads and writes signed decimal integers of any size and supports comparison, addition, subtraction, multiplication, floor division and modulo.
- [`lunula lint`](docs/LANGUAGE.md#lint) reports unused names and imports, unnecessary mutability, unreachable code, constant conditions and shadowing.
  It recognizes shared helpers across includes, imported values held for `drop` and possible assignments through macros.
  A warning gives the source location and a suggestion, and sets the exit status to 1. Allow one rule on a line with `; lint: allow rule-name`.
- [CSV, TOML and safe YAML](docs/LANGUAGE.md#csv-toml-and-safe-yaml) readers and writers work in pure code and on wasm32.
  Parse errors give a line and column. TOML supports 1.0 and 1.1, and YAML accepts a block-style subset without tags, anchors or aliases.
- `(raw/callback f [types] -> type)` gives C the address of a function, for example for `signal` or `qsort`. It works with both code generators and keeps its
  address in a hot build. On x86-64, C could not call a Lunula function before: a program that read the code out of a closure with `raw/load` crashed. Use
  `raw/callback` in its place. It needs `ffi/Raw`, and is an error on wasm32. See [Functions that C calls](docs/LANGUAGE.md#functions-that-c-calls).
- `(fs/is-device path)`: does a path lead to a terminal, `/dev/null` or another character device? On wasm32 it is always `false`.

### Fixed

- Windows file operations report consistent error codes. Console key input and window size use Windows console APIs.
  Local socket errors distinguish a missing path from a closed listener.
  Direct process launches reject batch files and keep argument boundaries. Windows decimal parsing now matches wasm32.
- `args` reports that `--help=x` gives a value to a flag. `log/Json` returns `Err` without writing a line when the message contains invalid UTF-8.
- On macOS, a build with `-o /dev/stdout` could write over its own source, if the standard output was this file. `fs/same-file` did not see that `/dev/stdout` or
  `/dev/fd/1` leads to it. Now the build is refused, as on Linux.
- `lunula build --emit-mir /dev/stdin -o /dev/stdout` works in a terminal again. 0.7.1 and 0.8.0 refused it.
- On ARM64, a program could crash with no message if it used a global while the first value of this global was calculated, for example through a function with a
  test such as `(when ready ...)`. The program read through the global before it did the test. Now it gives the same result as a build through LLVM.
- On ARM64, the message of an index error could show the index where a search started, such as `index 0`, in place of the wrong one. The program stopped at the right place.
- Under `lunula watch`, a function that an older version gave to `__cxa_atexit` could see the value of a field from before the last loop.
  On ARM64, a normal program had the same fault if C got the hook through a function with `:from`, or through a library that calls `atexit` itself.
- A very large function with thousands of range tests compiles as fast as in 0.7.1 again. With 4000 tests, 0.8.0 needed more than 3 times as much time.
- A byte 0 in the name of a library or of a C function is an error at its place in the source, for each target, also if nobody calls the function. Before, a build through LLVM
  stopped with an error of `clang`, and without `:from` our own generator used only the part before the byte 0.

## [0.8.0] - 2027-01-02

This version reads lines fast, protects a `Map` against prepared keys, and proves more index checks. **Three things can stop what worked before:** commands
that now read all that you give them, WebAssembly modules with a `Map`, and programs that use a variable of the library.

**A command that was green can fail now.** `lunula check`, `verify`, `audit` and `expand` did not read all that you gave them, and said `ok` also for what they did
not check. If a script or a CI job fails after this update, it tested less than it looked:

- `lunula check f.lun --strict` ignored the option, because it came after the file. Now an option counts at each place, and an unknown one is an error.
- `lunula check a.lun b.lun` read only `a.lun`. Now a second file is an error: run the command one time for each file. `lunula build a.lun b.lun` built
  only `b.lun`, and is refused too.
- A folder, and a file without permission to read it, counted as an empty program, and an empty program is correct. Now they are errors, also for `use`, `include` and `read-file`.
- `lunula repl` and `lunula lsp` refuse what they do not know. `lsp` still takes `--stdio` and `--clientProcessId=...`, which some editors add.
- A file whose name starts with `-` needs its folder, as in `lunula run ./-a.lun`.

What comes after the file of `lunula run` and `lunula watch` still goes to your program. An empty file is still a correct program.

**A WebAssembly module that uses a `Map`, or `std/lisp`, which has one inside, needs one more import, `env.lunula_random`.** A host that gives only `lunula_write` can no longer load such a module:
add `lunula_random: () => crypto.getRandomValues(new BigInt64Array(1))[0]` to its `env`. `web/host.js` and `web/lunula.js` have it. `lunula build` prints a note for each such module. Other modules do not change.

**The variables of the library are private.** A program can no longer read or change a `var` of `std/`, such as `core/out-len` or `ui/next-id`: the error is
`private_symbol`. No document named them. `core/hash-str` and `core/hash-i64` are gone: use `hash/of-str` and `hash/mix`, which give the same numbers.

### Security

- Keys that somebody prepared no longer make a `Map` slow. Before, the hash of a key had no secret, so it was easy to prepare many keys with the same hash: 40,000
  such keys in a JSON document cost 75 times more instructions than usual keys, and in a `Map` with `str` or `i64` keys about 2000 times more. Now they cost
  the same. Each run draws a new secret from the system (`getentropy`), and a program with a `Map` stops if the system gives none. The environment
  variable `LUNULA_HASH_SEED` sets the secret, for tests. The order of a `Map` is the same as before, and a `Map` still needs no capability.
  `hash/of-str` and `hash/mix` give the same numbers as before. The form `hash-of` gives a different number in each run: do not store it.
- A function `:with [pure]` could change the variables of the library. With `core/out-len`, it could print old memory, or write over other values.

### Added

- A reader gives the lines of the input, a file or a connection, and takes them from the system in blocks: `(fs/stdin)`, `(fs/reader path)` and
  `(net/reader socket)`, each with `.line`, `.line-max` and `.bytes`. A filter that reads 300,000 lines with 3.3 MB needs about 100 times fewer
  instructions than with `sys/read-line`, which does one system call for each byte and does not change. See [Lines](docs/LANGUAGE.md#lines).
- `(fs/read-into path b)` adds a file to a `Bytes` and tells if that worked, so a program can tell an empty file from one that it cannot read.
- `lunula test` takes `--checked-arith` also after the files.

### Changed

- Programs that look at letters, digits and spaces are faster on ARM64. Several tests of one integer against numbers become one test without a wrong
  guess of the processor: a range such as `(and (>= c 65) (<= c 90))`, two ranges that differ in one bit, as `a` to `z` and `A` to `Z`, and three or more
  numbers that are at most 63 apart, as in `(or (= c 32) (= c 9) (= c 10) (= c 13))`. It works with `or`, `and`, `not`, `if`, `cond` and `match`, also if the tests are in a
  function of their own. A loop that counts letters does several trips at once now. Counting the letters of 40 million numbers took 495 million cycles on an Apple M1 Max and takes
  62 million now; the spaces, 169 and 119. The results are the same. Only a long run of the number that
  you test first, such as thousands of spaces, can need about 30% more time than before. Builds through LLVM and for wasm32 do not change.
- The compiler proves `a[i + c]` after the test `(< (+ i c) (.len a))`, if `i` is at most a length, as in a loop from 0. So loops over pairs, loops that
  take four elements for each trip, and parsers that look ahead lose these checks, and `--strict` accepts them. If `i + c` can wrap, the check stays.
- `new` and `Bytes/zeroed` stop with `allocation size out of range` for more than 2^57 bytes. The limit was 2^60, and no computer has so much memory.
- The new hash of a `Map` needs 8% more instructions in `bench/hashmap.lun` (11% as wasm), and 4% less in `bench/words.lun`. The other programs in `bench/` that were there before
  need the same or up to 1.3% less, and the compiler needs about 2.5% more to build itself.

### Fixed

- In a wasm32 module, `(Bytes/zeroed n)` and `.reserve` with a size of 2^48 bytes or more could give a container with much less memory, so an index
  could reach memory of other values. Now the module stops with `out of memory`.
- `lunula check`, `verify`, `audit`, `expand` and `build` say `ok`, or nothing, only if they read the file and obeyed each option: see above.
- `lunula test` with a folder says which file it cannot read, and its status is 1. Before, it left this file out with no message.
- An output that cannot be written has a message for `--target wasm32`, `--emit-ir`, `--emit-mir`, `--emit-mir-opt` and `lunula emit-llvm` too. Before, only the
  status was 1.
- The message names the right reason: `unknown command` for `lunula frob`, and `unknown option` for `lunula run --frob f.lun`. Before, it was about a missing file.
- `lunula expand /dev/stdin` prints the program. Before, it printed nothing.

## [0.7.1] - 2027-01-02

This version repairs a wrong proof, and errors of the code generator for ARM64 that could crash a program or give a wrong result. **Build your programs again with it.**
If you come from 0.7.0, these things can stop a program or a script that worked before:

- An index check that was removed without a right is back. The program stops there, and `--strict` refuses it: test the length again after the change.
- A build that would write over its own source is refused. Give a different name with `-o`.
- The name of a file, a host, a variable or a command with a byte 0 is refused.
- In rare cases a right program needs the test of a length one more time, because the compiler is more careful about containers with two names.

### Added

- `(fs/same-file a b)`: do two paths lead to one file? `(fs/write-temp start end text)` makes a new private file and gives its path.

### Fixed

- An index check could go away when it was necessary, so a program could read memory outside of a `Vec` or a `Bytes`, and `--strict` said `ok`. It occurred
  when a container had two names, and one name changed what a test of the other name proved. After `(set! v w)`, the compiler did not know that `v` is a second
  name of `w`. It also did not see the change in `(.clear (if a v w))` and `(.clear (f v))`, and in a function that first gives its parameter a second name, such as
  `(defn wipe [v (Vec i64)] (def x v) (.clear x))` or `(do (def x v) (take x))`. Now these programs stop at the check, and `--strict` refuses them.
  The compiler is more careful, so a right program can need its test one more time: after a call that changes a container which it got from
  another call, such as `(.push (row g i) x)`, the compiler knows less about the lengths of all containers that have two names.
- A `match` in a loop on an enum from outside of the loop, for example on an `Option` that is `None`, could crash the program with no message. The program
  read what is inside the enum before it tested which variant it is. The same is fixed for a null value of a struct type, which `as` can make from a `Ptr`,
  if the program tests it before it uses it. Only programs from our own code generator, the default on ARM64, had this error. A loop that uses a struct
  which the program made from a `Ptr` can need more time now. Under `lunula watch`, the first edit that makes such a struct restarts the program.
- On ARM64, code after a loop could see an old value of a variable that each trip sets. This was possible after nested loops over rows, sums and other
  loops that run several trips at once, if a `panic` comes next, and after a search such as `(while (< (at v i) x) (set! last i) (inc! i))`. After such
  a search, a value that was read from the first place, `(def first (at v i))`, could also be wrong.
  If the code in front of such a search reads the first element too, the search could read one element after the end of the array and not stop,
  stop because of the length of another array, or show the wrong line.
- On ARM64, a loop could give a wrong result if its counter went past the largest or the smallest `i64`, for example with `(!= i end)` as its test or with a
  very large step. With a very large step it could also read outside of a `Vec`. Now all backends give the same result, and the index check stops the program.
- On ARM64, a field of a struct had an old value if a loop changed it and then ended with `panic` or with an effect that never returns. The error message
  or the handler read the value from before the loop.
- `lunula build` and `lunula emit-llvm` stop with an error if the output would replace a file that the program is made from: its source, a module, a file
  for `include` or `read-file`, or a library for `extern`. Before, they wrote over it with no message. For a source without an extension, such as `mine`,
  this was the default: use `-o`. Other names of the same file, such as a link, are found too. In a program, `(fs/same-file a b)` asks this.
- A build through LLVM, the normal way on x86-64, wrote over your file `<out>.ll` and then removed it. Now its temporary file has a name of its own in `TMPDIR`
  (or `/tmp`), so two builds with the same `-o` do not mix their files. `LUNULA_KEEP=1` keeps this file and prints its path.
- A byte 0 in the name of a file, a host, a variable or a command is refused. Before, `fs/read-text`, `fs/write-text`, `net/listen`, `sys/env`, `sys/exec`
  and others used only the text before it: a name that ends with `.png` could open the file `private`. Each `Err` for such a name now says
  `the name has a byte 0`, and not `No such file or directory`; in an `os/Error` its `code` is 22 and not 2.
- `std/json` does not find a key that is not in the document. Before, a key with a quote in it, such as `a":2,`, could match the text after the key `a` in
  `{"a":2,"b":3}`, and `.has` and the `.get-...` methods gave a wrong answer. If a program takes keys from outside, build it again with this version.
- On wasm32, `str/to-f64`, `str/f64-bits`, `std/json` and the compiler in the browser read each decimal number exactly as a native program does. Before, the last bit
  could be wrong, very small numbers such as `5e-324` became 0, and a short text such as `1e99999999999` in JSON could block a page for minutes.
  `inf` and `nan` are read there too. A module that reads `f64` from text is 2 to 3 KB larger; others do not change. To read a number needs more
  time there than before: about 5 times more for `1.5`, 35 times more for 17 digits, and 500 times more for `1e-300`. Native programs do not change.
  `str/to-f64-soft`, which had these errors, is gone: use `str/to-f64`.
- The compiler stopped with an error of its own if a loop that can never run has a closure in it, for example after a `(while true ...)` without `break`.
- `lunula build f.lun -o /dev/null` as root replaced the device `/dev/null` with the program.
- A file is one module, also if other files load it through different paths, such as `(use ../lib/a)` and `(use a)`. Before, it was loaded one time for
  each path, with its own globals, and modules that load each other through `..` did not compile. This is also true for the file that you run.
  So `(use main [name])` in a module that `main.lun` loads is an error from each folder now, and not only from some: write `(use main)` and `main/name`.

## [0.7.0] - 2027-01-01

Capabilities are stricter, and `=` compares structs. In all versions up to 0.6.1, a function `:with [pure]` could reach files and programs in five
ways. **If you use `:with` or `lunula audit` to trust code, check it again with this version.** If you come from 0.6.1:

- A function with a limit in `:with` is refused if it gives `handle` or `resume` a function or a continuation that comes from outside. Make it in
  the same function, or remove `:with`.
- It is also refused if it uses `handle`, and a closure somewhere in the program holds a value whose `drop` needs a capability. Add this capability.
- A function that the body of a `handle` gives back needs a handler of its own where it runs: call it inside the `handle`, or do not use the effect in it.
- Your macros do not see the `comptime` helpers of the library. Write your own.

### Added

- `=` and `!=` compare structs and enums that have the method `=`, for example from `derive`. So `assert=` works for them too. Without the method,
  the error says how to get it.

### Changed

- The home page tells the language in eight short chapters, and each one has a program to look at or to change. In three of them the compiler runs in the page:
  proofs, capabilities, and the moment when a value is released.

### Fixed

- A function `:with [pure]` could still do anything in some ways, and `lunula audit` did not show the first of them:
  - with a `comptime` function that has the name of a helper of `std/`. Now the library uses only its own, and a program uses only its own;
  - with `effect/run`, `effect/handler0` and the other parts of `handle`, and a function that it got from outside;
  - with `resume`, for a computation that somebody else stopped;
  - with the `drop` of a value that a stopped or finished computation holds. Now `handle`, `resume` and the release of a continuation need what these need.
- A function that the body of a `handle` gives back counts for the effects that it needs. Before, the program compiled and stopped later.
- A file that includes itself is the error `circular_include`. Before, the compiler crashed.

## [0.6.1] - 2027-01-01

An editor server, a larger library, `defer`, `derive`, and a program that stops shows its calls. This version also fixes two errors that can
make a correct program do wrong things: a wrong proof, and a value that was released too early. **Build your programs again.** If you come from 0.5.0:

- The prover is more careful with the smallest number, so with `--strict` a program can need one more test.
- An `extern` with text after its types does not compile now. Only `:from "library"` can be there.
- `defer`, `wrap+`, `wrap-` and `wrap*` are names of the language now. Rename a function or a macro of yours that has one of these names. For the three
  `wrap` names the compiler gives no error: it uses its own.
- After an error, there are more lines on stderr: the calls. Look at this if a script compares the full text.
- A wasm module that uses `net` imports more C functions. If your own page gives them, look at the list of imports.

### Added

- `std/url` reads and joins URLs (RFC 3986), encodes and decodes percent sequences, and reads and builds queries.
- `std/crypto` has `sha256-bytes`, `hmac-sha256`, `pbkdf2-sha256`, `random-bytes` from the operating system, and `equal?`, which compares secrets in constant time. `sha1-bytes` and `md5-bytes` are only for old protocols: they are not safe.
- The capability `sys/Random`. A function `:with [pure]` cannot call `crypto/random-bytes`.
- `std/fs` lists, makes, removes and renames files and folders, tells their size and time, and knows links and the current folder.
- `std/proc` starts a program from a list of arguments with no shell, writes its input, reads its output, waits for it and stops it.
- `std/term` reads one key at a time and tells the size of the window. `os/poll` waits for more than one file or socket.
- These functions give a `Result` with an `os/Error`, which has the reason. They work on macOS and Linux, and are a compile error on wasm32.
- `if-target` also knows `darwin` and `linux`.
- `extern` can name a shared library: `(extern f [i64] -> i64 :from "libname")`. The first call loads it, and the message has both names
  if the library or the function is missing. `lunula audit` lists the libraries of a program.
- `lunula lsp` is a language server. An editor shows the errors of the checker and the prover after each change, goes to definitions, shows types
  and contracts, lists the names of a file, and completes `module/name`. [Lunula in your editor](docs/EDITORS.md) has the steps for Neovim and VS Code.
- `(.get-json doc "key")` of `std/json` gives a value inside a document as JSON text, for `json/parse`.
- `std/net` can be a server: `net/listen` and `net/accept`. Port 0 takes a free port, and `net/port` gives its number. The host that you give
  says who can connect: `"127.0.0.1"` is only this computer. `examples/server.lun` serves a page.
- Unix sockets: `net/listen-unix` and `net/connect-unix`.
- `net/recv-exact` reads exactly `n` bytes, or says that the connection ended.
- A new capability, `net/Listen`. A function with only `net/Connect` cannot open a port.
- `(derive User [= show copy json])` from `std/derive` writes equality, `show`, a deep copy, and JSON in both directions for structs and enums.
- Macros can ask for the fields of a type, also of another module: `(fields User)`.
- `(defer (net/close fd))` runs code at the end of the scope, also with `return`, `break`, `continue`, `try!`, `some!` and `become`.
- A macro can expand to a `def` or a `var` in a body. Before, this was possible only at the top level.
- A program that stops shows the calls that led there, each with its file, line and function: after a failed index check, a division by zero,
  a failed `assert` and a `panic`. This works with our own code generator, on ARM64. Programs do not become slower, but larger:
  130 bytes for a small one, a quarter for the compiler.
- `--checked-arith` for `run`, `watch`, `build`, `test`, `check` and `verify`: the program stops with a location if a result of `+`, `-` or `*` does not fit in `i64`.
  Native programs and wasm32 do the same. The prover removes the checks that it can prove, and `lunula verify` shows how many.
  Without the option nothing changes.
  It costs time: 1.5 times on average for the programs in `bench/` (CPU cycles, our own backend on Apple silicon). `matmul`, `nbody`, `quicksort` and `sieve` are as
  fast as before, because the prover removes their checks; `words`, `fib`, `trees` and `hashmap` need 1.1 to 1.2 times as long, `closures` and `strings` 1.4 times. Two are much slower,
  because a loop with a check does one trip at a time: `mandelbrot` 3.8 times, and `tailcall`, which only adds numbers, 8.8 times.
- `wrap+`, `wrap-` and `wrap*` never stop, also in macros. Use them where you want to wrap, for example in a hash function.

### Changed

- An `extern` that the program uses can have only `:from "library"` after its types. Other text there is the error `syntax`; before, it was ignored.
- A program can have 54 capabilities and operations of effects of its own. Before, it was 56, and the last one was never checked.
- The home page and the tutorial are online: https://esshka.github.io/lunula/. In `build/web`, `index.html` is the home page now, and the tutorial is `tutorial.html`.
- The home page and the tutorial fit phones: a centered first screen, larger buttons, no zoom when you tap the editor, and no keyboard on top of the result. The tutorial has a button that goes back to the lesson.

### Fixed

- The prover removed an index check that was necessary for the smallest number: it took `(- 0 x)` as positive for each `x` below 0, and a sum such as `(+ x 1)`
  as no overflow because it was not more than `-y`. The negative of the smallest number does not exist: it wraps to itself.
- A value was released too early if `break`, `continue`, `return` or `become` left a scope, or the middle of an expression, with a value whose
  `drop` releases other values.
- `sys/std-read` needs the capability `fs/Read`. Before, a function `:with [pure]` could call it.
- A program that you start with `sys/exec` does not get the sockets of `std/net`. Before, it kept a connection open after `net/close`.
- On Linux, the dump of a program that crashed had 64 GiB, if it came from our own code generator. To write it could take minutes. Now it is small.
- `net/send` to a peer that is gone returns `false`. Before, it could stop the program with SIGPIPE.
- On Linux, `net/connect` with a port above 65535 connected to a different port. Now it returns -1.

## [0.6.0] - 2027-01-01 - do not use

This version has a tag, but it was never published: its tests did not pass on Linux arm64, because each crash there took too long. Use 0.6.1.

## [0.5.0] - 2026-12-31

This is the first public version. The language has a new name: Lichor is Lunula now. The prover knows more: fields of structs, and functions of any size. If you come from 0.4.1:

- The command is `lunula`, and source files end with `.lun`. Rename your files: the compiler does not look for `.lic` modules.
- Environment variables start with `LUNULA_`, for example `LUNULA_HOME` and `LUNULA_BACKEND`.
- A wasm module imports `env.lunula_write` and `env.lunula_dom`. The browser compiler is `web/lunula.js`, with the class `Lunula`.
- `:ensures` on a function that returns nothing was ignored. Now it is proved, so a false one does not compile.

### Added

- The prover follows fields: `(< i p.n)` and `(.len p.items)` prove indexes, and contracts can use them, also `result.n`.
- A function with more than 43 integer variables keeps its proofs. Before, the prover did not look at the later ones.
- A failed proof says what is known and which fact is missing.
- `Map.entry` promises an index into `vals`, so `(at m.vals e)` needs no check.
- Contracts can use `*`. The length that a call promises is known when you pass its result to another call.
- All programs in `bench/` compile with `--strict`.
- `lunula fmt a.lun src/` formats files and folders. It sets the indentation and the spaces, and keeps line breaks, comments and strings.
  `lunula fmt --check` changes nothing: it names the files that differ, and its status is 1.
- `make web` also makes a home page, `build/web/home.html`, where the compiler runs three programs that it refuses. The tutorial has the same look.

### Changed

- After a `push`, the prover still knows how long the other containers are at least.
- A search such as `(while (and (<= i hi) (< (at v i) x)) (inc! i))` tests four elements at a time, like one with an index check.

## [0.4.1] - 2026-12-31

The prover of 0.4.0 and earlier could remove an index check that was necessary. Build your programs again with this version.
A program that compiles with 0.4.0 can now need one more test at such a place.

### Fixed

- A check was removed if the index or a later argument gave the container variable a new value: `(at v (do (set! v w) 3))` and
  `(.push v (do (set! v w) 3))`.
- A check was removed if C code can call back into the program and change the container. This is possible if the program gives the address of a
  function to C, and in wasm modules that call an `extern` of your page.

## [0.4.0] - 2026-12-31

Lichor hides fewer errors: failed tests are counted, an ignored `Result` is an error, and each native build checks its own releases. If you come
from 0.3.0:

- A call that gives a `Result`, and whose value nobody uses, does not compile now. Handle it with `match` or `try!`, or write `(ignore (save))`.
- `lichor test f.lic a b` ran `f.lic` with the arguments `a` and `b`. Now `a` and `b` are more files or folders with tests.
- A test cannot use what an earlier test left in a global: each one starts from the beginning.
- If your own page runs the tests of a wasm module: it has no `main` for them now. Each test is an export with the name `test:NUMBER:NAME`.

### Added

- `lichor test` runs several files and folders: `lichor test a.lic src/`. It counts the failed tests.
- `(ignore e)` runs `e` and forgets its value.
- Each native build checks the releases that the compiler made. If a value is released two times or used after its release, the build stops with
  the function and the place, and no wrong program is written. This costs about 2% of the build time.

### Changed

- A `Result` that nobody uses is an error: `unused_result`. Use `match` or `try!`, or say `(ignore e)`.
- Each test is a run of its own. So a failure or a crash does not stop the other tests, and each test starts with new globals.
- `lichor test` fails if there is no test to run. Before, `lichor test .` was a success and ran nothing.

## [0.3.0] - 2026-12-31

You can learn Lichor in a browser now, and a tree whose nodes know their parent goes away. If you come from 0.2.0:

- Your own page for a `std/ui` program: `web/index.html` is the tutorial now. Use `web/app.html`.

### Added

- `(weak x)`: a reference that does not own its value. `(.get w)` gives `Some` as long as somebody owns the value, then `None`. So a tree whose
  nodes know their parent goes away. `(new (Weak T))` refers to nothing.
- `raw/ref` and `raw/side`, which `weak` is made of.
- A [tutorial](docs/TUTORIAL.md) from the first line to a program with a proved contract. `make web` makes a page of it, with an editor in color and a
  console. The compiler itself runs in this page as WebAssembly. The release archives have the page in `web/`.

### Changed

- A program for wasm32 prints why it stops, with the place, as a native one does. Before, it only trapped.
- `web/index.html` is the tutorial now. The page for your own `std/ui` programs is `web/app.html`.
- A program that reads files compiles for wasm32. Its host must have the C functions behind `std/fs`, as `web/lichor.js` does.

## [0.2.0] - 2026-12-31

Native programs on ARM64 need no LLVM and run faster, effects are new, and a value goes away with everything in it. If you come from 0.1.1:

- Remove each `.drop` call. The fields of a value go away by themselves.
- Look at your own `drop` methods: they now also run for values inside other values, and when a field or an element gets a new value.
- If your own container keeps values behind a `Ptr`, take them back in its `drop` with `raw/take`.
- Do not store numbers from `hash/mix` and `hash/of-str` between versions: they changed.

### Added

- A native backend with no LLVM, for macOS and Linux on ARM64. It writes the program file and its signature itself, so no command needs
  `clang` there. `LICHOR_BACKEND=own` or `llvm` selects a backend.
- An optimizer for this backend: loops that do several trips at once, searches without branches, recursion to loops, fields in registers,
  closures that are copied into the code that calls them, and more. On Apple silicon, all programs in `bench/` are faster than in Rust.
- `(.entry m k d)` gives the place of a key in `m.vals` and adds the key if it is new: one search to change a value.
- `(.swap v i j)` and `(.swap-remove v i)` for `Vec`.
- `raw/ctz` counts the zero bits below the lowest 1.
- [Effects](docs/LANGUAGE.md#effects): `defeffect`, `handle` and `resume` in `std/effect`. A function asks, and its caller
  answers, continues later, or stops it. Generators, early exit, tasks and test doubles are normal code. Not for wasm32 yet.
- `defcap` declares a capability of your own, and `:gives` says that a function provides it.
- A closure that goes directly to a function needs no parameter types: `(.map xs (fn [x] (* x 2)))`.
- `become` works in closures, with function values, and in functions that return nothing.
- `-> never` for a function that does not return.
- `sys/host` and `fs/write-program`. `lichor build --emit-mir` shows the middle form of the compiler, and `--emit-mir-opt` its optimized form.

### Changed

- Values go away with their last owner, and everything in them does too: elements of a `Vec`, fields, captured values, old values of a field or
  a global. Before, a program kept all values that were stored somewhere. So a `drop` of your own now runs also for values inside other values.
- `.drop` cannot be called any more, not even on a field in your own `drop`: the fields go away by themselves.
- In your own container, use `raw/take` to take a value back from the memory behind a `Ptr`; `raw/ref?` tells if it is necessary.
- `Map` is faster and needs less memory. The hash of a key is different, so numbers from `hash/mix` and `hash/of-str` changed.
- Small blocks come from our own allocator in programs from the native backend. Do not give memory from `core/mem-alloc` to C code that
  calls `free`.
- `sort/by` and `sort/natural` are faster. If the comparison changes the `Vec`, the program stops.
- A string has less than 4 GB.
- `str/split`, `str/index-of`, and comparing and hashing strings are faster.
- Native programs that use struct fields in loops are faster: `bench/nbody.lic` takes about a quarter of the time.
- To build Lichor from source on ARM64, any C compiler is sufficient.

### Fixed

- A function with more than 8 parameters could crash in a release build, because of an error in LLVM.

## [0.1.1] - 2026-12-30

This version closes holes in the checks. Some programs that compiled before are now refused:

- `.drop` on a field works only inside a `drop` method. Elsewhere, use `take`.
- A function with `:with` that uses a `Ptr` needs `ffi/Raw`.
- A library type such as `Vec` cannot be built from its fields. Use `new`.

### Fixed

- A `drop` that changes the length of a shared `Vec` or `Bytes` no longer leads to a wrong proof.
- `:with` counts what a `drop` does, and each use of a `Ptr`.
- Report a use after `take` when the loop goes on with `continue`. Before, the program crashed.
- Do not free a value when its `drop` stores `self`.
- Refuse `.drop` outside a `drop` method, and a library type built from its fields.
- A file reached with `(use std/../...)` is not trusted as a part of the library.
- Create a global before an initializer runs a `drop` that uses it.

## [0.1.0] - 2026-12-30

### Added

- The language: static types with inference, generics, enums with exhaustive `match`, closures, modules, macros, inline tests, guaranteed tail calls.
- The verifier: `:requires`, `:ensures`, `--strict` and `--paranoid`.
- Capabilities with `:with`, and `lichor audit`.
- Memory without a garbage collector: ownership, move checking, `drop`.
- Native output through LLVM, and standalone `wasm32` output with a browser host.
- The commands `run`, `watch`, `build`, `test`, `check`, `verify`, `audit`, `expand` and `repl`.
- The standard library: `str fs sys time math json sort hash crypto enc net ui lisp hot`.
- `lisp`, a dynamic Lisp with a REPL and hot reload, also embeddable in compiled programs.

- [A page of error codes](docs/ERRORS.md), each with a small program that shows it and a fix.
- `fs/real-path`.

### Fixed

- Find `std/` when `lichor` starts through a symlink.
- Report a contract that the prover does not support in each function. Before, a function with a simple body gave no error.
- Find a nested `include` next to the file that names it, not next to the module.
- Refuse `lichor build f.lic -o` with no file name.
