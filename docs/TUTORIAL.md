# Tutorial

From the first line to a small program with a proved contract. You need no other language for it.

The best way to read this page is in a browser. There, each program runs next to the text, and the compiler works in the page itself:

```sh
make web
python3 -m http.server -d build/web 8000      # then open http://localhost:8000
```

`tests/web.mjs` runs each program on this page, so they all work. The first lines of `web/lesson.js` tell how to write a lesson.

## Say hello

A program is made of forms. A form is a list in round brackets. The first word says what to do, and the rest is what to do it with.

```lisp
(defn main []
  (println "Hello!")
  (println "2 + 3 is " (+ 2 3)))
```

```text
Hello!
2 + 3 is 5
```

- A program starts at `main`.
- `println` prints all that you give it, and then starts a new line.
- `+` is a word like all others, so it comes first too. `(* 2 (+ 3 4))` is 2 times the sum of 3 and 4.

The console below the editor also takes forms. Type `(* 2 (+ 3 4))` there and press Enter.

**Your task.** Print how many hours a week has. Let the program calculate it.

```lisp start
(defn main []
  (println "A week has " 0 " hours"))
```

<details><summary>Answer</summary>

```lisp answer
(defn main []
  (println "A week has " (* 7 24) " hours"))
```

```text
A week has 168 hours
```

</details>

## Names and types

`def` gives a name to a value. The name keeps this value. If the value must change, use `var` and then `set!`.

```lisp
(def PRICE 3)

(defn main []
  (def cups 4)
  (var total (* cups PRICE))
  (set! total (+ total 1))              ; one more for the milk
  (println cups " cups cost " total)
  (println "one cup costs " (/ (as f64 total) (as f64 cups))))
```

```text
4 cups cost 13
one cup costs 3.25
```

Each value has a type. The compiler finds it, so you rarely write it.

- `i64` is a whole number, and `/` on whole numbers gives a whole number.
- `f64` is a number with a decimal point, like `3.25`.
- `str` is text, and `bool` is `true` or `false`.

Nothing changes its type by itself. `(as f64 total)` makes a decimal number from a whole one. If you mix types, the program does not start, and the compiler shows the place:

```lisp error
(defn main []
  (println (+ 1 "a")))
```

```text
main.lun:2:17: error[type_mismatch]: expected i64, got str
```

**Your task.** Change 20 degrees Celsius to Fahrenheit: multiply by 9, divide by 5, add 32. Decimal numbers need the point: `9.0`.

```lisp start
(defn main []
  (def celsius 20.0)
  (def fahrenheit celsius)
  (println celsius " C is " fahrenheit " F"))
```

<details><summary>Answer</summary>

```lisp answer
(defn main []
  (def celsius 20.0)
  (def fahrenheit (+ (/ (* celsius 9.0) 5.0) 32.0))
  (println celsius " C is " fahrenheit " F"))
```

```text
20.0 C is 68.0 F
```

</details>

## Functions

`defn` makes a word of your own. In square brackets are the names of the inputs, each with its type.

```lisp
(defn greet [name str]
  (println "Hello, " name "!"))

(defn area [width i64, height i64] -> i64
  (* width height))

(defn main []
  (greet "Ada")
  (println "The floor has " (area 6 7) " square meters"))
```

```text
Hello, Ada!
The floor has 42 square meters
```

- After `->` is the type of the result. `greet` has no arrow, because it gives nothing back.
- The result is the last form in the function. There is no need for `return`.
- A comma is the same as a space. Use it where it helps to read.

After you run a program, the console knows its functions. Type `(area 3 3)`.

**Your task.** Write `cube`: a number times itself, times itself again.

```lisp start
(defn cube [n i64] -> i64
  n)

(defn main []
  (println (cube 3) " " (cube 10)))
```

<details><summary>Answer</summary>

```lisp answer
(defn cube [n i64] -> i64
  (* n n n))

(defn main []
  (println (cube 3) " " (cube 10)))
```

```text
27 1000
```

</details>

## Make a choice

`if` takes a question and two forms. It gives the first one if the answer is `true`, and else the second one. `cond` asks many questions from top to bottom.

```lisp
(defn size [n i64] -> str
  (cond ((< n 10) "small")
        ((< n 100) "medium")
        (else "large")))

(defn main []
  (println (size 7) ", " (size 70) ", " (size 700))
  (println (if (= (% 10 2) 0) "10 is even" "10 is odd"))
  (when (and (> 5 1) (not (= 5 6)))
    (println "both are true")))
```

