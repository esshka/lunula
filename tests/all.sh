#!/bin/sh
# Run the test groups at the same time. Needs clang, node and python3.
#   tests/all.sh              every group
#   tests/all.sh hot fuzz     only these
ALL="examples standalone runner calls fmt doc errors lint wasm web asan memory owners defer lisp url json formats octagon soundness effects derive arm64 x64 pe backends loops overflow net libraries os utilities crypto compress regex keys hot lsp fuzz"
cd "$(dirname "$0")/.." || exit 1
case "$(uname -s)-$(uname -m)" in Darwin-arm64|Linux-aarch64|Linux-x86_64) OWN=own ;; *) OWN= ;; esac  # does our own backend know this system?
L=bin/lunula; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
ok() { if [ "$1" = 0 ]; then echo "PASS  $2"; else echo "FAIL  $2"; fail=1; fi; }

t_pe() { python3 tests/pe.py; ok $? "PE executable and DLL"; }
t_examples() {
  for e in hello inventory contracts structs effects vm macros embed_lisp strict tree programs; do
    $L run examples/$e.lun > "$T/$e.out" 2>&1; ok $? "example $e"
  done
  $L test examples/structs.lun > /dev/null; ok $? "lunula test"
  ln -s "$PWD/$L" "$T/lc" && ln -s lc "$T/lc2" && "$T/lc2" run examples/hello.lun > /dev/null &&
    PATH="$T:$PATH" lc run examples/hello.lun > /dev/null; ok $? "lunula through a symlink"
  ! $L build examples/hello.lun -o 2> /dev/null; ok $? "-o without a name is refused"
  python3 tests/temp.py; ok $? "a build through LLVM leaves the files of the user alone"
  $L check examples/hot.lun > /dev/null; ok $? "check examples/hot.lun"
  for f in bench/*.lun; do $L check --strict "$f" > /dev/null; ok $? "check --strict $f"; done
}
t_standalone() {
  if [ "$(uname -s)" = Linux ] && [ -n "$OWN" ]; then
    python3 tests/standalone.py; ok $? "Linux standalone executables and automatic libc fallback"
    python3 tests/hugepages.py; ok $? "Linux large buffer hints stay within each allocation"
  fi
}
t_runner() { python3 tests/runner.py; ok $? "lunula test with folders, failures and crashes"
  python3 tests/output.py; ok $? "a build never writes over a file that it reads"
  python3 tests/commands.py; ok $? "the command line: each option, file and folder counts, or there is an error"; }
t_calls() { python3 tests/calls.py; ok $? "the calls that a program shows when it stops"; }
t_fmt() { python3 tests/fmt.py; ok $? "lunula fmt: the same tokens, one format, and no file lost"; }
t_doc() { python3 tests/doc.py; ok $? "lunula doc: public declarations and up-to-date library pages"; }
t_errors() { python3 tests/errors.py; ok $? "error codes: each program in docs/ERRORS.md"; }
t_lint() {
  python3 tests/lint.py; ok $? "lint rules, advice and line comments"
  $L lint std examples compiler tools tests web bench; ok $? "no warnings in repository sources"
}
t_wasm() {  # the same program must print the same thing natively and as wasm
  for p in examples/hello examples/inventory examples/contracts examples/structs examples/embed_lisp tests/ownership tests/numbers tests/wraps tests/guarded tests/nulls; do
    $L run $p.lun > "$T/n" 2>&1 && $L build --target wasm32 $p.lun -o "$T/w.wasm" &&
      node tests/run-wasm.mjs "$T/w.wasm" > "$T/w" && cmp -s "$T/n" "$T/w"; ok $? "native == wasm: $p"
  done
  $L build --target wasm32 examples/counter.lun -o web/counter.wasm 2> /dev/null; ok $? "ui example builds"
  $L build --target wasm32 examples/calendar.lun -o "$T/c.wasm" &&
    node tests/run-wasm.mjs "$T/c.wasm" days_in_month 29 2028 2 > /dev/null &&
    node tests/run-wasm.mjs "$T/c.wasm" weekday 3 2026 12 31 > /dev/null; ok $? "wasm exports"
}
t_web() {  # the compiler as wasm, and each program of the tutorial
  $L build --target wasm32 tools/web.lun -o "$T/web.wasm" 2> /dev/null && node tests/web.mjs "$T/web.wasm"; ok $? "the compiler in a browser, and docs/TUTORIAL.md"
}
t_asan() {
  for p in ownership stdlib lisp; do tests/asan.sh tests/$p.lun > "$T/asan" 2>&1; r=$?; [ $r = 0 ] || cat "$T/asan"; ok $r "AddressSanitizer: $p"; done
}
t_memory() {  # nothing is released too early, twice or never
  for b in $OWN llvm; do LUNULA_BACKEND=$b $L test tests/memory.lun > /dev/null; ok $? "when values go away, with the backend $b"; done
  [ -n "$OWN" ] || return
  export LUNULA_HEAP=check
  for p in examples/hello examples/inventory examples/contracts examples/structs examples/effects examples/vm examples/macros \
           examples/embed_lisp examples/strict tests/ownership tests/stdlib; do $L run $p.lun > "$T/m" 2>&1; r=$?; [ $r = 0 ] || tail -3 "$T/m"; ok $r "no leak: $p"; done
  for p in memory effects optimizer; do $L test tests/$p.lun > "$T/m" 2>&1; r=$?; [ $r = 0 ] || tail -3 "$T/m"; ok $r "no leak: tests/$p"; done
  for p in examples/inventory examples/structs examples/embed_lisp tests/ownership; do
    $L build --target wasm32 $p.lun -o "$T/m.wasm" && node tests/run-wasm.mjs "$T/m.wasm" > "$T/m" 2>&1; ok $? "no leak as wasm: $p"; done
  unset LUNULA_HEAP
  python3 tests/memory.py "${MEMORY:-40}"; ok $? "random programs that share and drop values"
}
t_owners() { LUNULA_HOME=. $L run tests/owncheck.lun; ok $? "the compiler sees releases that are wrong"; }
t_defer() { python3 tests/defer.py; ok $? "defer: every way out of a scope, and what is refused"; }
t_lisp() { $L run tests/lisp.lun; ok $? "std/lisp (every case also with constant garbage collection)"; }
t_url() {  # natively, as wasm, with a heap that finds leaks, and with AddressSanitizer
  $L run tests/url.lun > "$T/url"; ok $? "std/url: the examples of RFC 3986, bad URLs, random URLs"
  $L build --target wasm32 tests/url.lun -o "$T/url.wasm" && node tests/run-wasm.mjs "$T/url.wasm" > "$T/url.w" && cmp "$T/url" "$T/url.w"; ok $? "native == wasm: tests/url"
  [ -z "$OWN" ] || LUNULA_HEAP=check $L run tests/url.lun > /dev/null; ok $? "no leak: tests/url"
  tests/asan.sh tests/url.lun > /dev/null; ok $? "AddressSanitizer: tests/url"
}
t_json() {  # natively, as wasm, with a heap that finds leaks, and with AddressSanitizer
  for b in $OWN llvm; do LUNULA_BACKEND=$b $L run tests/json.lun > "$T/json"; ok $? "std/json finds a key only if the document has it, with the backend $b"; done
  LUNULA_HEAP=check $L build --target wasm32 tests/json.lun -o "$T/json.wasm" && node tests/run-wasm.mjs "$T/json.wasm" > "$T/json.w" && cmp "$T/json" "$T/json.w"; ok $? "native == wasm: tests/json"
  [ -z "$OWN" ] || LUNULA_HEAP=check $L run tests/json.lun > /dev/null; ok $? "no leak: tests/json"
  tests/asan.sh tests/json.lun > /dev/null; ok $? "AddressSanitizer: tests/json"
}
t_formats() {
  for b in $OWN llvm; do
    LUNULA_BACKEND=$b $L run tests/formats.lun > "$T/formats"; ok $? "CSV, TOML and safe YAML with the backend $b"
  done
  LUNULA_HEAP=check $L build --target wasm32 tests/formats.lun -o "$T/formats.wasm" &&
    node tests/run-wasm.mjs "$T/formats.wasm" > "$T/formats.w" && cmp "$T/formats" "$T/formats.w"; ok $? "native == wasm: tests/formats"
  [ -z "$OWN" ] || LUNULA_HEAP=check $L run tests/formats.lun > /dev/null; ok $? "no leak: tests/formats"
  tests/asan.sh tests/formats.lun > /dev/null; ok $? "AddressSanitizer: tests/formats"
}
t_octagon() { $L run tests/octagon.lun; ok $? "octagon closure vs textbook"; }
t_soundness() { $L run tests/soundness.lun; ok $? "soundness audit"; }
t_effects() { for b in $OWN llvm; do LUNULA_BACKEND=$b $L test tests/effects.lun > /dev/null; ok $? "effects with the backend $b"; done; }
t_derive() { python3 tests/derive.py; ok $? "std/derive: =, show, copy and JSON"; }
t_arm64() { python3 tests/arm64.py; ok $? "ARM64 instructions against a table from clang"; }
t_x64() { python3 tests/x64.py; ok $? "x86-64 instructions against a table from clang"
  python3 tests/x64-elf.py; ok $? "Linux x86-64 ELF and tail calls with stack arguments"; }
t_backends() { [ -z "$OWN" ] || python3 tests/backends.py "${BACKENDS:-40}"; ok $? "our own backend and LLVM agree on random programs"; }
t_loops() {
  for b in $OWN llvm; do LUNULA_CHECK=1 LUNULA_BACKEND=$b $L test tests/optimizer.lun > /dev/null; ok $? "a program for each pass of the optimizer, with the backend $b"; done
  for b in $OWN llvm; do
    LUNULA_CHECK=1 LUNULA_BACKEND=$b $L run tests/wraps.lun > /dev/null; ok $? "counters that go past the end of i64, with the backend $b"
    LUNULA_BACKEND=$b $L run tests/wraps.lun index 2>&1 | grep -q "index -9223372036854775808 is out of bounds"; ok $? "and their index has its check, with the backend $b"
  done
  for b in $OWN llvm; do for p in guarded nulls; do LUNULA_CHECK=1 LUNULA_BACKEND=$b $L test tests/$p.lun > /dev/null; ok $? "reads that only happen after a test: $p, with the backend $b"; done; done
  [ -z "$OWN" ] || python3 tests/loops.py "${LOOPS:-30}"; ok $? "loops that our optimizer changes, against LLVM without optimization"
  echo '(defstruct St [n i64]) (var st (St 0)) (defn add [s St, v (Vec i64)] (for [i 0 (.len v)] (+= s.n (at v i)))) (defn main [] (def v (new (Vec i64))) (for [i 0 1000] (.push v i)) (for [r 0 9] (add st v)) (println st.n))' > "$T/global.lun"
  [ -z "$OWN" ] || { $L build --emit-mir-opt "$T/global.lun" -o "$T/global.mir" && grep -q load128 "$T/global.mir"; }; ok $? "a loop over a field of a global struct does several trips at once"
  python3 tests/ranges.py "${RANGES:-8}"; ok $? "tests of one value against numbers become one test, with the same answer natively and as wasm"
  python3 tests/globals.py; ok $? "globals that code uses before they have a value"
  python3 tests/stops.py; ok $? "loops that end with an error or an effect: the message and the handler see what they did"
  [ -z "$OWN" ] || python3 tests/names.py "${NAMES:-60}"; ok $? "objects with several names, against LLVM without optimization"
}
t_overflow() { python3 tests/overflow.py "${OVERFLOW:-12}"; ok $? "--checked-arith: our own backend, LLVM and wasm stop at the same operation"; }
t_net() {
  for b in $OWN llvm; do LUNULA_BACKEND=$b $L test tests/sockets.lun > "$T/net" 2>&1; r=$?; [ $r = 0 ] || cat "$T/net"; ok $r "sockets that listen, accept and end, with the backend $b"; done
  python3 tests/net.py; ok $? "std/net: a client, a server, and both together"
}
t_crypto() {
  python3 tests/cpu.py; ok $? "CPU dispatch, portable and wasm results"
  for b in $OWN llvm; do
    LUNULA_BACKEND=$b LUNULA_HEAP=check $L run tests/crypto.lun > /dev/null; ok $? "std/crypto with the vectors of the RFCs, with the backend $b"
    LUNULA_BACKEND=$b $L test tests/secrets.lun > "$T/s" 2>&1; r=$?; [ $r = 0 ] || cat "$T/s"; ok $r "random bytes, and a comparison in constant time, with the backend $b"
  done
  $L build --target wasm32 tests/crypto.lun -o "$T/crypto.wasm" && node tests/run-wasm.mjs "$T/crypto.wasm" > /dev/null; ok $? "std/crypto as wasm"
  tests/asan.sh tests/crypto.lun > "$T/ca" 2>&1; r=$?; [ $r = 0 ] || cat "$T/ca"; ok $r "AddressSanitizer: crypto"
  python3 tests/secrets.py; ok $? "random bytes come from the system, or the program stops"
}
t_compress() {  # natively, as wasm, with a heap that finds leaks, and with AddressSanitizer
  for b in $OWN llvm; do LUNULA_BACKEND=$b $L run tests/compress.lun > "$T/compress"; ok $? "std/compress: known, damaged and random streams, with the backend $b"; done
  LUNULA_HEAP=check $L build --target wasm32 tests/compress.lun -o "$T/compress.wasm" && node tests/run-wasm.mjs "$T/compress.wasm" > "$T/compress.w" && cmp "$T/compress" "$T/compress.w"; ok $? "native == wasm: tests/compress"
  [ -z "$OWN" ] || LUNULA_HEAP=check $L run tests/compress.lun > /dev/null; ok $? "no leak: tests/compress"
  $L check --strict std/compress.lun > /dev/null; ok $? "check --strict std/compress.lun" # for a client, strict mode skips the library
  tests/asan.sh tests/compress.lun > "$T/za" 2>&1; r=$?; [ $r = 0 ] || cat "$T/za"; ok $r "AddressSanitizer: tests/compress"
  python3 tests/compress.py "${COMPRESS:-2000}"; ok $? "std/compress against zlib and gzip, in both directions"
}
t_regex() {  # natively, as wasm, with a heap that finds leaks, and with AddressSanitizer
  for b in $OWN llvm; do LUNULA_BACKEND=$b $L run tests/regex.lun > "$T/regex"; ok $? "std/regex: each part of a pattern, bad patterns, long texts, with the backend $b"; done
  LUNULA_HEAP=check $L build --target wasm32 tests/regex.lun -o "$T/regex.wasm" && node tests/run-wasm.mjs "$T/regex.wasm" > "$T/regex.w" && cmp "$T/regex" "$T/regex.w"; ok $? "native == wasm: tests/regex"
  [ -z "$OWN" ] || LUNULA_HEAP=check $L run tests/regex.lun > /dev/null; ok $? "no leak: tests/regex"
  $L check --strict std/regex.lun > /dev/null; ok $? "check --strict std/regex.lun"
  tests/asan.sh tests/regex.lun > "$T/ra" 2>&1; r=$?; [ $r = 0 ] || cat "$T/ra"; ok $r "AddressSanitizer: tests/regex"
  python3 tests/regex.py "${REGEX:-5000}"; ok $? "std/regex against a model, Python and node, and its time"
}
t_keys() { python3 tests/keys.py; ok $? "chosen keys do not make a Map slow, and its secret changes nothing else"; }
t_os() { python3 tests/os.py; ok $? "folders, programs, the terminal and waiting"
  python3 tests/lines.py; ok $? "fs/Reader and net/Reader: streams that stay open, and their capabilities"; }
t_utilities() { $L test tests/utilities.lun; ok $? "standard utilities"
  python3 tests/utilities.py; ok $? "log lines on stderr and large integers against Python"; }
t_libraries() { python3 tests/library.py; ok $? "functions of a shared library, loaded at the first call"
  python3 tests/callbacks.py; ok $? "C calls functions of the program"; }
t_hot() { python3 tests/hot.py; ok $? "hot reload"; }
t_lsp() { python3 tests/lsp.py; ok $? "lunula lsp: errors, definitions, types and names in an editor"; }
t_fuzz() { python3 tests/fuzz.py "${FUZZ:-200}"; ok $? "verifier fuzzing"; }

for g in ${*:-$ALL}; do
  case " $ALL " in *" $g "*) ;; *) echo "unknown group $g; choose from: $ALL" >&2; exit 2 ;; esac
done
for g in ${*:-$ALL}; do
  (fail=0; "t_$g"; exit $fail) > "$T/$g.log" 2>&1 &
  pids="$pids $g:$!"
done
fail=0
for p in $pids; do wait "${p#*:}" || fail=1; cat "$T/${p%:*}.log"; done
[ $fail = 0 ] && echo "all passed"
exit $fail
