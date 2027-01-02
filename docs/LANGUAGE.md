# The Lunula language

Commas are whitespace. `;` starts a comment, `#_` skips one form, `#| |#` skips a block.

## Definitions

```lisp
(def LIMIT 100)                       ; constant
(var counter 0)                       ; mutable global
(defn add [a i64, b i64] -> i64 (+ a b))
(defn- helper [] (println "private to this module"))
(defstruct Point [x i64, y i64])
(defenum Shape Dot (Circle f64) (Rect f64 f64))
(deftype Names (Vec str))             ; alias
(impl Point (defn sum [self] -> i64 (+ self.x self.y)))
(deftest "adds" (assert= (add 1 2) 3))
```

A function without `->` returns nothing. The last expression is the result.

## Types

`i64` `f64` `bool` `str` `Ptr`, `(Vec T)` `Bytes` `(Map K V)` `(Heap T)` `StringBuilder`
`Arena` `(Option T)` `(Result T E)` `(Weak T)`, structs, enums, and `(fn [A B] R)`.
Nothing converts implicitly: use `(as f64 n)`. `u8`, `i32` and `u32` in `as` truncate to that width.
Integer arithmetic wraps, or stops the program with [`--checked-arith`](#overflow). Struct values are references.

## Locals and control flow

```lisp
(def a 1)  (var b 2)                  ; to the end of the enclosing body
(let [x 1, mut y 2] ...)              ; scoped
(set! b 3) (+= b 1) (inc! b) (set! p.x 9) (set! (at v 0) 7)

(if c a b)  (when c ...)  (unless c ...)  (cond (test ...) (else ...))
(while c ...)  (loop ...)  (for [i 0 n] ...)  (for [i 0 :through n] ...)
(each [x xs] ...)  (each [i x xs] ...)  (break) (continue) (return x)
(match s ((Circle r) ...) (Dot ...) (_ ...))      ; must cover every variant
(match n (0 "zero") (_ "many"))                   ; literals need a final _
(become (f x))                                    ; guaranteed tail call, also of a function value
(try! e)  (some! e)                               ; unwrap, or return the Err / None
(ignore e)                                        ; run e and forget its value
(defer e ...)                                     ; run e at the end of the scope
(-> x (f 1) .len)
```

`(.field x)` or `x.field` reads a field (`x` a local or global), `(.method x args)` calls a method, `(at v i)` indexes.
`(.get m k)`, `(.get-or m k d)` and `(.put m k v)` use a `Map`. To change a value with one search, ask for its place:
`(def e (.entry counts word 0)) (+= (at counts.vals e) 1)`. Its order is the order in which the keys came; `remove` moves the last entry to the free place.
Each run has a secret for the hash of the keys, so text from outside cannot make a `Map` slow on purpose. The environment variable
`LUNULA_HASH_SEED` (any text) sets the secret: use it only for tests. `hash/of-str` and `hash/mix` have no secret, and their results never change: you can store them.
`(fn [x i64] -> i64 ...)` is a closure; it captures by copy. As an argument, it can leave out the types that the
function already knows: `(.map xs (fn [x] (* x 2)))`. A function with `-> never` must not reach its end.
A `Result` that nobody uses is an error, because a failure would be lost: use `match` or `try!`, or say `(ignore e)`.

### `defer`

```lisp
(defn size [host str] -> (Option i64)
  (def fd (net/connect host 80))
  (when (< fd 0) (return None))
  (defer (net/close fd))                          ; runs on each way out below
  (unless (net/send fd "GET / HTTP/1.0\r\n\r\n") (return None))
  (Some (.len (net/recv fd 4096))))
```

- The code runs one time when the enclosing body ends: at its end, and with `return`, `break`, `continue`, `try!`, `some!` and `become`.
  The body is the nearest one, also that of a `when`, a `let` or a loop, and not the function. Write `defer` directly in it, like `def`.
- The last `defer` runs first. Values with a [`drop`](#memory) are in the same order: what was made last goes away first.
- The result of the body is ready before the code runs. With `become`, the code runs before the call.
- The code is a closure, so it sees the value that a local has at the `defer`: after `(var n 1) (defer (println n)) (set! n 2)` it prints 1, and it cannot
  `set!` a local. It does see later changes inside of a value, such as a `push`, and in globals.
- A local that the code uses cannot be given away with `take` before the end of that body: `use_after_move`.
- `break`, `return` with a value and `try!` cannot leave the scope from the code. `:with` counts what the code does.
- It does not run if the program stops with an error, or if nobody resumes the computation (see [Effects](#effects)).

## Commands

`lunula help` lists the commands. `check`, `verify`, `audit`, `expand` and `build` take one file. `doc` takes one file or folder.
`test`, `lint` and `fmt` take many files and folders.

- An option can be in front of the file or after it: `lunula check f.lun --strict`. An option that the command does not know is an error. Write `./-a.lun` for a file whose name starts with `-`.
- `run` and `watch` read options only in front of the file. All that comes after the file goes to your program, also if it starts with `-`.
- A second file, a folder in place of a file, and a file that cannot be read are errors with status 1. An empty file is a correct program.
- The source can come from a pipe: `cat f.lun | lunula check /dev/stdin`.

## Linux executables

On Linux ARM64 and x86-64, `lunula build` automatically makes a standalone executable when our own generator can supply every
runtime function used after optimization. For example, `lunula build examples/hello.lun -o hello` makes a file that
runs in an empty container of the same architecture. It has no dynamic loader or shared library dependencies.

This works for integer calculations, printing strings and integers, command-line arguments and containers such as
`Vec` and `Map`. The executable uses Linux system calls for memory, output, random bytes and exit. A call to a user
`extern`, networking, formatting a floating-point number or another operation that needs a library automatically
keeps dynamic linking. Shared libraries for `watch`, the diagnostic heaps, LLVM builds, macOS and Windows keep their usual runtime.

Standalone programs pool allocations from 513 bytes through 16 KiB in 64 KiB pages.
A size class keeps at most one empty page for reuse. Linux can reclaim the other empty pages.
Larger allocations use separate mappings. Copies between overlapping ranges preserve the original source bytes.

For a new buffer of at least 2 MiB, Lunula asks Linux for transparent huge pages with `MADV_HUGEPAGE`.
Linux decides whether to provide them. A failed hint does not fail the allocation.
Set `LUNULA_HUGEPAGES=0` when running the program to skip these requests.

Standalone executables request huge pages for the whole mapping. Growing an existing mapping past 2 MiB
does not trigger a new hint until its size reaches 128 MiB. Doubling a buffer can leave half its capacity
unused, and a huge page can raise peak memory use when the program touches only part of it.
With libc, including LLVM builds, only complete pages inside a fresh allocation
get the hint. Lunula skips libc resizes because splitting a mapping can force a copy on the next resize.

## Lint

`lunula lint a.lun src/` reads the files and the `.lun` files under each folder, following `include` in the same module.
A private helper in a shared include counts as used if any program in the lint run refers to it.
Lint reads declarations from modules named in `use` to recognize macros and values kept for `drop`, including aliases and individual imports.
To see warnings inside an imported module, include it in the command.

It prints each warning to standard error with the file, line, column, rule and a suggestion. It is silent on success.
The exit status is 1 for a warning or a read error, 0 otherwise. Run `lunula check` for types and contracts. It prints no lint warnings.

| Rule | What to look for |
| --- | --- |
| `unused-local` | A local binding that nobody reads. A write alone does not read it. Prefix an intentionally unused name with `_`. |
| `unused-function` | A private `defn-` with no reference outside itself. A public function can have callers in other modules or on the web. |
| `unused-import` | An unused module in `use`, or an unused name in its list of imports. |
| `never-mutated` | A local `var` that could be a `def`, or a `let` binding that can lose `mut`. Changing a field does not reassign the binding. |
| `unreachable` | The first expression after a direct `return` or `panic` in a body. |
| `constant-condition` | A test with a known answer, for example `(< 3 2)`. An explicit `(while true ...)` is a loop by choice. |
| `shadow` | An inner binding with the name of a local or parameter still in scope. |

To allow one rule on one line, put `; lint: allow` and the rule name at the end of that line.

```lisp
(defn report [total i64]
  (let [total (+ total 1)]     ; lint: allow shadow
    (println total)))
```

Lint reads source before macro expansion. If a macro could assign to a local passed as an argument, lint withholds
`never-mutated` for that local. A direct read such as `(println ~x)` in a macro template still allows the warning.
Lint follows simple integer and boolean expressions through immutable bindings. It leaves parameters and loop counters out of
`unused-local` and accounts for a struct kept alive for its own `drop` or a field's `drop`. It also allows for a function
returning a struct when ownership is unclear. Lint related modules together so that references between them are visible.

## Tests

`lunula test a.lun src/` runs each `(deftest "name" ...)` of these files, and of the `.lun` files in these folders and the folders inside
them. Folders whose name starts with a dot are left out. Each test is a run of its own: it starts with new globals, and if it stops or
crashes, the others still run. The last line has the counts. The status is 1 if a test failed, if a file does not compile or cannot be read,
or if there was no test.

## Format

`lunula fmt a.lun src/` writes these files, and the `.lun` files in these folders, in one format, and prints the name of each file that it changed.
`lunula fmt --check` writes nothing: it prints the files that differ, and its status is then 1. A second run changes nothing.

You choose the line breaks; `fmt` sets the rest:

```lisp
(defn sign [n i64] -> str         ; a form with a body, such as defn, when, let, for: 2 columns
  (cond ((< n 0) (println "neg")
                 "-")             ; a clause of cond or match: below its second element, or 1 column if there is none
        ((= n 0)
         "0")
        (else (str "+"            ; other calls: below the first argument, or 2 columns if there is none
                   (f [1 2
                       3])))))    ; in [ ]: 1 column
```

- A clause of `handle` is a form with a body: `(ask [q] k` and 2 columns.
- A macro with `& body` is a form with a body too, but only in the file that defines it.
- There is one space between two elements, and none after `(`, `[` and `'`, or before `)`, `]` and `,`. So columns inside a line are not kept.
- A comment after code stays in its column, or goes one space after the code if that is longer. A comment on the line below it, in the same column, stays there too.
- There is at most one empty line in a row, no space at the end of a line, and one newline at the end of the file.
- Strings, characters and `#| |#` comments do not change. Forms after `#_` get the same format as other code.

If a file has an open bracket, an open string or another error of this kind, `fmt` prints the place, does not change the file, and continues with
the next one. Its status is then 1.

## API reference

`lunula doc math.lun` prints a Markdown page on standard output. Put ordinary comment lines directly above a definition to document it.

```lisp
;; Return the larger of two numbers.
;; Equal arguments give the same number back.
(defn larger [a i64, b i64] -> i64
  :ensures (and (>= result a) (>= result b))
  (if (> a b) a b))
```

A blank line separates a comment from the definition. Use a line with just `;;` for a paragraph break. Comments after code and
`#| |#` blocks stay out of the page. The reference shows public functions and methods, structs, enums, type aliases, capabilities and
macros in source order. It keeps the declared contracts and capabilities, leaves out bodies and `defn-` helpers, and lists names
without documentation at the end. It reads each file on its own, without following `use` or `include` or running macros.

`lunula doc std` writes one page per `.lun` file under [docs/std](std/), including [std/core](std/core.md) and
[std/str/number](std/str/number.md). For any folder it uses `docs/<folder name>/` in the current directory and keeps the subfolders.
It skips hidden entries and symlinks, prints each page it writes, and refuses to replace files without the generated header.

From the repository root, run `make && bin/lunula doc std` to refresh the reference. `tests/all.sh doc` compares a fresh copy
with the checked-in pages and reports missing, changed and extra pages. If you rename or remove a module, review and remove
its obsolete page yourself. The generator never deletes it.

## Generics

```lisp
(defstruct (Pair A B) [first A, second B])
(defn (largest T) [a T, b T] -> T (if (> a b) a b))
(largest 1 2)                         ; inferred
((inst largest f64) 1.0 2.0)          ; spelled out
(the (Option i64) None)               ; give an expression a type
```

Each use is compiled separately for its types.

## Printing

`(str a b ...)`, `print`, `println`, `eprintln` take any mix of strings, numbers and booleans, plus
types with a `(defn show [self] -> str ...)` method.

## Contracts

`:requires` and `:ensures` take comparisons between integers, parameters, fields and lengths, joined
with `and`; `result` is the return value. They are checked at compile time and cost nothing at run
time. The same prover removes bounds and divide-by-zero checks it can justify; the others stay and
stop the program with a location. `lunula verify` shows the counts.

The prover is an abstract interpreter over the integer octagon domain (Miné): a 2n x 2n
difference-bound matrix holding constraints `±x ±y <= c`, kept strongly closed and tight, with joins,
widening and one narrowing step for loops. It follows integer locals, the lengths of containers, and fields.
43 of them fit in one run. In a larger function, each check gets the variables that it depends on, in up to 16 runs.
Constants beyond 10^15 are unknown.

It tracks sums and differences of two variables, through branches and loops, and never assumes
arithmetic did not overflow. It does not track elements of a container. When it
cannot see something, test it: `(when (> d 0) (safe-div n d))`.

**An index with a sum.** `(< (+ i 1) (.len a))` proves `(at a (+ i 1))` only if `i + 1` cannot wrap: after the largest `i64` comes the
smallest one, which is less than each length. No container is longer than 2^57, so it is sufficient that `i` is at most a length. A loop from 0 knows that:

```lisp
(defn pairs [a (Vec i64)] -> i64
  (var i 0) (var t 0)
  (while (< (+ i 1) (.len a)) (+= t (* (at a i) (at a (+ i 1)))) (inc! i))
  t)
```

For a parameter `i`, test it first: `(and (>= i 0) (< i (.len a)) (< (+ i 1) (.len a)))`. The prover does not use the limit for a container type
whose values the program reaches by an address (`as`, `raw/...`) or shares with C code, alone or inside another type, because such a length can be wrong.
The same is true for a container that an operation of an [effect](#effects) takes or gives.

**Fields.** Facts about `p.n`, `p.inner.n` and `(.len p.items)` work as for locals, if `p` is a local or a parameter:

```lisp
(defstruct Grid [n i64, cells (Vec i64)])
(defn make-grid [n i64] -> Grid
  :requires (>= n 0)
  :ensures (and (= result.n n) (= (.len result.cells) n))
  (def v (new (Vec i64)))
  (for [i 0 n] (.push v 0))
  (Grid :n n :cells v))
(defn get [g Grid, i i64] -> i64
  :requires (and (>= i 0) (< i g.n) (<= g.n (.len g.cells)))
  (at g.cells i))
```

Two names can reach one struct. So the prover forgets what it knew about a field `n` when

- the program sets `n` of another value of the same type,
- it calls a function that can set this field, also through other calls, or a function value,
- it performs an effect.

A function can say what it leaves behind: `(defn reset [g Grid] :ensures (= g.n 0) (set! g.n 0))`. This also works if it returns nothing.
There are no facts about a field that a `drop` in the same function can change, and none about a struct that the program also uses
through a `Ptr`.

**When a proof fails**, the message says what is known at this place, and which fact is missing:

```
f.lun:2:32: error[unproved_check]: cannot prove this index is below the length; test it first or add :requires
  = known:   i >= 0; (.len v) >= 0; i <= (.len v)
  = missing: (< i (.len v))
```

**Strict mode.** With `--strict` (on `check`, `verify` and `build`), an index or divisor in your code that
is not proved is a compile error instead of a runtime check. `pop`, `last`, `insert`, `remove` and
`Bytes/zeroed` must be proved valid too. Test outside data once where it enters, then state what you
know with `:requires`. Your own functions can have such a clause: `:strict-requires` is enforced only in
strict mode. Still checked while running: `assert`, `panic`, `(.pop heap)`, arenas and running out of memory.

**When a program stops** at a failed check, an `assert` or a `panic`, it shows the calls that led there, the newest first:

```
f.lun:1:39: index 7 is out of bounds for length 3
  at f.lun:1:39 in get
  at f.lun:4:12 in main
```

- `main:fn23` is a closure that was made in `main`. A value that is released at the end of a block has the place of the block.
- The code of a `handle` is on the list too, up to the function with the `handle`. After 30 lines, the list ends with `...`.
- `become` can hide a call: the new function takes the place of the old one, so the old one is not on the list.
- Functions that are inlined can hide a call too: if a function calls itself, the optimizer can copy it into itself and make a loop of it.
  Other inlined functions are still on the list.
- Under `lunula watch`, the list ends where an older version of the program called the new one.
- The list needs our own code generator. Programs that go through LLVM and wasm modules show only the first line.

## Overflow

A result of `+`, `-` or `*` that does not fit in `i64` wraps: the largest number plus 1 is the smallest one. In most programs this is a mistake.
With `--checked-arith` (on `run`, `watch`, `build`, `test`, `check` and `verify`), the program stops there and says where:

```
f.lun:1:43: the result of 9223372036854775807 + 1 does not fit in i64
```

- With `run` and `watch`, write it in front of the file name: `lunula run f.lun --checked-arith` gives it to your program.
- The prover removes a check if the result surely fits, as for an index. `lunula verify --checked-arith` adds the count: `overflow_elided=8/11`.
  `--strict` does not ask for these proofs: a sum of unknown numbers has none.
- Native programs, wasm32 modules and new versions under `lunula watch` stop at the same operation, with the same text.
- Macros and `comptime` code calculate while the compiler runs. There, such a result is a `macro_error`, and `wrap+`, `wrap-` and `wrap*` work too.
- `(- x)` is checked too. Not checked: `/` (the smallest number divided by -1 wraps), shifts, `as`, and addresses.

If you want to wrap, for example in a hash function, say it: `(wrap+ a b)`, `(wrap- a b)`, `(wrap- a)` and `(wrap* a b)` take `i64` and never stop.
Without the option they are the same as `+`, `-` and `*`. In the library, hashes, `str/to-i64`, whole numbers in `std/json` and the integers of `std/lisp` wrap, with and
without the option.

A check costs time (see the changelog for the programs in `bench/`), and a loop with a check that stays does one trip at a time. A function that calls itself
and then adds to the result, such as `(+ n (total (- n 1)))`, becomes a loop only without a check: use `wrap+`, or `become` and a parameter for the sum.

## Capabilities

`:with [pure]` or any of `fs/Read fs/Write sys/Exec sys/Args sys/Random net/Connect net/Listen ffi/Raw` limits what a
function may reach, including through everything it calls. Calling an unknown function
value counts as unknown and is refused. A `drop` counts where a value is released, and each use of a
`Ptr` needs `ffi/Raw`. Printing and reading the clock are always allowed. A
wrapper around C code can state its effect with `:performs [fs/Read]`, which is trusted.

`(defcap Db read write)` declares capabilities of your own: `Db/read`, `Db/write`, and `Db` for both. A function
needs one if it says `:performs [Db/read]`. With `:gives [Db/read]`, a function provides it to the code in its first argument.

## Effects

An effect is a set of operations without an answer. The nearest `handle` around the call gives the answer:

```lisp
(use std/effect [defeffect handle resume])
(defeffect Gen (yield [x i64]))
(defeffect Ask (ask [q str] -> i64) (stop [why str] -> never))

(defn count-to [n i64] :with [Gen]
  (for [i 0 n] (yield i)))

(handle (count-to 1000)
  (yield [x] k                          ; k is the rest of count-to
    (println x)
    (when (< x 3) (resume k))))         ; prints 0 1 2 3. Without `resume`, the rest never runs

(handle (+ (ask "a") (ask "b"))
  (return [sum] (str "sum " sum))       ; optional: what to do with the result of the body
  (ask [q] k (resume k 21))             ; the answer of `ask`
  (stop [why] _ why))                   ; the type of all clauses is the type of the `handle`
```

- `(resume k v)` gives the result of the rest of the body, with the same handler around it. Code can follow it.
  If it is the last thing in a clause, a loop of operations needs no more stack.
- `k` is a value of type `(effect/Cont A R)`: store it, give it away, resume it later. It runs at most one time;
  a second `resume` stops the program.
- An operation is a capability, `Gen/yield`, and `Gen` stands for all of its operations. `handle` provides what its clauses
  name. `main` must not need any: `unhandled_effect`.
- A clause runs outside of its `handle`, so an operation in it goes to the next handler.
- If nobody resumes `k`, its stack is freed when `k` goes out of scope, but the values that the stopped code owns are not, and
  their `drop` does not run.
- If the body never returns, give it a type: `(handle (the i64 (loop ...)) ...)`.
- Effects have no type parameters. They are not available on wasm32.
- A function that the body of a `handle` gives back runs later, without this handler. So its operations still need one: `capability_violation` or
  `unhandled_effect`. This looks at the type of the result. If the body stores such a function in a container or gives it to an operation, the
  compiler does not see it, and a call without a handler stops the program.
- To resume a `k` that comes from outside, for example from a container, counts as a call of an unknown function.
- `handle`, `resume` and the release of a `k` can release what a closure of another `handle` holds. So if a closure anywhere in the program holds
  a value whose `drop` needs a capability, they need it too.

## Memory

There is no garbage collector, and you do not write who owns a value: the compiler finds it out from the whole program.
A value goes away when its last owner does, together with everything in it:

- a local goes out of scope, on every path: also with `return`, `break` and `try!`;
- a field, an element or a global gets a new value;
- an element leaves its container (`pop`, `remove`, `clear` ...) and nobody takes it.

```lisp
(def all [(User "ann" [1 2]) (User "bob" [3])])
(set! (at all 0) (User "eve" [4]))        ; ann, her name and her Vec go away now
(def u (at all 1))                        ; u only looks at bob
(.clear all)                              ; ... but it is used below, so bob stays until the end of the scope
(println u.name)
```

- For code at the end of one scope, [`defer`](#defer) needs no type.
- A value with one owner costs nothing extra. If the program keeps a value in two places at once, the compiler gives its type a
  count of its owners, like `Rc` in Rust. Strings, enums and closures always have room for it.
- Values that own each other in a circle never go away. Make one of the references a [weak](#weak-references) one.
- `(take x)` gives a value away early; using `x` afterwards is a compile error.
- A type can define `(defn drop [self] ...)`, for example to close a file. It runs before the parts of the value go away, and you
  cannot call it. If it stores `self`, the value stays, and `drop` runs again at its next end.
- A closure that lives longer than the function that made it owns what it captures.
- A long list needs no stack to go away, but a deep chain through a `Vec` needs some for each level.
- To exchange two elements, `(.swap v i j)` is faster than two `set!`. `(.swap-remove v i)` takes an element out and fills its
  place with the last one.
- Never released: values that a stopped computation owns (see [Effects](#effects)), a value after an address inside it was stored,
  and a closure that is called with `become` and was made in the same function.

### Weak references

`(weak x)` is a reference that does not own `x`. `(.get w)` gives `(Some x)` as long as somebody owns `x`, and `None` after that.
So a tree can know the way up, and still goes away with its root:

```lisp
(defstruct Node [name str, up (Weak Node), kids (Vec Node)])
(defn node [name str] -> Node (Node name (new (Weak Node)) (new (Vec Node)))) ; (new (Weak T)) refers to nothing
(defn add [parent Node, kid Node] (set! kid.up (weak parent)) (.push parent.kids kid))
(defn path [n Node] -> str (match (.get n.up) ((Some p) (str (path p) "/" n.name)) (None n.name)))
```

- While you use what `.get` gave, it belongs to you too, so it stays.
- `x` is a struct. If a program uses `weak` with a type, each value of this type has one more word.

### Raw memory

`raw/...`, `extern` and casting to or from `Ptr` are outside these guarantees:

- `(raw/store p i x)` gives `x` to the memory. `(raw/take T p i)` gives it back, and `(raw/load T p i)` only looks at it. A type
  that keeps values behind a `Ptr` must take all of them back in its `drop`. `(raw/ref? T)` tells if `T` is a type with owners.
- `(raw/ref T p)` is the `T` at the address `p`, which somebody else owns.
- If a program makes a struct with `(as T ptr)`, it manages the memory of all values of type `T`: nothing releases them.
- C code must not `free` memory that Lunula allocated.

## Macros

A macro is a function from code to code, run by the compiler:

```lisp
(defmacro my-or [a b] `(let [t# ~a] (if t# t# ~b)))       ; t# gets a fresh name each time
(comptime (defn fact [n] (if (< n 2) 1 (* n (fact (- n 1))))))
(defmacro const-fact [n] (fact n))                          ; (const-fact 10) is just 3628800
```

The names of `comptime` belong to your program. Macros of the library do not see them, and yours do not see the helpers of the library.
In a body, a macro can expand to a `def` or a `var`, and the name is there until the end of that body.
Templates nest as in Scheme: inside an inner quasiquote, `~~x` reaches the outer level.

Compile-time code has `list cons first second last rest nth count concat map filter reduce reverse
range partition take-n drop symbol gensym str name = < + - * / % wrap+ wrap- wrap* not error read-file fields` and the usual
`if cond let do fn and or`. `(error "...")` reports at the call site. `lunula expand` shows results.

`(fields T)` tells a macro what the compiler knows about a type: a list of the type, its fields or variants, and its methods.

```lisp
(defstruct User [name str, tags (Vec str)])
(defenum Shape Dot (Circle f64))
(fields User)    ; (main/User ([name str] [tags (core/Vec str)]) ())
(fields Shape)   ; (main/Shape ((main/Shape/Dot) (main/Shape/Circle f64)) ())
(fields i64)     ; (i64 () ())

(defmacro columns [T] `[~@(map (fn [f] (str (first f))) (second (fields T)))])
(columns User)   ; ["name" "tags"]
```

- A method is `[show main/User.show]`: its name, and the function.
- You can put the names of the answer into code. They mean the same type, variant or function in each module, also without a `use`.
- A macro at the top level of a file sees only what is above it. A macro in a function sees all types, and in a generic function the types of this use.

## Derive

`derive` writes the usual methods of a struct or an enum:

```lisp
(use std/derive [derive])
(defenum Shape Dot (Circle f64) (Rect f64 f64))
(defstruct User [name str, shape Shape, boss (Option User)])
(derive Shape [= show copy json])
(derive User [= show copy json])                 ; a generic type: (derive (Pair A B) [=])

(= a b)                         ; true if all fields are equal: `=` and `!=` call the method `=`
(println a)                     ; (User :name "ann" :shape (Circle 1.5) :boss None)
(.copy a)                       ; a copy of the value and of all values in it
(.to-json a)                    ; {"name":"ann","shape":{"Circle":1.5},"boss":null}
(match (User/from-json text)    ; a (Result User str)
  ((Ok u) (println u))
  ((Err e) (eprintln e)))       ; $.shape.Circle: expected a number, got a string
```

- Fields can be `i64`, `f64`, `bool`, `str`, each type that has the same method, and `Vec`, `Map` and `Option` of these. `Vec`, `Map` and
  `Option` have the methods too: `((inst Vec/from-json User) text)`.
- If a field has another type, the error names the field. Write the method for this type by hand: `=`, `show`, `copy`, or for JSON
  `(defn write-json [self, out StringBuilder] ...)` and `(defn read-json [src str, i i64] -> (Result T str) ...)`, where the value starts
  at byte `i`. The functions `derive/read-i64`, `derive/read-str` and so on read the parts.
- `derive` stands below the type, but the types of the fields can come later. It also works for a type of another module.
- `copy` refuses a type with a `drop`: the copy would release the same thing again. Write it by hand.
- `=` and `!=` call the method `=` of a struct or an enum, derived or written by hand as `(defn = [self, other User] -> bool ...)`. So `assert=` works
  too. Without this method they are an error. An enum whose variants hold no values needs none: `=` always compares the variants.
- `=` for `f64` is as always: a value with a NaN in it is not equal to its copy.
- A value that contains itself has no end, so these methods do not come back from it.

**JSON.** A struct is an object. A variant is `"Dot"`, `{"Circle":1.5}` or `{"Rect":[1.0,2.0]}`. `None` is `null` and `(Some x)` is `x`, but
`[x]` if `x` is an `Option` too. The keys of a `(Map i64 V)` are strings with digits. NaN and the infinite numbers are the strings `"NaN"`,
`"Infinity"` and `"-Infinity"`. Each `f64` comes back exactly, also on wasm32. The text has all digits of an `i64`, but JavaScript rounds those above 2^53.

`from-json` ignores fields that the struct does not have. All others must be there, also those with an `Option`. If a field is there twice, the
first one counts; two equal keys of a `Map` are an error. An `i64` needs a number without a point or an exponent. A text can have 512 levels.

## Modules

```lisp
(use shapes)                 ; ./shapes.lun, as shapes/area
(use lib/shapes :as s)       ; s/area
(use ops [twice])            ; twice, unprefixed; macros too
```

Standard modules load on first use, no `use` needed: `str fs os proc term sys args time log bigint math json csv format toml yaml sort hash cpu crypto compress regex enc
net ui lisp hot effect url derive`. Each file in `std/` is short and is its own reference.

A JSON document gives values by name, such as `(.get-str doc "name")`. The name is the text without escapes: `"a\""` finds `{"a\"":1}`. For an
object or an array inside it, `(json/parse (.get-json doc "tags"))` makes a document of its own. [Derive](#derive) reads JSON into a struct.

`(str/to-f64 s)` gives the `f64` that is closest to the decimal number at the start of `s`, natively and on wasm32. So do `std/json` and the numbers in a program.
White space in front, a sign, `.5`, `5.` and `1e3` are allowed, and the text after the number is ignored: `"1.5 kg"` is 1.5, and `"1e"` is 1.0. `inf`, `infinity`
and `nan` are numbers too, in any case of the letters. Without a number the result is 0.0. A number that is too large gives `inf`. Do not use hexadecimal
numbers such as `0x10` or `nan(7)`: macOS and Linux use the C parser for these extensions. Windows uses the same decimal parser as wasm32.

### Command line arguments

Use the same list for parsing and help. Include the dashes in option names.

```lisp
(def specs [(args/flag "--verbose" "show each file")
            (args/option "--output" "FILE" "write here")
            (args/command "copy" "copy files") (args/command "move" "move files")])
(defn main [] :with [sys/Args]
  (match (args/read "tool" specs)
    ((Err e) (eprintln e))
    ((Ok a) (if (!= a.help "")
                (print a.help)
                (println a.command " " (str/join a.positions " ") " -> " (.get-or a.options "--output" "."))))))
```

- `args/read` skips the program name. In pure code use `(args/parse "tool" specs ["copy" "a" "--output=b"])`.
  Both give `(Result args/Parsed str)`. A misspelled option comes back in an `Err` with the nearest name by byte edit distance.
- `(.has a.options "--verbose")` tests a flag. Use `--output b` or `--output=b`. The last value wins.
  Use the equals sign for a value that looks like an option. A lone `-` and all words after `--` are positional.
- With commands, the first positional word selects one. Otherwise `a.command` is `""`. The remaining words are in `a.positions`.
- `--help` returns early with `a.help` set to `(args/help "tool" specs)`. Otherwise it is empty. Like other flags, `--help` takes no value.
  Both `--help=x` and `--help=` give `Err`. The caller decides what to print and when to exit.

### UTC and elapsed time

Both clocks are allowed with `:with [pure]`. Measure intervals with `(time/now-ns)` and `(time/ms-since start)`.
For the date use `(time/now)`, which reads whole Unix seconds from the system clock. It can go backwards.

```lisp
(defn today [] -> (Result time/Date str) :with [pure]
  (time/date (try! (time/now))))
```

| Call | Value inside `Ok` |
|---|---|
| `(time/date -1)` | A UTC `time/Date` with fields `year`, `month`, `day`, `hour`, `minute`, `second` |
| `(time/timestamp (new time/Date 1969 12 31 23 59 59))` | `-1`, one second before 1970 |
| `(time/format-iso -1)` | `"1969-12-31T23:59:59Z"` |
| `(time/parse-iso "1970-01-01T00:59:59+01:00")` | `-1` |

The UTC functions return `Err` with a message for a clock failure, invalid input or a date outside Gregorian years 1 through 9999.
ISO 8601 input takes the form `YYYY-MM-DDTHH:MM:SS` followed by `Z` or `±HH:MM`. There are no fractional seconds, leap seconds or named zones.

### Logs

```lisp
(def logger (new log/Logger log/Info log/Json))
(defn report [path str] -> (Result bool str)
  (.write logger log/Info (fn [] (str "opened " path))))
```

The minimum level includes itself. In order the levels are `log/Debug`, `log/Info`, `log/Warn` and `log/Error`. Set the minimum to
`log/Off` for silence. When `(.enabled? logger level)` is false, `.write` returns `(Ok false)` without reading the clock or calling the function.
Otherwise it prints one line to stderr and returns `(Ok true)`, or gives `Err` if the timestamp failed.
`log/Json` writes an object with `time`, `level` and `message`. If the message contains invalid UTF-8, it returns `Err` without writing any bytes.
`log/Text` separates the same fields with spaces and escapes line breaks.
Both formats use ISO 8601 UTC.

### Large integers

`(bigint/parse "-12345678901234567890")` gives a `(Result bigint/Int str)`. Give decimal digits with an optional sign.
`(str n)` writes the number without extra zeroes. Arithmetic leaves both inputs unchanged.

| Call | Result |
|---|---|
| `(bigint/add a b)`, `(bigint/sub a b)`, `(bigint/mul a b)` | The sum, difference or product |
| `(bigint/compare a b)` | `-1`, `0` or `1` for less, equal or greater. `=` and `!=` work too |
| `(bigint/div a b)`, `(bigint/mod a b)` | The quotient rounded down or the remainder, each inside `Ok` |
| `(bigint/divmod a b)` | Both in one pass, as fields `quotient` and `remainder` of a `bigint/Division` inside `Ok` |

A nonzero remainder has the divisor's sign. For example, dividing 7 by −3 gives −3 with remainder −2.
All three division functions give `Err` for a zero divisor.

### CSV, TOML and safe YAML

All three codecs work with `:with [pure]` and on wasm32. Each reader returns a `Result`. On bad input,
`(Err e)` gives a `format/Error` with `e.message`, `e.line` and `e.column`. Both positions start at 1.
A column counts bytes. A CRLF counts as one line break.

```lisp
(defn main [] :with [pure]
  (match (csv/parse "name,city\r\nAda,\"Vienna, AT\"\r\n")
    ((Ok rows) (println (at (at rows 1) 1)))
    ((Err e) (println e.line ":" e.column " " e.message)))
  (def settings (format/value "table" ""))
  (.put settings.fields "port" (format/value "integer" "8080"))
  (match (toml/write settings)
    ((Ok text) (println text))
    ((Err why) (println why))))
```

**CSV.** `(csv/parse text)` gives a `(Vec (Vec str))` on success. The first record is a row like any other.
A comma separates fields. Use double quotes around a field with a comma, line break or quote, and double
each quote within it. Spaces, empty fields and line breaks inside a quoted field survive unchanged.
The last record needs no line break. Empty input gives no records. A blank line has one empty field.

`(csv/parse-strict text)` requires the printable ASCII grammar of RFC 4180, CRLF between records and as
many fields in each record as in the first one. `csv/parse` also accepts LF, different row lengths and
arbitrary bytes in fields, including UTF-8. `(csv/write rows)` gives a `str` with CRLF after every row.
Give it at least one field per row. A zero-field row writes the same blank line as one empty field.

**Trees.** `(toml/parse text)` and `(yaml/parse text)` give a `format/Value` on success. Inspect `v.kind`,
or make a value with `(format/value kind text)`. Collections take `""` for text.

| `v.kind` | Where the data is |
|---|---|
| `"table"` | `v.fields`, an insertion-ordered `(Map str format/Value)`. Use `(.get v.fields "port")` for an `Option`. |
| `"array"` | `v.items`, a `(Vec format/Value)` |
| `"string"` | `v.text`, the decoded string |
| `"bool"`, `"integer"`, `"float"` | `v.text`, the scalar spelling. Use `str/to-i64` or `str/to-f64` when the number fits. |
| `"date-local"`, `"time-local"`, `"datetime-local"`, `"datetime"` | TOML only. `v.text` uses seconds, `T` between date and time and `Z` or an offset for `"datetime"`. |
| `"null"` | YAML only. `v.text` is `"null"`. |

`(toml/write v)` and `(yaml/write v)` return `(Result str str)`. An error describes an invalid tree,
such as an integer with nonnumeric text. Both require UTF-8, reject duplicate keys on input and limit
nesting to 64 levels below the root. They preserve the data and key order. Comments and layout are lost.

**TOML.** `toml/parse` reads TOML 1.1. `toml/parse-1-0` rejects the 1.1 extensions, including `\xHH`,
`\e`, times without seconds and multiline or trailing-comma inline tables. Both read quoted and dotted
keys, multiline strings, arrays, tables and arrays of tables. Integers must fit `i64` and come back in
decimal without a plus sign or leading zeros. Floats keep their spelling except for digit separators.
Fractional seconds keep all digits. Leap seconds are unsupported. The writer needs a table at the root
and uses TOML 1.0 syntax with quoted keys and inline tables. For caller-built scalars use the spelling
the reader returns, such as `"1.0"` for a float and `"07:30:00"` for a local time.

**YAML subset.** Start one document in column one. Use spaces to indent a block under a key or a dash.
Siblings must line up. Write `key: value` for a mapping entry and `- value` for a sequence entry.
A sequence entry may start a mapping on the same line. Use `[]` and `{}` for empty collections.
A comment starts with `#` at the start of a line or after a space.

- Keys are strings. Values may be collections or single-line scalars. Only `true`, `false`, `null` and
  numbers with JSON syntax have implicit types. For example, `yes`, `01` and `2026-07-05` are strings.
- Double a single quote inside single quotes. Double quotes allow `\"`, `\\`, `\b`, `\t`, `\n`, `\f`, `\r`,
  `\e` and Unicode scalar escapes with `\x`, `\u` or `\U` and 2, 4 or 8 hex digits. The writer quotes all
  keys and strings. Quote punctuation that can start a YAML construct, brackets, quotes and a colon
  followed by a space. Write `null` explicitly for a missing value.
- Tags, anchors, aliases, plain `<<` merge keys, directives, document markers, tabs, nonempty flow
  collections, block scalars and multiline strings are refused. A quoted `"<<"` is an ordinary key.
  There is no object construction or reference expansion.

**Reproducing the TOML fixture run.** From the repository root, with the usual test tools, run

```sh
make
suite=$(mktemp -d)
git clone https://github.com/toml-lang/toml-test.git "$suite/toml-test"
git -C "$suite/toml-test" checkout --detach 96fd088448ec0f4d9f061c730ed7854399c46faf
python3 tests/toml-test.py "$suite/toml-test"
```

At that revision the official `files-toml-1.0.0` manifest passed 208/208 valid and 509/509 invalid cases.
`files-toml-1.1.0` passed 218/218 valid and 502/502 invalid. The runner compares typed values against
the upstream JSON, checks rejection with locations, writes and rereads every valid document and compares
native and wasm32 output byte for byte. This tests the writer by round trip. It does not run the separate
upstream Go encoder harness. The regular `tests/all.sh formats` group runs offline.

### URLs

`url` follows RFC 3986 strictly. All of it is `:with [pure]` and works on wasm32.

```lisp
(defn fetch-from [text str] -> (Result str str)
  (def u (try! (url/parse text)))           ; (Err message) for a bad URL
  (when (!= u.scheme "https") (return (Err "https only")))
  (println (.host u) " " (.port u 443))     ; 443 if the URL has no port. An IPv6 host comes without [ ]
  (def next (try! (url/join u "../b?x=1"))) ; what this link means on the page u
  (Ok (str next)))                          ; and back to text
```

| | |
|---|---|
| `u.scheme` `u.path` | `str`. The scheme is `""` in a relative URL |
| `u.authority` `u.query` `u.fragment` | `(Option str)`: `None` if the URL has no `//`, `?` or `#`. `authority` is the user, the host and the port |
| `(url/encode s)` `(url/decode s)` | percent encoding for any bytes. `decode` gives `None` if a `%` has no two hex digits after it |
| `(url/parse-query q)` | `(Option (Vec url/Param))`, in order, each with `name` and `value`. `+` is a space |
| `(url/build-query [(new url/Param "q" "a&b") ...])` | `q=a%26b&...` |

- The parts stay as they were written, so `(str u)` is the text that you parsed. The scheme and the host keep their letters: use `str/lower`
  before you compare them.
- The parts stay encoded too. `/a%2Fb` is one segment with a `/` in it: use `str/split` first, then decode each segment.
- A decoded text can have any byte, also `/`, a byte 0 and line breaks. So check it before you use it as a path. A path with a byte 0 is refused.
- To build a URL, encode each piece, connect them with `str`, and give the text to `url/parse`: it checks the result.

### `cpu`

Native programs select library implementations once at startup on the machine that runs them, including after a cross-build.
`(cpu/sha256?)`, `(cpu/crc32c?)`, `(cpu/base64?)` and `(cpu/simd?)` report which paths are available.
They need no capability. On wasm32 and on other targets without these instructions, the library uses portable code.

- SHA-256 uses ARM SHA2 or x86 SHA with SSSE3. The same block function serves HMAC and PBKDF2.
- `hash/crc32c`, `hash/crc32c-str` and `(hash/crc32c-raw p n seed)` use ARM CRC or x86 SSE4.2.
  The raw form continues a previous checksum. Seeds outside the unsigned 32-bit range retain the table calculation.
- `enc/base64-encode` uses NEON or SSSE3 for full groups on inputs of at least 48 bytes. The tail, padding and decoder remain portable.
- `json/parse` can scan 16 bytes of a string at a time with NEON or SSE2. A quote, backslash or control byte returns control to the parser.

Set `LUNULA_PORTABLE=1` **when compiling** to omit the helpers and test the same program with portable library code.
For example, run `LUNULA_PORTABLE=1 bin/lunula run bench/sha256.lun`. This option leaves the general optimizer and LLVM's `--arch` setting alone.
The operations `raw/cpuid`, `raw/sha256-block`, `raw/crc32c`, `raw/base64` and `raw/json-scan` are internal to the native library.

### `crypto`

All texts, keys and results are `Bytes`. `enc/hex` and `enc/base64-encode` turn a result into text.

| Function | Result |
|---|---|
| `(crypto/sha256-bytes b)` | SHA-256, 32 bytes. `(crypto/sha256 b)` and `(crypto/sha256-str s)` give it as text in hex |
| `(crypto/hmac-sha256 key b)` | HMAC-SHA-256, 32 bytes: only who knows the key can make it |
| `(crypto/pbkdf2-sha256 password salt rounds n)` | a key of `n` bytes from a password. More rounds make it slower to guess the password |
| `(crypto/random-bytes n)` | `n` random bytes for keys, salts and tokens. It needs the capability `sys/Random` |
| `(crypto/equal? a b)` | are two secrets equal? In constant time |
| `(crypto/sha1-bytes b)`, `(crypto/md5-bytes b)` | SHA-1, 20 bytes, and MD5, 16 bytes. **Not safe** |

- `random-bytes` reads from the operating system (`getentropy`). If the system cannot give the bytes, the program stops. There is no
  weaker source. A wasm module imports `env.getentropy`: `0` means that all bytes are there.
- Use `equal?` for a password hash, a token or an HMAC. A comparison that stops at the first difference tells an attacker how many
  bytes are right. The time of `equal?` depends on the lengths only: if they are different, it returns `false`
  at once, so an attacker can learn the length, but never the content. wasm has no such promise, because its engine compiles the code again.
- **SHA-1 and MD5 are not safe.** Anybody can make two texts with the same result. They are here only for old protocols and
  file formats that need them, for example the handshake of WebSocket. Never use them for a signature, a password or a check against an attacker.

### `compress`

DEFLATE (RFC 1951), zlib (RFC 1950) and gzip (RFC 1952). All of it is `:with [pure]` and works on wasm32.

```lisp
(defn page [body Bytes] -> (Result str str) :with [pure]
  (def text (try! (compress/gzip-decode body 10000000))) ; at most 10 MB of text
  (Ok (.to-str text)))
```

| Function | Result |
|---|---|
| `(compress/gzip-encode b)` `(compress/zlib-encode b)` `(compress/deflate-encode b)` | the compressed `Bytes` |
| `(compress/gzip-decode b limit)` `(compress/zlib-decode b limit)` `(compress/deflate-decode b limit)` | `(Result Bytes str)`: the content, or what is wrong |

- `limit` is the largest content in bytes that you accept. It is tested before the output grows, so a small file cannot fill the memory. Content of
  exactly `limit` bytes is good. An empty content needs only the limit 0.
- `b` must be one complete stream. Empty or cut data, a wrong checksum or length, and bytes after the end are errors. You never get a part of the content.
- gzip data can have several members. Their contents follow one another and share the limit. The name, the time, the comment and the extra
  field are skipped. A checksum of the header is compared. Zero bytes as padding after the last member are an error too.
- `deflate-*` has no header and no checksum, so a damaged stream can give a wrong content without an error. In HTTP, `Content-Encoding: deflate` means zlib.
- The encoders have one level, near level 6 of `gzip`. Content that cannot be made shorter grows by 5 bytes for each 32 KB, and the header.
  Equal content gives equal bytes: gzip data has no name and no time.
- All of the input and the output is in memory. There is no streaming, and a zlib stream with a preset dictionary is refused.

### `regex`

Search text with patterns. All of it is `:with [pure]` and works on wasm32.

```lisp
(defn mails [text str] -> (Result i64 regex/Error) :with [pure]
  (def re (try! (regex/compile "(\\w+)@(\\w+)(\\.\\w+)?")))  ; in a string, \\ is one \
  (each [m (.find-all re text)]
    (println m " at byte " (.start m 0))                   ; ann@home at byte 4
    (match (.group m 3)
      ((Some end) (println "ends with " end))
      (None (println "has no ending"))))
  (Ok (.len (.split re text))))
```

| Call | Result |
|---|---|
| `(regex/compile pattern)` | `(Result regex/Regex regex/Error)`. Do it once, and use the result for many texts |
| `(.test re text)` | `bool`: is there a match? |
| `(.find re text)` | `(Option regex/Match)`: the first match |
| `(.find-all re text)` | `(Vec regex/Match)`: all matches, which do not overlap |
| `(.replace re text with)` | `str` with the text `with` in the place of each match. `$1` and `\1` in it are normal text |
| `(.split re text)` | `(Vec str)`: the pieces between the matches, always one more than there are matches |
| `(str m)` | the text of a match |
| `(.group m k)` | `(Option str)`: the text of group `k`. Group 0 is the whole match |
| `(.start m k)` `(.end m k)` | the first byte of group `k`, and the byte after its last one, from 0. Both are -1 if the match did not use the group |
| `(.groups m)` | the number of groups, with group 0. A larger `k` stops the program |
| `e.pos` `e.message` | what is wrong with a pattern, and the byte of the pattern where it is, from 0. `(str e)` has both |

| Pattern | Matches |
|---|---|
| `a` `\.` | this character. `\` in front of punctuation takes away its meaning. `\n` `\r` `\t` `\x41` are bytes |
| `.` | each byte but a line break |
| `[a-z_]` `[^a-z]` | one byte of a class, or one that is not in it. To put in `]`, `\` or a first `^`, write `\` in front of it |
| `\d` `\w` `\s` | a digit, one of `A-Za-z0-9_`, white space. `\D` `\W` `\S`: each other byte. They work in `[ ]` too |
| `(a)` | a group. They have numbers from 1, in the order of their `(` |
| `a\|b` | `a`, or else `b` |
| `a*` `a+` `a?` `a{2}` `a{2,}` `a{2,5}` | 0 or more, 1 or more, 0 or 1, exactly 2, 2 or more, 2 to 5 |
| `^` `$` | the start and the end of the text, not of a line |

- **Time.** It grows in proportion to the length of the text, whatever the pattern is: `(a+)+b` needs no more time for a text without a `b`. So there are no references
  to earlier groups, such as `\1`. The time also grows with the size of the pattern, where `a{100}` counts as 100 letters. So patterns from outside can be slow, but not by surprise.
- **Which match.** The one that starts first. From there, the first choice that fits wins and not the longest: `a|ab` finds `a` in `ab`. Repeats take as much as
  they can, and there are no lazy ones.
- **Groups.** A group that the match did not use is `None`, and one that matched no text is `(Some "")`: `(a)?(b?)` has both on an empty text. A group
  in a repeat has the text of its last round. Each round keeps the other groups: `((a)|b)*` on `ab` gives `b` and `a`.
- **Empty rounds.** A round of a repeat that is not necessary must match some text, or it does not count: `(|a)*` finds `aa`. The necessary rounds, such as the first one of `+`, can be empty.
- **Empty matches.** The next search starts where the last match ended, or one byte later if it was empty. So `a*` finds `a`, and then two empty texts, in `ab`.
- **Bytes.** Patterns see bytes, like `str`. A letter outside ASCII is one part for a repeat: `é+` works. But `.` takes one byte of it, and a class refuses it: write `(é|è)`.
- **Limits.** 100 groups, 1000 in `{ }`, and 10,000 steps in a pattern after all its repeats are written out. More is an error and not a slow search.
- **Memory.** `test` and `find` need an amount that depends only on the pattern. `find-all`, `replace` and `split` also need memory in proportion to the text:
  a table of 8 bytes for each byte of it while they work, and the result. Many short matches make a large result, because `find-all` makes an object with the
  places of all groups for each match, and `split` a string for each piece. For a long text with a few interesting places, `find` is cheaper.

## Windows x86-64

`lunula build --target windows-x86_64 examples/hello.lun` writes `hello.exe` on any supported host.
On Windows, `build` selects this target by default. The native generator and PE linker run inside Lunula.
Neither needs a Windows SDK, an import library or an external linker. Use `-o` to supply the full output name.
`run`, `test` and `watch` run on the host system. DLLs built with `--hot` export `lunula_hot` for the watch runner.

`sys/host` gives `"windows-x86_64"`. Arguments, environment variables and paths use UTF-8 in Lunula.
Files and standard streams use binary mode, so a newline stays one byte. `fs/real-path` uses forward slashes.
Creating a symbolic link needs Developer Mode or the Windows privilege for symbolic links.
`time/now-ns` uses the performance counter. `sys/child-max-rss` reports the peak working set in KiB.
`sys/exec` runs a command through cmd.exe. Use `proc/exec` or `proc/start` for an argument list.
Windows resolves a bare program name with the `.exe` extension. It passes the executable path separately from
the quoted arguments. Only `.exe` and `.com` images are accepted, including after resolving a link.
Batch files (`.cmd` and `.bat`) are refused. Both `.stop` and `.kill` terminate the child on Windows.
File operations translate system errors to C error numbers, including 2 for a missing path,
13 for denied access and 17 for an existing file. An unrecognized error becomes 5 (I/O error).

`term/size` reports the visible console window. `term/keys` reads Unicode input and common navigation keys,
including modified arrows, and restores the input mode on normal exit or panic. A redirected input
stream has no console mode. Use `fs/stdin` for pipes. Console key events do not cover every terminal escape sequence.

Native Windows code has no structured exception unwind tables. Keep exceptions inside their originating
runtime and return errors across callbacks. Effects switch to library-managed stacks with a protected edge.
These stacks have a fixed size and the Windows thread's stack bounds do not follow the switch.
Avoid foreign calls that rely on those bounds or unwind through a suspended fiber.

`net` uses Winsock for TCP and local AF_UNIX sockets. When a local connection fails, `net/connect-unix` distinguishes
a missing socket path from a socket whose listener has closed. A socket number belongs to the library and is distinct
from a file descriptor. On Windows `os/poll` currently accepts sockets only. Local socket paths may contain
up to 107 UTF-8 bytes. `watch` uses a separate DLL for each edit, so existing closures can still call old code.

## Files, programs and the terminal

These functions give a `Result` with an `os/Error`: `e.code` is the number of the C library, and `(str e)` a text such as
`cannot list x: No such file or directory`. A function without a value gives `(Ok true)`. They work on macOS, Linux and Windows. On wasm32, a
program that uses one does not compile.

A path, host, variable, command or program argument with a byte 0 is refused, because C would end it there and open something else: the function
fails as for a missing one (`false`, `""`, `-1`, `127` from `sys/exec`), or its `Err` ends with `the name has a byte 0` (for an argument of a
program, `an argument has a byte 0`).

| Function | Result | Needs |
|---|---|---|
| `(fs/read-into path b)` | adds the file to the `Bytes` `b`. A `bool`: `false` for a folder, and for a file that is missing or cannot be read to its end. So you can tell it from an empty file, for which `fs/read-text` gives `""` too. Also on wasm32 | `fs/Read` |
| `(fs/list path)` | the names in a folder, sorted | `fs/Read` |
| `(fs/info path)`, `(fs/link-info path)` | `kind` (`fs/File`, `fs/Folder`, `fs/Link`, `fs/Other`), `size`, and `modified` in nanoseconds since 1970; `link-info` does not follow a link | `fs/Read` |
| `(fs/same-file a b)` | a `bool`: do two paths lead to one file? For example through a link, a hard link, or other letters on macOS. `false` if a file is missing. Also on wasm32, but there it does not find hard links | `fs/Read` |
| `(fs/is-device path)` | a `bool`: does the path lead to a character device, such as a terminal or `/dev/null`? Writing there replaces nothing. `false` for a file, a folder, a pipe, and a missing path. On wasm32 it compiles, but is always `false` | `fs/Read` |
| `(fs/write-temp start end text)` | the path of a new file `start??????end` with this text that only you can read, or `""` after an error. Remove it when you are done. Not on wasm32 | `fs/Write` |
| `(fs/cwd)`, `(fs/read-link path)` | the current folder; the target of a link | `fs/Read` |
| `(fs/make-folder path)`, `(fs/remove path)`, `(fs/rename from to)` | `remove` takes a file, a link or an empty folder; `rename` replaces a file `to` | `fs/Write` |
| `(fs/link target path)`, `(fs/set-cwd path)` | makes a symbolic link; changes the current folder | `fs/Write` |
| `(proc/run args input)` | runs a program to its end: `status`, `out`, `err` | `sys/Exec` |
| `(proc/exec args)` | the same with the input and output of this program; gives the status | `sys/Exec` |
| `(proc/start args)` | a `Proc` that runs at the same time, see below | `sys/Exec` |
| `(term/keys)`, `(term/size)` | one key at a time, see below; `cols` and `rows` of the window | `fs/Read` |
| `(os/poll read write ms)` | waits until one of these files or sockets can be read or written: the lists `read` and `write` of the ready ones. Both are empty after `ms` milliseconds; below 0 there is no limit | `fs/Read` |

```lisp
(match (proc/run ["grep" "-c" word file] "")          ; a list of arguments and no shell: any file name is safe
  ((Ok o) (println o.out))
  ((Err e) (println e)))                              ; it did not start

(def p (try! (proc/start ["sort"])))
(try! (.write p "b\na\n"))
(.end-input p)                                        ; sort sees the end of its input
(println (try! (.read p)))                            ; the next piece of output; "" at the end
(println (try! (.wait p)))                            ; the exit status, or 128 + signal
```

- The program is searched in `PATH`. `(.stop p)` asks it to stop, `(.kill p)` stops it, and `(.errors p)` gives what it wrote to stderr.
- `write` and `wait` keep the output that comes in the meantime for `read`, so a full pipe never blocks both programs. If you use
  `os/poll` with `p.out`, first look at `p.got`: it holds this output.
- When a `Proc` goes away, its pipes are closed. A program that still runs then is killed.

```lisp
(def t (try! (term/keys)))                            ; from now on, keys come without Enter and are not shown
(def k (try! (.read t)))                              ; "a", "\n", "é", or "\x1b[A" for the arrow up; "" at the end of input
```

When `t` goes away, also after an early `return`, and when the program ends or panics, the terminal gets its old mode back.

### Lines

A reader takes its input in blocks and gives it line by line:

```lisp
(defn count [word str] -> (Result i64 os/Error) :with [fs/Read]
  (def in (fs/stdin))                                  ; or (try! (fs/reader path)) for a file
  (var n 0)
  (while true
    (match (try! (.line in))
      ((Some l) (when (str/contains l word) (inc! n)))
      (None (return (Ok n))))))                        ; the end of the input
```

| Function | Result | Needs |
|---|---|---|
| `(fs/stdin)` | the `fs/Reader` of the input of the program, always the same one | `fs/Read` |
| `(fs/reader path)` | `(Result fs/Reader os/Error)`: opens a file | `fs/Read` |
| `(net/reader socket)` | a `net/Reader` for a [connection](#network) | `net/Connect` |
| `(.line r)` | `(Result (Option str) os/Error)`: the next line, or `None` at the end | as its reader |
| `(.line-max r n)` | the same for a line of at most `n` bytes. `.line` takes 16777216 | as its reader |
| `(.bytes r n)` | `(Result Bytes os/Error)`: exactly `n` bytes | as its reader |

- A line ends with `\n` or `\r\n`, and the text does not have this end. A `\r` in any other place stays in the text, also one at the end of
  the input. The last line needs no `\n`. An empty line is `(Some "")`. A byte 0 is a byte like any other.
- A line comes as soon as it is complete, also on a terminal, or if the other side of a pipe or a connection stays open. Before the reader waits,
  it writes what the program printed.
- A failed read is an `Err`, and never the end. If a line is too long, `e.code` is `os/EMSGSIZE`. If the input ends before `n` bytes, it is `os/ENODATA`. After
  an `Err`, all bytes that came are still in the reader: the next call starts at the same place, for example with a larger limit.
- For input from outside, give `.line-max` a small limit: a line without an end then needs little memory.
- After the end, the next call asks the system again. So it finds what was added to a file.
- A reader from `fs/reader` closes its file when it goes away. The input stays open, and so does a connection: use `net/close`.
- The reader takes more than one line from the system. What reads the same input in another way does not see these bytes: `sys/read-line`, `term/keys`,
  a program that you start, `net/recv`, or a second `net/reader` of the same connection. `sys/read-line` takes no byte too many, but it is slow: one
  system call for each byte.
- To wait with `os/poll`, use `r.fd`. First look if `(< r.from r.end)`: then there are bytes that came already.
- On wasm32, a program that opens or reads with a reader does not compile.

## Network

`std/net` has blocking sockets: TCP, and Unix sockets, which connect programs on one computer through a file. A socket is a number.

```lisp
(defn serve-once [] -> (Result i64 str) :with [net/Listen net/Connect]
  (def server (try! (net/listen "127.0.0.1" 0)))   ; port 0: the system takes a free one
  (println (.or-else (net/port server) 0))         ; its number
  (def client (try! (net/accept server)))          ; waits for a client
  (def size (try! (net/recv-exact client 4)))      ; exactly 4 bytes, or an Err
  (net/send client "thanks")                       ; false if the client is gone
  (net/close client) (net/close server)
  (Ok size.len))
```

| Function | Result | Needs |
|---|---|---|
| `(net/listen host port)`, `(net/listen-unix path)` | `(Result i64 str)`: a socket that listens | `net/Listen` |
| `(net/accept socket)` | `(Result i64 str)`: the connection to the next client | `net/Listen` |
| `(net/port socket)` | `(Option i64)`: the port of a TCP socket | `net/Listen` |
| `(net/connect host port)` | `i64`: a connection, or -1 | `net/Connect` |
| `(net/connect-unix path)` | `(Result i64 str)`: a connection | `net/Connect` |
| `(net/send socket s)` | `bool`: false if the peer is gone | `net/Connect` |
| `(net/recv socket max)` | `Bytes`: what is there, at most `max` bytes; empty at the end of the connection | `net/Connect` |
| `(net/recv-exact socket n)` | `(Result Bytes str)`: `n` bytes, or an `Err` if the connection ends before | `net/Connect` |
| `(net/reader socket)` | a reader that gives [lines](#lines) and exact numbers of bytes | `net/Connect` |
| `(net/close socket)` | nothing. It closes only a socket | `net/Connect` |

- The host of `net/listen` has no default, because it says who can connect: `"127.0.0.1"` is only programs on this computer, and `"0.0.0.0"`
  or `"::"` is everybody who can reach it. So you see in the code that a port is open to the network.
- `net/Listen` opens a port and accepts clients. To talk to them, a server needs `net/Connect` too.
- `net/listen-unix` makes the file `path` and needs no `fs/Write`. If there is already a file, it gives an error. The file stays after
  `net/close`: use `fs/remove` before you listen again.
- A number that is no socket, such as the `fd` of a file reader or a pipe, stays as it is: `net/close` does nothing, `net/send` gives `false` (but
  `true` for an empty text), `net/recv` gives empty `Bytes`, and `net/recv-exact` an `Err`. They read and write nothing. `os/poll` takes files and
  sockets: it only waits, and needs `fs/Read`.
- A program is single-threaded, so a server talks to one client after the other.

## Hot reload

`lunula watch app.lun` compiles the program, runs it, and swaps new code into the running process each
time you save the file or a module it uses. Building happens in the background, so the program does not
pause. A build that fails changes nothing.

```lisp
(var frames 0)                          ; survives reloads
(def COLORS ["red" "blue"])             ; takes its new value
(defn main [] (println "runs once"))
(defn tick [] (inc! frames))            ; called about every 10 ms; may return false to stop
```

A program with its own loop calls `(hot/poll)` in it instead of defining `tick`; in normal builds that
does nothing. With neither, `main` runs again after each change.

- `var` keeps its value even if you edit its initial value. `def` is updated.
- Code already running, and closures it stored, call the new version of a function only if its types,
  contracts, capabilities and use of memory are unchanged. Otherwise they keep the old one, and a
  message says so. New code always uses new versions.
- Changing the fields of a struct or enum restarts the program and loses its state, because existing
  objects have the old layout. So does the first `as` or `raw/load` that makes such a type from a `Ptr`: from then on, its values can be null.
  And so does the first address or C function that can change the length of a type of container.
- A crash stops the program; it starts again after the next save.
- Old versions stay loaded, all values are counted, and `become` does not release what it passes on, so use it for
  development. It needs a system with `dlopen`, and does not apply to wasm32.

## C and WebAssembly

```lisp
(extern getpid [] -> i32)
(extern (c-puts "puts") [Ptr] -> i32)          ; rename; `&` at the end of the args means variadic
(c-puts (core/cstr "hi"))
```

### Shared libraries

Without a library name, `extern` finds only functions of the C library. `:from` at the end names another library:

```lisp
(extern (sqlite-version "sqlite3_libversion") [] -> Ptr :from "libsqlite3")
(defn main [] (println (sys/from-c (sqlite-version))))
```

- `"libsqlite3"` is the file `libsqlite3.dylib` on macOS, `libsqlite3.so` on Linux and `libsqlite3.dll` on Windows. A name with a dot or a slash is used as it is:
  `"libsqlite3.so.0"`, `"./build/libmine.dylib"`. The system looks for the file as `dlopen` does.
- The program loads the library at the first call of a function from it, not when it starts. So a program runs on a system without the
  library if it does not call it. For a different file on each system, write two `extern`s and select one with `(sys/host)`.
- If the library or the function is missing, that call stops the program. The message has the place of the call, both names, and the reason that
  the system gives.
- The name of a library or of a C function cannot have a byte 0, because C ends the name there. It is an error also if nobody calls the function.
- Such a function needs `ffi/Raw`, as each `extern` does. `lunula audit` lists the libraries of a program and the functions from them.
- wasm32 has no shared libraries: such a call is a compile error there. Put it into `(if-target wasm32 other-code (call))`.

### Functions that C calls

Some C functions take the address of a function and call it. `(raw/callback f [types] -> type)` gives this address, as a `Ptr`. The types are the
ones of C, as in an `extern`:

```lisp
(extern qsort [Ptr i64 i64 Ptr])
(defn up [a Ptr, b Ptr] -> i64 (- (raw/load i64 a 0) (raw/load i64 b 0)))

(extern signal [i32 Ptr] -> Ptr)
(extern raise [i32] -> i32)
(var alarms 0)
(defn on-alarm [n i64] (set! alarms (+ alarms 1)))

(defn main []
  (def v [5 3 9])
  (qsort v.data (.len v) 8 (raw/callback up [Ptr Ptr] -> i32))
  (println (at v 0))                                       ; 3
  (signal 14 (raw/callback on-alarm [i32]))
  (raise 14)
  (println alarms))                                        ; 1
```

- `f` is the name of a function. A closure is refused, because C cannot keep what it captures. C often has a `void *` for this: give it an address.
- Each type is `i64`, `i32`, `f64` or `Ptr`. Where C has an `int`, write `i32` here and `i64` in `f`. Leave out `-> type` if C expects no result.
  C reads only the lower half of a result `i32`. There can be at most 6 integers and addresses, and 8 `f64`.
- The address stays valid until the program ends. In a hot build, C then calls the new version of `f`, with the same rules as for a closure.
- It needs `ffi/Raw`, and the capabilities of `f` count where the callback is made. The compiler does not check that the types are the ones that C uses.
- A handler for a signal can run between any two instructions, also in the middle of `malloc`. So let it only change a number in a `var` that no
  index depends on: no text, no container, no output.
- `(as Ptr f)` is the address of a closure and not of its code. Do not read the code out of it for C: the code gets the closure as its first
  argument, and on x86-64 it also changes the stack of its caller.
- wasm32 has no C: there, `raw/callback` is a compile error. Export a public function for the host.

### Native builds

`lunula build program.lun -o program` selects the host by default. On Linux x86-64 and ARM64,
macOS ARM64 and [Windows x86-64](#windows-x86-64), Lunula writes the executable itself. The same generator builds the shared
libraries for `lunula watch`. Native builds need no assembler, linker or C compiler after bootstrap.
With an empty `PATH`, the CLI still uses standard system utilities for file operations such as
formatting and temporary directory cleanup. Programs launched with `run` inherit the caller's `PATH`.

`lunula build --target linux-x86_64 program.lun -o program` also works from another host.
It selects the `native` and `linux` branches of `if-target` and writes a position-independent
ELF for the System V ABI with SSE2. The same [standalone rules](#linux-executables) apply.
For dynamically linked programs the target machine supplies the glibc loader at
`/lib64/ld-linux-x86-64.so.2`, libc, libm and libdl. Use `--target native` for the host.

Set `LUNULA_BACKEND=llvm` to compare host builds through clang on macOS or Linux, or `LUNULA_BACKEND=own` to
require the built-in backend. Windows requires the built-in backend. An unsupported host otherwise uses LLVM. Cross builds through LLVM
are refused. `--arch native` affects LLVM builds only.

### WebAssembly

With `--target wasm32`, public functions become exports (`days-in-month` is `days_in_month`). i64s
are BigInts in JavaScript. A module imports `env.lunula_write` for its output, `env.lunula_dom` if it uses `ui`, `env.lunula_random` if it
uses a `Map` or `std/lisp`, and each `extern` that it calls. `lunula_random` takes nothing and gives 64 random bits:
`() => crypto.getRandomValues(new BigInt64Array(1))[0]`. Each instance calls it two times for the secret of its `Map`s, often before the host has the
memory of the module. If it gives the same number two times, the module stops. There is no weaker source. A failure prints its message and then traps. Floats print with up to 9 decimals.
`web/host.js` is a ready browser host, and `web/app.html` is a page for it.

`(if-target wasm32 a b)` compiles only `a` for wasm32, and only `b` for other targets. In place of `wasm32`, `darwin`, `linux` and `windows` name
the system of a native build. `x86_64` selects that native architecture. `accelerated` selects builds that include the library's CPU dispatch. The running program checks each instruction set separately.

The functions of `fs` and `sys` that are not in the table of [files and programs](#files-programs-and-the-terminal), and all of `net`, call C
functions, so a host must have these. `web/lunula.js` has the ones for `fs`, with files that live in
memory. The [tutorial](TUTORIAL.md) uses it to run programs, and the compiler itself, in a browser.