```text
small, medium, large
10 is even
both are true
```

- `=` compares, and it does not change anything. `!=` is "not equal".
- `(% a b)` is what is left after a division.
- `when` is an `if` with one side only. It can hold many forms.

**Your task.** `fizz` gives `"Fizz"` for a number that 3 divides. For all others it gives the number as text: `(str n)`.

```lisp start
(defn fizz [n i64] -> str
  (str n))

(defn main []
  (println (fizz 3) " " (fizz 4) " " (fizz 9)))
```

<details><summary>Answer</summary>

```lisp answer
(defn fizz [n i64] -> str
  (if (= (% n 3) 0) "Fizz" (str n)))

(defn main []
  (println (fizz 3) " " (fizz 4) " " (fizz 9)))
```

```text
Fizz 4 Fizz
```

</details>

## Repeat

`for` counts from the first number up to the second one, without the second one. `while` repeats as long as its question is true.

```lisp
(defn main []
  (for [i 1 4] (println "line " i))

  (var n 27)
  (var steps 0)
  (while (!= n 1)
    (set! n (if (= (% n 2) 0) (/ n 2) (+ (* 3 n) 1)))
    (inc! steps))
  (println "27 comes down to 1 in " steps " steps"))
```

```text
line 1
line 2
line 3
27 comes down to 1 in 111 steps
```

`(inc! steps)` adds 1. `(+= total 5)` adds 5. If your loop never ends, press Stop.

**Your task.** Add all numbers from 1 to 100, with 100.

```lisp start
(defn main []
  (var total 0)
  (println total))
```

<details><summary>Answer</summary>

```lisp answer
(defn main []
  (var total 0)
  (for [i 1 101] (+= total i))
  (println total))
```

```text
5050
```

</details>

## Lists of values

Square brackets make a `Vec`: values of one type in a row. A word that starts with a point is a method. It works on the value after it.

```lisp
(defn main []
  (def xs [3 1 2])
  (.push xs 10)
  (println "there are " (.len xs) ", and the first is " (at xs 0))
  (each [x xs] (println x))

  (def squares (.map xs (fn [x] (* x x))))
  (def large (.filter squares (fn [x] (> x 5))))
  (println "the sum of the large squares is " (.fold large 0 (fn [sum, x] (+ sum x)))))
```

```text
there are 4, and the first is 3
3
1
2
10
the sum of the large squares is 109
```

- Places count from 0, so `(at xs 0)` is the first value.
- `each` takes the values one after the other.
- `(fn [x] ...)` is a function without a name. `.map` calls it for each value and makes a new `Vec` from the results.

What if there is no such place? The program stops and says where. Try `(at xs 9)`.

**Your task.** `largest` must find the largest number. Go through the list and keep the best one so far.

```lisp start
(defn largest [xs (Vec i64)] -> i64
  (var best 0)
  best)

(defn main []
  (println (largest [4 19 7])))
```

<details><summary>Answer</summary>

```lisp answer
(defn largest [xs (Vec i64)] -> i64
  (var best 0)
  (each [x xs] (when (> x best) (set! best x)))
  best)

(defn main []
  (println (largest [4 19 7])))
```

```text
19
```

</details>

## Text and maps

A `Map` finds a value by its key. Here the key is a word, and the value tells how many times it occurs.

```lisp
(defn main []
  (def counts (new (Map str i64)))
  (each [word (str/split "to be or not to be" \space)]
    (.put counts word (+ (.get-or counts word 0) 1)))
  (each [word (.keys counts)]
    (println word ": " (.get-or counts word 0)))

  (def name "Lunula")
  (println (str/upper name) " has " (.len name) " letters and starts with " (str/slice name 0 2)))
```

```text
to: 2
be: 2
or: 1
not: 1
LUNULA has 6 letters and starts with Lu
```

- `(new (Map str i64))` makes an empty map from text to whole numbers.
- `(.get-or counts word 0)` gives the value for the word, or 0 if there is none.
- `str/split` is the word `split` from the module `str`. `\space` is one character.
- `(str a b c)` joins values of any type to one text.

**Your task.** Make a short name from the first letter of each word. `(str/slice word 0 1)` is the first letter.

```lisp start
(defn initials [name str] -> str
  (var out "")
  out)

(defn main []
  (println (initials "Ada King Lovelace")))
```

