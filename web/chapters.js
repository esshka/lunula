// The programs of the other chapters of index.html. tests/web.mjs compares what they print with what the page shows.

// Chapter "Promised": the reader selects the capabilities, and the compiler checks these functions with them.
export const CAPS = ['fs/Read', 'fs/Write', 'net/Connect', 'sys/Random'];
export const promises = [
  { name: 'total', does: 'only adds numbers', needs: null, body: '[prices (Vec i64)] -> i64 WITH (var sum 0) (each [p prices] (+= sum p)) sum' },
  { name: 'load', does: 'reads a file', needs: 'fs/Read', body: '[] -> str WITH (fs/read-text "prices.txt")' },
  { name: 'report', does: 'calls `note`, and `note` writes a file', needs: 'fs/Write', body: '[n i64] WITH (note n)' },
  { name: 'ping', does: 'opens a connection', needs: 'net/Connect', body: '[] WITH (ignore (net/connect "example.org" 80))' },
  { name: 'token', does: 'asks the system for random bytes', needs: 'sys/Random', body: '[] -> str WITH (enc/hex (crypto/random-bytes 16))' },
];
export const clause = caps => `:with [${caps.length ? caps.join(' ') : 'pure'}]`;
export const promised = caps => `${promises.map(p => `(defn ${p.name} ${p.body.replace('WITH', clause(caps))})`).join('\n')}
(defn note [n i64] (ignore (fs/write-text "log.txt" (str n))))
(defn main [])
`;
// What the compiler says about a function: the capability that it needs and does not have, or undefined.
export const refusal = (text, name) => text.match(new RegExp(`\`${name}\` is declared .* needs (\\S+)`))?.[1];

// Chapter "Let go": each button adds a line to this program.
export const NAMES = ['ann', 'bob', 'cat', 'dan', 'eve', 'fay', 'gus', 'hal'];
export const START = 3;
export const acts = {
  add: { label: 'Add one', line: n => `(.push all (User "${n}"))`, uses: 1, size: 1 },
  replace: { label: 'Replace the first', line: n => `(set! (at all 0) (User "${n}"))`, uses: 1, size: 0 },
  pop: { label: 'Remove the last', line: () => '(ignore (.pop all))', uses: 0, size: -1 },
  clear: { label: 'Clear the list', line: () => '(.clear all)', uses: 0, size: -Infinity },
};
// The state after some acts: the names that exist, the length of the list, and the lines of code.
export const after = done => done.reduce(({ used, size, lines }, id) => ({
  used: used + acts[id].uses, size: Math.max(0, size + acts[id].size), lines: [...lines, acts[id].line(NAMES[used])],
}), { used: START, size: START, lines: [] });
export const memory = done => `(defstruct User [name str])
(impl User
  (defn drop [self] (println "released " self.name)))

(defn main []
  (def all [${NAMES.slice(0, START).map(n => `(User "${n}")`).join(' ')}])
  (def friend (at all 1))
${after(done).lines.map(l => `  ${l}\n`).join('')}  (println "end of main, with " friend.name))
`;

// Chapter "Answered": `out` is what `lunula run` prints.
export const effects = [
  {
    name: 'Generator', say: '`fib` never ends. Its caller takes the numbers that it wants, and then does not resume it.',
    code: `(use std/effect [defeffect handle resume])
(defeffect Gen (yield [x i64]))

(defn fib [] :with [Gen]
  (var a 0) (var b 1)
  (loop
    (yield a)
    (def next (+ a b))
    (set! a b)
    (set! b next)))

(defn main []
  (handle (fib)
    (yield [x] k
      (when (< x 60) (print x " ") (resume k)))))
`,
    out: '0 1 1 2 3 5 8 13 21 34 55',
  },
  {
    name: 'Early exit', say: '`fail` leaves every function up to the `handle`. The type says so: its answer is `never`.',
    code: `(use std/effect [defeffect handle resume])
(defeffect Fail (fail [why str] -> never))

(defn parse-age [s str] -> i64 :with [Fail]
  (def n (str/to-i64 s))
  (when (or (< n 1) (> n 150))
    (fail (str s " is not an age")))
  n)

(defn check [s str] -> str
  (handle (parse-age s)
    (return [n] (str "age " n))
    (fail [why] _ (str "error: " why))))

(defn main []
  (println (check "42"))
  (println (check "900")))
`,
    out: 'age 42\nerror: 900 is not an age',
  },
  {
    name: 'False clock', say: '`greeting` asks for the time. A test answers with any hour, and `greeting` does not change.',
    code: `(use std/effect [defeffect handle resume])
(defeffect Clock (now [] -> i64))

(defn greeting [] -> str :with [Clock]
  (if (< (now) 12) "good morning" "good day"))

(defn main []
  (println (handle (greeting) (now [] k (resume k 9))))
  (println (handle (greeting) (now [] k (resume k 15)))))
`,
    out: 'good morning\ngood day',
  },
  {
    name: 'Tasks', say: '`pause` stops a worker in the middle. The stopped rest is a value, and it waits in a list for its next turn.',
    code: `(use std/effect [defeffect handle resume])
(defeffect Task (pause []))
(def ready (new (Vec (fn [] void))))

(defn start [f (fn [] void)]
  (handle (f)
    (pause [] k (.push ready (fn [] (resume k))))))

(defn worker [name str, steps i64]
  (for [i 0 steps] (println name " step " i) (pause)))

(defn main []
  (start (fn [] (worker "a" 2)))
  (start (fn [] (worker "b" 3)))
  (var next 0)
  (while (< next (.len ready))
    ((at ready next))
    (inc! next)))
`,
    out: 'a step 0\nb step 0\na step 1\nb step 1\nb step 2',
  },
];

