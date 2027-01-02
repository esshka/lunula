# Error codes

Each compile error has a code: `file.lun:3:5: error[type_mismatch]: ...`. This page shows, for each code, a small
program that gives the error, and one way to fix it. `tests/errors.py` compiles all of them.

## Reading the source

### `syntax`

The text is not a correct form: a bracket is missing, or a form does not have the parts that it needs.
The message says what was expected.

```lisp
(defn main []
  (println "hi")
```

```lisp
(defn main []
  (println "hi"))
```

### `literal_out_of_range`

An integer must fit in 64 bits with a sign. For larger numbers, use an `f64`.

```lisp
(def BIG 9223372036854775808)
```

```lisp
(def BIG 9223372036854775808.0)
```

## Names and modules

### `undefined_variable`

No local, parameter, `def` or `var` has this name.

```lisp
(defn area [r f64] -> f64 (* PI r r))
```

```lisp
(def PI 3.141592653589793)
(defn area [r f64] -> f64 (* PI r r))
```

### `undefined_function`

No function, macro or built-in form has this name. Functions of a module need its prefix: `str/len`.

```lisp
(defn main [] (printline "hi"))
```

```lisp
(defn main [] (println "hi"))
```

### `undefined_type`

No struct, enum or alias has this name.

```lisp
(defn area [s Square] -> i64 9)
```

```lisp
(defstruct Square [side i64])
(defn area [s Square] -> i64 (* s.side s.side))
```

### `undefined_symbol`

The module does not have the name in the list of `use`.

```lisp
(use std/sort [ascending])
(defn main [] (def v [3 1 2]) (ascending v))
```

```lisp
(use std/sort [asc])
(defn main [] (def v [3 1 2]) (asc v))
```

### `module_not_found`

`(use shapes)` looks for `shapes.lun` in the folder of the file. Modules of the library load without `use`.
You get this error also if `shapes.lun` is a folder or you have no permission to read it, and for the file of an `include`. The message has the reason.

```lisp
(use maths)
(defn root [] -> f64 (maths/sqrt 2.0))
```

```lisp
(defn root [] -> f64 (math/sqrt 2.0))
```

### `circular_include`

A file includes itself, directly or through other files. `include` puts the text of a file in place, so this has no end.
Two modules can `use` each other.

```lisp
(include "p.lun")
(defn main [] (println "this file is p.lun"))
```

```lisp
(defn main [] (println "this file is p.lun"))
```

### `duplicate_definition`

A module can define a name only one time.

```lisp
(defn size [] -> i64 1)
(defn size [n i64] -> i64 n)
```

```lisp
(defn size [] -> i64 1)
(defn size-of [n i64] -> i64 n)
```

### `private_symbol`

`defn-` makes a function private to its module, and each `var` of the library is private too. Use a public function.

```lisp
(defn main [] (println (.len (enc/make-rev))))
```

```lisp
(defn main [] (println (enc/hex (Bytes/zeroed 4))))
```

### `circular_global`

The value of a global needs the global itself.

```lisp
(def WIDTH (* HEIGHT 2))
(def HEIGHT (+ WIDTH 1))
```

```lisp
(def WIDTH 20)
(def HEIGHT (+ WIDTH 1))
```

## Types

### `type_mismatch`