<details><summary>Answer</summary>

```lisp answer
(defn initials [name str] -> str
  (var out "")
  (each [word (str/split name \space)]
    (set! out (str out (str/slice word 0 1))))
  out)

(defn main []
  (println (initials "Ada King Lovelace")))
```

```text
AKL
```

</details>

## Your own types

`defstruct` puts values together under one name. `impl` adds methods to it.

```lisp
(defstruct Account [owner str, money i64])

(impl Account
  (defn pay [self, amount i64]
    (set! self.money (- self.money amount)))
  (defn show [self] -> str
    (str self.owner " has " self.money)))

(defn main []
  (def a (Account "Ada" 100))
  (.pay a 30)
  (println a)
  (println "only the number: " a.money))
```

```text
Ada has 70
only the number: 70
```

- `(Account "Ada" 100)` makes a value. The parts come in the order of the definition.
- `a.money` reads a part.
- `println` uses the method `show`, if the type has one.

**Your task.** Add the method `earn`. It puts money into the account.

```lisp start
(defstruct Account [owner str, money i64])

(impl Account
  (defn show [self] -> str
    (str self.owner " has " self.money)))

(defn main []
  (def a (Account "Bob" 5))
  (println a))
```

<details><summary>Answer</summary>

```lisp answer
(defstruct Account [owner str, money i64])

(impl Account
  (defn earn [self, amount i64]
    (set! self.money (+ self.money amount)))
  (defn show [self] -> str
    (str self.owner " has " self.money)))

(defn main []
  (def a (Account "Bob" 5))
  (.earn a 20)
  (println a))
```

```text
Bob has 25
```

</details>

## One of several

A value of an `enum` is one of a fixed set of cases. A case can hold values. `match` looks which case it is and takes the values out.

```lisp
(defenum Shape Dot (Circle f64) (Rect f64 f64))

(defn area [s Shape] -> f64
  (match s
    (Dot 0.0)
    ((Circle r) (* 3.0 (* r r)))
    ((Rect w h) (* w h))))

(defn main []
  (each [s [Dot (Circle 2.0) (Rect 3.0 1.5)]]
    (println (area s))))
```

```text
0.0
12.0
4.5
```

If you forget a case, the program does not compile. Take one line out and look.

There is no "null" in Lunula. If a value can be absent, its type says so: an `(Option i64)` is `(Some 5)` or `None`. You cannot use the number before you ask which one it is.

```lisp
(defn find [xs (Vec str), name str] -> (Option i64)
  (each [i x xs] (when (= x name) (return (Some i))))
  None)

(defn main []
  (def names ["Ada" "Bob"])
  (match (find names "Bob")
    ((Some i) (println "Bob is at place " i))
    (None (println "Bob is not here"))))
```

```text
Bob is at place 1
```

**Your task.** `first-even` gives the first even number, if there is one.

```lisp start
(defn first-even [xs (Vec i64)] -> (Option i64)
  None)

(defn say [xs (Vec i64)]
  (match (first-even xs)
    ((Some x) (println "found " x))
    (None (println "all are odd"))))

(defn main []
  (say [3 8 5 6])
  (say [1 3]))
```

<details><summary>Answer</summary>

```lisp answer
(defn first-even [xs (Vec i64)] -> (Option i64)
  (each [x xs] (when (= (% x 2) 0) (return (Some x))))
  None)

(defn say [xs (Vec i64)]
  (match (first-even xs)
    ((Some x) (println "found " x))
    (None (println "all are odd"))))

(defn main []
  (say [3 8 5 6])
  (say [1 3]))
```

```text
found 8
all are odd
```

</details>

## Tests

A `deftest` is a small program that checks another one. It stands in the same file. The Test button runs all of them, and a normal run skips them.

```lisp test
(defn leap-year? [y i64] -> bool
  (= (% y 4) 0))

(deftest "every fourth year"
  (assert (leap-year? 2024))
  (assert (not (leap-year? 2023))))
(deftest "the count of days"
  (assert= (if (leap-year? 2028) 366 365) 366))
```

```text
test 1/2: every fourth year
test 2/2: the count of days
2 test(s) passed
```

`(assert question)` stops the program if the answer is `false`. `(assert= a b)` stops it if the two are not equal.

**Your task.** The rule above is not complete: 1900 was no leap year, but 2000 was one. A year that 100 divides is a leap year only if 400 divides it too. The new test fails. Correct the function.