// Chapter "Unfolded": `out` is what `lunula expand` prints, with line breaks.
export const macros = [
  {
    name: 'A new form', say: '`unless-zero` takes code and gives code. A name that ends with `#` is new each time, so it never meets a name of yours.',
    code: `(defmacro unless-zero [n & body]
  \`(let [n# ~n]
     (when (!= n# 0) ~@body)))

(defn main []
  (unless-zero (.len [1 2 3])
    (println "three")))
`,
    out: `(defn main []
  (let [n__63 (.len [1 2 3])]
    (if (!= n__63 0)
        (do (println "three")))))`,
  },
  {
    name: 'Work before the run', say: '`steps` runs in the compiler. The program gets the number, and nothing of the calculation.',
    code: `(comptime
  (defn collatz [n steps]
    (cond ((= n 1) steps)
          ((= (% n 2) 0) (collatz (/ n 2) (+ steps 1)))
          (else (collatz (+ (* n 3) 1) (+ steps 1))))))
(defmacro steps [n] (collatz n 0))

(defn main []
  (println "27 takes " (steps 27) " steps"))
`,
    out: `(defn main []
  (println "27 takes " 111 " steps"))`,
  },
  {
    name: 'Code for a type', say: '`derive` is a macro in the library. It reads the fields of `User` and writes the method for you. It can also write `=`, `copy` and JSON.',
    code: `(use std/derive [derive])
(defstruct User [name str, age i64])
(derive User [show])

(defn main []
  (println (User "ann" 36)))
`,
    out: `(use std/derive [derive])
(defstruct User [name str age i64])
(impl User
  (defn show [self] -> str
    (str "(User"
         " :name " (derive/quoted (.name self))
         " :age " (.age self)
         ")")))
(defn main []
  (println (User "ann" 36)))`,
  },
];

// Chapter "One tool": `out` is what the command prints. For `watch` it is one real run, which no test repeats.
export const tools = [
  {
    name: 'run', say: 'A check that stays stops the program with a line number. On ARM64, you also see the calls that led there.',
    code: `(defn pick [xs (Vec i64), i i64] -> i64
  (at xs i))

(defn report [xs (Vec i64)]
  (for [i 0 4]
    (println (pick xs i))))

(defn main []
  (report [10 20 30]))
`,
    out: `10
20
30
app.lun:2:3: index 3 is out of bounds for length 3
  at app.lun:2:3 in pick
  at app.lun:6:14 in report
  at app.lun:9:3 in main`,
  },
  {
    name: 'watch', say: 'Save the file, and the new code goes into the program while it runs. Here "hello" became "good evening". The counter did not start again.',
    code: `(var frames 0)
(defn message [] -> str "hello")

(defn main [] (println "running"))

(defn tick []
  (inc! frames)
  (when (= (% frames 100) 0)
    (println (message) " " frames)))
`,
    out: `running
[watch] watching for changes
hello 100
hello 200
hello 300
[watch] version 2 is live (420 ms after the change was seen)
good evening 400
good evening 500`,
  },
  {
    name: 'verify', say: 'Two checks were possible here, one for the index and one for the division. Both are proved, so the program has none.',
    code: `(defn mean [v (Vec i64)] -> i64
  :requires (> (.len v) 0)
  (var sum 0)
  (for [i 0 (.len v)] (+= sum (at v i)))
  (/ sum (.len v)))

(defn main []
  (def prices [3 4 8])
  (println (mean prices)))
`,
    out: 'verified: fns=2 bounds_elided=1/1 div0_elided=1/1 musttail=0',
  },
  {
    name: 'test', say: 'Tests stand next to the code. Each one starts with new globals, and a test that stops does not stop the others.',
    code: `(defn clamp [x i64, lo i64, hi i64] -> i64
  (min hi (max lo x)))

(deftest "inside" (assert= (clamp 5 0 10) 5))
(deftest "too small" (assert= (clamp -5 0 10) 0))
(deftest "too large" (assert= (clamp 99 0 10) 99))
`,
    out: `test 1/3: inside
test 2/3: too small
test 3/3: too large
app.lun:6: assertion failed: (= (clamp 99 0 10) 99)
  at app.lun:6:22 in test:too large
  failed with status 1
2 test(s) passed, 1 failed`,
  },
  {
    name: 'audit', say: 'What can this program reach? The list shows it for each function, also if the function does not declare it.',
    code: `(defn load [] -> str :with [fs/Read]
  (fs/read-text "prices.txt"))

(defn note [n i64]
  (ignore (fs/write-text "log.txt" (str n))))

(defn main []
  (note (.len (load))))
`,
    out: `capabilities (declared -> actually reachable):
  load: fs/Read -> fs/Read
  note: undeclared -> fs/Write
  main: undeclared -> fs/Read, fs/Write
whole program: fs/Read, fs/Write`,
  },
];

// The first screen: commands for the folder that the first one makes.
export const commands = [
  { name: 'Get it', code: 'git clone https://github.com/esshka/lunula && cd lunula && make' },
  { name: 'Run', code: 'bin/lunula run examples/hello.lun' },
  { name: 'Prove', code: 'bin/lunula verify examples/strict.lun' },
  { name: 'Change it live', code: 'bin/lunula watch examples/hot.lun' },
];
// Counted by tests/web.mjs: the checks in bench/*.lun, the size of lunula.wasm in MB, and the bytes of a program that prints "Hello!".
export const numbers = { proved: 45, megabytes: 0.6, hello: 190 };
