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
    name: 'A false promise', word: 'Proved, so it runs', button: 'Add the missing case', code: 'octagon_ensures_violation',
    say: '`clamp` promises a result from `lo` to `hi`. Its code forgets the upper end, so here the function itself is wrong.',
    bad: `(defn clamp [x i64, lo i64, hi i64] -> i64
  :requires (<= lo hi)
  :ensures (and (>= result lo) (<= result hi))
  (if (< x lo) lo x))

(defn main []
  (println (clamp -5 0 10) " " (clamp 99 0 10)))
`,
    good: `(defn clamp [x i64, lo i64, hi i64] -> i64
  :requires (<= lo hi)
  :ensures (and (>= result lo) (<= result hi))
  (cond ((< x lo) lo)
        ((> x hi) hi)
        (else x)))

(defn main []
  (println (clamp -5 0 10) " " (clamp 99 0 10)))
`,
    out: '0 10\n',
  },
];

// Milliseconds for Lunula and for Rust, and Lunula / Rust, from the table in README.md.
export const speed = {
  base64: [12, 16, 0.75], closures: [72, 77, 0.94], crc32c: [10, 81, 0.13], fib: [240, 326, 0.74], hashmap: [133, 173, 0.77], json: [55, 23, 2.34], letters: [202, 266, 0.76], mandelbrot: [18, 64, 0.28], matmul: [11, 13, 0.84], nbody: [137, 141, 0.97],
  quicksort: [279, 374, 0.74], sha256: [6, 42, 0.15], sieve: [126, 184, 0.68], strings: [85, 256, 0.33], tailcall: [4, 9, 0.39], trees: [68, 95, 0.71], words: [45, 56, 0.82],
};