```lisp start
(defn leap-year? [y i64] -> bool
  (= (% y 4) 0))

(deftest "every fourth year"
  (assert (leap-year? 2024))
  (assert (not (leap-year? 2023))))
(deftest "full centuries"
  (assert (leap-year? 2000))
  (assert (not (leap-year? 1900))))
```

<details><summary>Answer</summary>

```lisp answer
(defn leap-year? [y i64] -> bool
  (if (= (% y 100) 0)
      (= (% y 400) 0)
      (= (% y 4) 0)))

(deftest "every fourth year"
  (assert (leap-year? 2024))
  (assert (not (leap-year? 2023))))
(deftest "full centuries"
  (assert (leap-year? 2000))
  (assert (not (leap-year? 1900))))
```

```text
test 1/2: every fourth year
test 2/2: full centuries
2 test(s) passed
```

</details>

## Contracts

A test tries some values. A contract is about all values. `:requires` says what must be true before a call, and the compiler proves it for each call. If it finds no proof, there is no program.

```lisp error
(defn share [total i64, people i64] -> i64
  :requires (> people 0)
  (/ total people))

(defn main []
  (println (share 100 0)))
```

```text
main.lun:6:12: error[octagon_contract_violation]: cannot prove `(> people 0)` required by `share`
  = known:   the value is 0
  = missing: (> 0 0)
```

What if the number comes from outside, and nobody knows it? Then ask first. Inside the `if`, the compiler knows the answer, and this is its proof:

```lisp
(defn share [total i64, people i64] -> i64
  :requires (> people 0)
  (/ total people))

(defn report [people i64]
  (if (> people 0)
      (println "each gets " (share 100 people))
      (println "nobody is here")))

(defn main []
  (report 4)
  (report 0))
```

```text
each gets 25
nobody is here
```

A contract costs no time when the program runs, because all the work is done before.

**Your task.** `pick` has a contract now, so the program does not compile. Correct `show-day`: for a wrong number, print `no such day`.

```lisp start
(defn pick [xs (Vec str), i i64] -> str
  :requires (and (>= i 0) (< i (.len xs)))
  (at xs i))

(defn show-day [n i64]
  (def days ["Mon" "Tue" "Wed" "Thu" "Fri" "Sat" "Sun"])
  (println (pick days n)))

(defn main []
  (show-day 2)
  (show-day 9))
```

<details><summary>Answer</summary>

```lisp answer
(defn pick [xs (Vec str), i i64] -> str
  :requires (and (>= i 0) (< i (.len xs)))
  (at xs i))

(defn show-day [n i64]
  (def days ["Mon" "Tue" "Wed" "Thu" "Fri" "Sat" "Sun"])
  (if (and (>= n 0) (< n (.len days)))
      (println (pick days n))
      (println "no such day")))

(defn main []
  (show-day 2)
  (show-day 9))
```

```text
Wed
no such day
```

</details>

## What the compiler proves

Each `at` must check its place, and each `/` must check for zero. This takes time. If the compiler can prove that a check always passes, it removes it. The Proofs button shows how many it removed.

```lisp verify
(defn sum [xs (Vec i64)] -> i64
  (var total 0)
  (for [i 0 (.len xs)] (+= total (at xs i)))
  total)

(defn pick [xs (Vec i64), i i64] -> i64
  (at xs i))

(defn main []
  (def xs [1 2 3])
  (println (sum xs) " " (pick xs 1)))
```

```text
verified: fns=3 bounds_elided=1/2 div0_elided=0/0 musttail=0
```

`bounds_elided=1/2` means: two places read a `Vec`, and one check is gone. In `sum`, the loop itself is the proof. In `pick`, `i` can be anything, so the check stays.

A function can also promise something about its result, with `:ensures`. The compiler proves the promise, and the caller can use it:

```lisp
(defn clamp [x i64] -> i64
  :ensures (and (>= result 0) (<= result 2))
  (cond ((< x 0) 0)
        ((> x 2) 2)
        (else x)))

(defn main []
  (def names ["low" "middle" "high"])
  (println (at names (clamp 7))))         ; no check here
```

```text
high
```

**Your task.** Remove the last check: give `pick` a contract. Then Proofs shows `2/2`.

```lisp start
(defn pick [xs (Vec i64), i i64] -> i64
  (at xs i))

(defn main []
  (def xs [1 2 3])
  (println (at xs 0) " " (pick xs 1)))
```

<details><summary>Answer</summary>

