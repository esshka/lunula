# std/lisp: the dynamic Lisp

Lunula itself is typed and compiled. `std/lisp` is a dynamic Lisp (a Scheme dialect) that runs inside
a compiled program, for scripting, a REPL and code that changes while the program runs.

## bin/lisp

```sh
bin/lisp                     # REPL
bin/lisp file.scm            # run a file
bin/lisp --watch file.scm    # run it, keep a REPL on the live program, reload on save
```

With `--watch`, `(tick)` is called about every 10 ms if the file defines it. Redefining a function takes
effect on its next call; data survives. Use `defonce` for state that a reload must not reset:

```scheme
(defonce count 0)
(define (tick) (set! count (+ count 1)))
```

A file with a syntax error is not applied at all. If an error happens while a file is running, the
definitions above it have already taken effect.

## Embedding

```lisp
(def l (new lisp/Lisp))
(.bind l "area" (fn [l lisp/Lisp, args i64] -> i64            ; native function for scripts
  (.float l (* (.to-f64 l (.nth l args 0)) (.to-f64 l (.nth l args 1))))))
(match (.run l "(area 3 4)") ((Ok v) (println (.show l v))) ((Err e) (println e)))
(.call l (.lookup l "price") args)                            ; call a Lisp function
(.limit l 100000 50000)                                       ; steps per call, live cells
```

Scripts can print, but reach files, network and processes only through what you `.bind`. It also
works on wasm32. See `examples/embed_lisp.lun`.

Values are handles into the interpreter's heap. A result is valid until the next `.run`, `.eval` or
`.call`; `.keep` holds it longer.

## Language

`quote quasiquote` (nested correctly) `if cond case and or when unless define set! lambda let` (also
named) `let* letrec begin while defmacro defonce`, rest arguments as `(a . r)` or `(a & r)`, `eval`,
`apply`, `read-string`, full `call/cc`, `(try thunk handler)`, `raise`, `error`, `gensym`.
Only `#f` is false.

Tail calls are free, deep recursion cannot overflow the native stack, and memory is garbage
collected. Integers are 64-bit and wrap; `(/ 1 2)` is `0.5`.

Not included: vectors, characters, ports, `dynamic-wind`, hygienic `syntax-rules`, big and exact
rational numbers.

It is an interpreter: `(fib 27)` takes about 0.1 s, roughly 5 times slower than Python here. Put hot
loops in native functions and `.bind` them.
