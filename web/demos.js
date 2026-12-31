// The programs and numbers of index.html; tests/web.mjs checks them. `bad` does not compile with the error `code`; `good` is the same program after one change, and prints `out`.
export const demos = [
  {
    name: 'A missing test', word: 'Proved, so it runs', button: 'Add the missing test', code: 'octagon_contract_violation',
    say: '`share` divides, so each caller must prove that `people` is more than 0. `report` never looked.',
    bad: `(defn share [total i64, people i64] -> i64
  :requires (> people 0)
  (/ total people))

(defn report [people i64]
  (println "each gets " (share 100 people)))

(defn main []
  (report 4)
  (report 0))
`,
    good: `(defn share [total i64, people i64] -> i64
  :requires (> people 0)
  (/ total people))

(defn report [people i64]
  (if (> people 0)
      (println "each gets " (share 100 people))
      (println "nobody is here")))

(defn main []
  (report 4)
  (report 0))
`,
    out: 'each gets 25\nnobody is here\n',
  },
  {
    name: 'A wrong size', word: 'Proved, so it runs', button: 'Use the real length', code: 'octagon_contract_violation',
    say: 'The grid says that it has 4 cells, but its list holds 3. In many languages you learn this when the program runs.',
    bad: `(defstruct Grid [n i64, cells (Vec i64)])

(defn cell [g Grid, i i64] -> i64
  :requires (and (>= i 0) (< i (.len g.cells)))
  (at g.cells i))

(defn main []
  (def g (Grid 4 [10 20 30]))
  (for [i 0 g.n]
    (println "cell " i " is " (cell g i))))
`,
    good: `(defstruct Grid [n i64, cells (Vec i64)])

(defn cell [g Grid, i i64] -> i64
  :requires (and (>= i 0) (< i (.len g.cells)))
  (at g.cells i))

(defn main []
  (def g (Grid 4 [10 20 30]))
  (for [i 0 (.len g.cells)]
    (println "cell " i " is " (cell g i))))
`,
    out: 'cell 0 is 10\ncell 1 is 20\ncell 2 is 30\n',
  },
  {
    name: 'A hidden file write', word: 'It keeps its promise, so it runs', button: 'Remove the write', code: 'capability_violation',
    say: '`total` promises to be pure: it only computes. The compiler follows every call that it makes, and finds one that writes a file.',
    bad: `(defn total [prices (Vec i64)] -> i64 :with [pure]
  (ignore (fs/write-text "log.txt" "total was here"))
  (var sum 0)
  (each [p prices] (+= sum p))
  sum)

(defn main []
  (println "total " (total [5 10 20])))
`,
    good: `(defn total [prices (Vec i64)] -> i64 :with [pure]
  (var sum 0)
  (each [p prices] (+= sum p))
  sum)

(defn main []
  (println "total " (total [5 10 20])))
`,
    out: 'total 35\n',
  },
];

// Milliseconds for Lunula and for Rust, from the table in README.md.
export const speed = {
  closures: [72, 77], fib: [240, 326], hashmap: [133, 173], mandelbrot: [18, 64], matmul: [11, 13], nbody: [137, 141],
  quicksort: [279, 374], sieve: [126, 184], strings: [85, 256], tailcall: [4, 9], trees: [68, 95], words: [45, 56],
};