```lisp answer
(defn pick [xs (Vec i64), i i64] -> i64
  :requires (and (>= i 0) (< i (.len xs)))
  (at xs i))

(defn main []
  (def xs [1 2 3])
  (println (at xs 0) " " (pick xs 1)))
```

```text
verified: fns=2 bounds_elided=2/2 div0_elided=0/0 musttail=0
```

</details>

## Memory

You never free memory, and there is no garbage collector that stops your program. The compiler finds out who owns each value. When the last owner goes away, the value goes too.

A method with the name `drop` runs at this moment, so you can see it:

```lisp
(defstruct Door [name str])
(impl Door
  (defn drop [self] (println "the " self.name " door closes")))

(defn visit [name str]
  (def d (Door name))
  (println "in the " d.name))

(defn main []
  (def house (new (Vec Door)))
  (.push house (Door "kitchen"))
  (visit "garden")
  (println "one door is left")
  (.clear house)
  (println "the end"))
```

```text
in the garden
the garden door closes
one door is left
the kitchen door closes
the end
```

- `d` lives in `visit`, so its door closes at the end of `visit`.
- The kitchen door lives in `house`, so it stays until the `Vec` is empty.

There is one rule to remember. If two values own each other, they never go away. Make one of the two references weak: `(weak parent)`. "Weak references" in `docs/LANGUAGE.md` has an example.

## Your own forms

A macro gets code and gives back new code, before the program runs. So you can add a form that the language does not have.