A value has a different type than its place needs. Nothing converts implicitly: use `as`. To compare two structs, give the type
the method `=`, for example with [`derive`](LANGUAGE.md#derive).

```lisp
(defn half [n i64] -> f64 (* n 0.5))
```

```lisp
(defn half [n i64] -> f64 (* (as f64 n) 0.5))
```

### `type_arity`

A generic type has too few or too many type arguments.

```lisp
(defn count-all [m (Map str)] -> i64 (.len m))
```

```lisp
(defn count-all [m (Map str i64)] -> i64 (.len m))
```

### `cannot_infer`

Nothing tells the compiler which type to use. Write the type.

```lisp
(defn main [] (def names []) (.push names "ann"))
```

```lisp
(defn main [] (def names (new (Vec str))) (.push names "ann"))
```

### `not_callable`

The first item of a form is called, and this one is not a function. Remove the brackets to read a value.

```lisp
(def LIMIT 10)
(defn limit [] -> i64 (LIMIT))
```

```lisp
(def LIMIT 10)
(defn limit [] -> i64 LIMIT)
```

### `arity_mismatch`

A call has too few or too many arguments.

```lisp
(defn add [a i64, b i64] -> i64 (+ a b))
(defn main [] (println (add 1)))
```

```lisp
(defn add [a i64, b i64] -> i64 (+ a b))
(defn main [] (println (add 1 2)))
```

## Structs

### `unknown_field`

The type has no field or method with this name.

```lisp
(defstruct Point [x i64, y i64])
(defn depth [p Point] -> i64 p.z)
```

```lisp
(defstruct Point [x i64, y i64])
(defn depth [p Point] -> i64 p.y)
```

### `unknown_method`

The type has no method with this name. The file of the type in `std/` lists its methods.

```lisp
(defn main [] (def v [1 2]) (.append v 3))
```

```lisp
(defn main [] (def v [1 2]) (.push v 3))
```

### `missing_field`

A new struct needs a value for each field.

```lisp
(defstruct Point [x i64, y i64])
(defn start [] -> Point (Point :x 1))
```

```lisp
(defstruct Point [x i64, y i64])
(defn start [] -> Point (Point :x 1 :y 0))
```

### `duplicate_field`

A new struct gets a field two times.

```lisp
(defstruct Point [x i64, y i64])
(defn start [] -> Point (Point :x 1 :x 2))
```

```lisp
(defstruct Point [x i64, y i64])
(defn start [] -> Point (Point :x 1 :y 2))
```

### `private_field`

You can read the fields of library types, but not change them. Use a method.

```lisp
(defn main [] (def v [1 2 3]) (set! (.len v) 0))
```

```lisp
(defn main [] (def v [1 2 3]) (.clear v))
```

## Enums and `match`

### `unknown_variant`

The enum has no variant with this name.

```lisp
(defenum Light Red Green)
(defn go [l Light] -> bool (match l (Red false) (Blue true)))
```

```lisp
(defenum Light Red Green)
(defn go [l Light] -> bool (match l (Red false) (Green true)))
```

### `non_exhaustive_match`

A `match` must cover each variant. On numbers and strings, it must end with `_`.

```lisp
(defenum Light Red Green)
(defn go [l Light] -> bool (match l (Red false)))
```

```lisp
(defenum Light Red Green)
(defn go [l Light] -> bool (match l (Red false) (_ true)))
```

### `unreachable_arm`

An earlier arm already covers this case.

```lisp
(defenum Light Red Green)
(defn go [l Light] -> bool (match l (_ false) (Green true)))
```

```lisp
(defenum Light Red Green)
(defn go [l Light] -> bool (match l (Green true) (_ false)))
```

### `unused_result`

A `Result` says if something failed. If nobody looks at it, the error is lost. Handle it with `match`, or give it to your caller with `try!`.
If the error does not matter, write `(ignore (save))`.

```lisp
(defn save [] -> (Result i64 str) (Err "disk full"))
(defn main [] (save) (println "all good"))
```

```lisp
(defn save [] -> (Result i64 str) (Err "disk full"))
(defn main []
  (match (save) ((Ok _) (println "all good")) ((Err e) (println "not saved: " e)))
  (ignore (save)))
```

## Change and memory

### `immutable_assign`

`def`, `let` and loop names do not change. Use `var` or `mut`. A closure gets a copy, so it cannot change a
local outside it.

```lisp
(defn main [] (def n 1) (set! n 2))
```

```lisp
(defn main [] (var n 1) (set! n 2))
```

### `invalid_assign`

`set!` needs a place: a name, a field, or `(at v i)`.

```lisp
(defn main [] (var n 1) (set! (+ n 1) 5))
```

```lisp
(defn main [] (var n 1) (set! n 5))
```

### `use_after_move`

`take` gave the value away, so the name is empty after it. The code of a `defer` runs at the end of its scope, so a local that it uses
cannot be given away in that scope.

```lisp
(defn total [v (Vec i64)] -> i64 (.len v))
(defn main []
  (def v [1 2])
  (println (total (take v)))
  (println (.len v)))
```

```lisp
(defn total [v (Vec i64)] -> i64 (.len v))
(defn main []
  (def v [1 2])
  (println (.len v))
  (println (total (take v))))
```

### `invalid_take`

`take` needs a local that owns memory. A parameter belongs to the caller.

```lisp
(defn keep [v (Vec i64)] -> (Vec i64) (take v))
```

```lisp
(defn keep [v (Vec i64)] -> (Vec i64) v)
```

### `invalid_weak`

`weak` needs a struct, and the program must not make values of its type from an address: nobody can tell when they go away.

```lisp
(defn main [] (def w (weak "text")) (do))
```

```lisp
(defstruct Page [text str])
(defn main [] (def p (Page "text")) (def w (weak p)) (println (.some? (.get w))))
```

### `invalid_drop`

`drop` runs automatically when a value goes away, also for the values inside it, so you cannot call it. To release a local early,
use `take`. Your own `drop` takes only `self` and returns nothing.

```lisp
(defn main [] (def v [1 2]) (.drop v))
```

```lisp
(defn main [] (def v [1 2]) (take v) (do))
```

### `invalid_become`

`become` needs a call, as the last thing that the function does.

```lisp
(defn sum [n i64] -> i64
  (if (<= n 0) 0 (become (+ n (sum (- n 1))))))
```

```lisp
(defn sum [n i64, acc i64] -> i64
  (if (<= n 0) acc (become (sum (- n 1) (+ acc n)))))
```

## Proofs

Below each of these errors, `known:` says what the prover knows at this place, and `missing:` is the fact that it needs.
If you write the missing fact as a test around the code, or as `:requires`, the proof goes through.

### `octagon_contract_violation`

The compiler cannot prove the `:requires` of the function that you call. Test the value first, or write the same
`:requires` on the caller.

```lisp
(defn safe-div [a i64, b i64] -> i64 :requires (> b 0) (/ a b))
(defn share [total i64, people i64] -> i64 (safe-div total people))
```

```lisp
(defn safe-div [a i64, b i64] -> i64 :requires (> b 0) (/ a b))
(defn share [total i64, people i64] -> i64
  (if (> people 0) (safe-div total people) 0))
```

### `octagon_ensures_violation`

The function promises something with `:ensures`, and one of its results, or its end if it returns nothing, does not prove it.

```lisp
(defn at-least-one [n i64] -> i64
  :ensures (>= result 1)
  n)
```

```lisp
(defn at-least-one [n i64] -> i64
  :ensures (>= result 1)
  (if (> n 1) n 1))
```

### `unproved_check`

Only in strict mode: an index or a divisor is not proved. Without `--strict`, the program checks it while it runs.

```lisp
; lunula check --strict
(defn pick [v (Vec i64), i i64] -> i64 (at v i))
```

```lisp
; lunula check --strict
(defn pick [v (Vec i64), i i64] -> i64
  :requires (and (>= i 0) (< i (.len v)))
  (at v i))
```

### `unsupported_contract`

A contract can compare integers, integer parameters and lengths, and nothing else.

```lisp
(defn greet [name str] -> str
  :requires (!= name "")
  (str "hello, " name))
```

```lisp
(defn greet [name str] -> str
  :requires (> (.len name) 0)
  (str "hello, " name))
```

## Capabilities

### `capability_violation`

The function reaches more than its `:with` allows, directly or through a function that it calls.

```lisp
(defn config [] -> str :with [pure] (fs/read-text "app.conf"))
```

```lisp
(defn config [] -> str :with [fs/Read] (fs/read-text "app.conf"))
```

### `unhandled_effect`

`main`, a test or the first value of a global uses an operation of an effect, and no `handle` around it answers.
A closure counts where it is made. If a function calls the closure only inside a `handle`, give the closure
directly to that function. A closure that the body of a `handle` gives back runs without this `handle`.

```lisp
(use std/effect [defeffect handle resume])
(defeffect Ask (ask [q str] -> i64))
(defn main [] (println (ask "age")))
```

```lisp
(use std/effect [defeffect handle resume])
(defeffect Ask (ask [q str] -> i64))
(defn main [] (println (handle (ask "age") (ask [q] k (resume k 42)))))
```

### `too_many_effects`

All `defcap` and `defeffect` forms of a program together can have 54 operations.

```lisp
(defmacro many [n] `(defcap Many ~@(map (fn [i] (symbol (str "op" i))) (range n))))
(many 55)
(defn main [])
```

```lisp
(defmacro many [n] `(defcap Many ~@(map (fn [i] (symbol (str "op" i))) (range n))))
(many 54)
(defn main [])
```

### `unknown_capability`

The names are `pure`, `fs/Read`, `fs/Write`, `sys/Exec`, `sys/Args`, `sys/Random`, `net/Connect`, `net/Listen` and `ffi/Raw`. Upper and lower case matter.

```lisp
(defn config [] -> str :with [fs/read] (fs/read-text "app.conf"))
```

```lisp
(defn config [] -> str :with [fs/Read] (fs/read-text "app.conf"))
```

## Macros and targets

### `macro_error`

A macro failed while the compiler ran it: it used an unknown name, got the wrong number of arguments, did not stop, or
called `error`. With `--checked-arith`, also if a number does not fit in `i64`. In a template, `~x` needs a parameter `x`.

```lisp
(defmacro twice [e] `(* 2 ~x))
(defn main [] (println (twice 21)))
```

```lisp
(defmacro twice [e] `(* 2 ~e))
(defn main [] (println (twice 21)))
```

### `wasm_unsupported`

The program uses something that does not exist in WebAssembly: an effect, a function for folders, programs or the
terminal, a C function with a variable number of arguments, a function from a shared library (`extern` with `:from`), or a function for
C to call (`raw/callback`).
Give the function that asks a closure for the answer, or let the host do the work.

```lisp
; lunula build --target wasm32
(use std/effect [defeffect handle resume])
(defeffect Ask (ask [q str] -> i64))
(defn sum [] -> i64 (handle (+ (ask "a") (ask "b")) (ask [q] k (resume k 21))))
```

```lisp
; lunula build --target wasm32
(defn add [ask (fn [str] i64)] -> i64 (+ (ask "a") (ask "b")))
(defn sum [] -> i64 (add (fn [q str] -> i64 21)))
```