```lisp
(defmacro repeat [n & body]
  `(for [i# 0 ~n] ~@body))

(defn main []
  (repeat 3 (print "ha "))
  (println "ha!"))
```

```text
ha ha ha ha!
```

- The back quote starts a template: code that is not run, but given back.
- `~n` puts the code of `n` into the template. `~@body` puts in all forms of `body`.
- `i#` gets a name that nobody else uses, so it cannot disturb your variables.

`when`, `cond`, `each` and `inc!` are macros too. You find them at the top of `std/core.lun`.

**Your task.** Write `unless-zero`. It runs its body only if `n` is not 0.

```lisp start
(defmacro unless-zero [n & body]
  `(do ~@body))

(defn main []
  (def a 5)
  (def b 0)
  (unless-zero a (println "10 / 5 is " (/ 10 a)))
  (unless-zero b (println "10 / 0 is " (/ 10 b)))
  (println "done"))
```

<details><summary>Answer</summary>

```lisp answer
(defmacro unless-zero [n & body]
  `(if (!= ~n 0) (do ~@body)))

(defn main []
  (def a 5)
  (def b 0)
  (unless-zero a (println "10 / 5 is " (/ 10 a)))
  (unless-zero b (println "10 / 0 is " (/ 10 b)))
  (println "done"))
```

```text
10 / 5 is 2
done
```

</details>

## A page with buttons

In a browser, a program can make a page. `ui/html` describes it: the first word is the element, a word with a colon is an attribute, and the rest is what stands inside.

```lisp
(use std/ui)

(def MORE 1)
(def LESS 2)
(var n 0)
(var out 0)

(defn draw []
  (ui/set-text out (str "You have " n " apples"))
  (ui/flush))

(defn main []
  (ui/rule "body" "font: 18px system-ui; margin: 24px")
  (ui/rule "button" "font: inherit; margin-right: 8px; padding: 4px 16px")
  (ui/html ui/ROOT
    [main
      [p :ref out ""]
      [button :on-click MORE "One more"]
      [button :on-click LESS "Eat one"]])
  (draw))

(defn on-event [id i64, value i64]
  (cond ((= id MORE) (inc! n))
        ((> n 0) (dec! n)))
  (draw))
```

- `:ref out` keeps the number of the element in `out`, so `draw` can change its text.
- `:on-click MORE` calls `on-event` with the number `MORE`.
- `ui/flush` sends all changes to the page.

Try to add a button that sets the count back to 0. `examples/counter.lun` is a larger page.

## A program from start to end

Now all parts together. The program reads a diary of temperatures and tells the average.

**First, say what the main function needs.** An average of no numbers does not exist, because it divides by zero. So this is the contract:

```lisp
(defn average [xs (Vec i64)] -> i64
  :requires (> (.len xs) 0)
  (var total 0)
  (each [x xs] (+= total x))
  (/ total (.len xs)))

(defn main []
  (def xs [18 21 24])
  (println (average xs)))
```

```text
21
```

**Then test it.** Also test the values that people forget, such as one single number, or numbers below zero.

```lisp test
(defn average [xs (Vec i64)] -> i64
  :requires (> (.len xs) 0)
  (var total 0)
  (each [x xs] (+= total x))
  (/ total (.len xs)))

(deftest "one number" (def xs [7]) (assert= (average xs) 7))
(deftest "below zero" (def xs [-4 2 -1]) (assert= (average xs) -1))
```

```text
test 1/2: one number
test 2/2: below zero
2 test(s) passed
```

**Last, take values from outside.** `numbers` reads them from text, and the text can be empty. The compiler does not let you forget this: without the question in `report`, the program does not compile.

```lisp
(defn average [xs (Vec i64)] -> i64
  :requires (> (.len xs) 0)
  (var total 0)
  (each [x xs] (+= total x))
  (/ total (.len xs)))

(defn numbers [line str] -> (Vec i64)
  (def out (new (Vec i64)))
  (each [word (str/split line \space)]
    (unless (str/empty? word) (.push out (str/to-i64 word))))
  out)

(defn report [name str, line str] -> str
  (def xs (numbers line))
  (if (> (.len xs) 0)
      (str name ": " (average xs) " degrees")
      (str name ": no data")))

(deftest "a normal day" (assert= (report "Mon" "18 21 24") "Mon: 21 degrees"))
(deftest "an empty day" (assert= (report "Tue" "") "Tue: no data"))

(defn main []
  (println (report "Mon" "18 21 24"))
  (println (report "Tue" ""))
  (println (report "Wed" "-3 5")))
```

```text
Mon: 21 degrees
Tue: no data
Wed: 1 degrees
```

**Your task.** Add the warmest temperature to the report. Write `warmest` with the same contract as `average`. Because the list is never empty, you can start with `(at xs 0)`, and it needs no check.

```lisp start
(defn average [xs (Vec i64)] -> i64
  :requires (> (.len xs) 0)
  (var total 0)
  (each [x xs] (+= total x))
  (/ total (.len xs)))

(defn numbers [line str] -> (Vec i64)
  (def out (new (Vec i64)))
  (each [word (str/split line \space)]
    (unless (str/empty? word) (.push out (str/to-i64 word))))
  out)

(defn report [name str, line str] -> str
  (def xs (numbers line))
  (if (> (.len xs) 0)
      (str name ": " (average xs) " degrees")
      (str name ": no data")))

(defn main []
  (println (report "Mon" "18 21 24"))
  (println (report "Tue" ""))
  (println (report "Wed" "-9 -5")))
```

<details><summary>Answer</summary>

```lisp answer
(defn average [xs (Vec i64)] -> i64
  :requires (> (.len xs) 0)
  (var total 0)
  (each [x xs] (+= total x))
  (/ total (.len xs)))

(defn warmest [xs (Vec i64)] -> i64
  :requires (> (.len xs) 0)
  (var best (at xs 0))
  (each [x xs] (when (> x best) (set! best x)))
  best)

(defn numbers [line str] -> (Vec i64)
  (def out (new (Vec i64)))
  (each [word (str/split line \space)]
    (unless (str/empty? word) (.push out (str/to-i64 word))))
  out)

(defn report [name str, line str] -> str
  (def xs (numbers line))
  (if (> (.len xs) 0)
      (str name ": " (average xs) " degrees, at most " (warmest xs))
      (str name ": no data")))

(defn main []
  (println (report "Mon" "18 21 24"))
  (println (report "Tue" ""))
  (println (report "Wed" "-9 -5")))
```

```text
Mon: 21 degrees, at most 24
Tue: no data
Wed: -7 degrees, at most -5
```

</details>

## On your computer

In the browser, a program cannot reach your files or the network. On your computer it can, and it becomes a small native file that needs nothing else. The first lines of `README.md` tell how to install Lunula. Then:

```sh
lunula run diary.lun        # compile and run
lunula test diary.lun       # run the tests
lunula build diary.lun      # make a program that you can give to others
lunula watch diary.lun      # run, and take in each change when you save the file
lunula repl                 # the console, in your terminal
```

What to read next:

- `docs/LANGUAGE.md` has all of the language on some pages.
- `docs/ERRORS.md` explains each error, with a program that has it and a program that does not.
- `examples/` has larger programs. `effects.lun` shows something that few languages have: code that stops in the middle and goes on later.
