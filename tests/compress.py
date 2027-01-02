#!/usr/bin/env python3
"""std/compress against zlib of Python and the program gzip, in both directions, with damaged and hand-made streams."""
import gzip
import os
import random
import shutil
import subprocess
import sys
import tempfile
import zlib

LUNULA = 'bin/lunula.exe' if sys.platform == 'win32' else 'bin/lunula'
CUT, OVER, BACK = 'the data ends too early', 'the output is larger', 'a match starts before the output'
TABLE, CODE = 'the code lengths of a block are not valid', 'the data has a code without a meaning'
WBITS = {'raw': -15, 'zlib': 15, 'gzip': 31}
ANSWER = r'''
(defn digit [c i64] -> i64 (if (>= c \a) (- c 87) (- c \0)))
(defn unhex [s str] -> Bytes
  (def b (new Bytes (/ (.len s) 2)))
  (for [i 0 (/ (.len s) 2)] (.push b (+ (* (digit (at s (* i 2))) 16) (digit (at s (+ (* i 2) 1))))))
  b)
(defn show [r (Result Bytes str)] -> str :with [pure] (match r ((Ok b) (str "ok " (enc/hex b))) ((Err e) e)))
(defn answer [line str] -> str :with [pure]
  (def w (str/split line 32))
  (def op (at w 0)) (def limit (str/to-i64 (at w 1))) (def b (unhex (at w 2)))
  (cond ((= op "raw") (show (compress/deflate-decode b limit)))
        ((= op "zlib") (show (compress/zlib-decode b limit)))
        ((= op "gzip") (show (compress/gzip-decode b limit)))
        ((= op "to-raw") (show (Ok (compress/deflate-encode b))))
        ((= op "to-zlib") (show (Ok (compress/zlib-encode b))))
        ((= op "to-gzip") (show (Ok (compress/gzip-encode b))))
        (else (panic op))))
'''
STRICT = r'''
(defn size [r (Result Bytes str)] -> i64 :with [pure] (match r ((Ok b) (.len b)) ((Err e) (- 0 (.len e)))))
(defn main [] :with [pure]
  (def b (Bytes/from-str "strict"))
  (println (size (compress/deflate-decode (compress/deflate-encode b) 6)) (size (compress/zlib-decode (compress/zlib-encode b) 6))
           (size (compress/gzip-decode (compress/gzip-encode b) 6))))
'''
STDIN = r'''
(defn main []
  (def input (fs/stdin))
  (loop
    (match (.line input)
      ((Ok line) (match line ((Some s) (println (answer s))) (None (return))))
      ((Err e) (panic (str e))))))
'''
rng = random.Random(1951)


def reference(kind, data, limit):
    """What zlib says: the output, or None. Members of gzip follow one another, and nothing else can follow a stream."""
    out = b''
    while True:
        z = zlib.decompressobj(WBITS[kind])
        try:
            out += z.decompress(data, limit - len(out) + 1)
            # At the limit, zlib can need one more call to see the end.
            while not z.eof and z.unconsumed_tail and len(out) <= limit:
                out += z.decompress(z.unconsumed_tail, limit - len(out) + 1)
        except zlib.error:
            return None
        if not z.eof or len(out) > limit:
            return None
        data = z.unused_data
        if not data:
            return out
        if kind != 'gzip':
            return None


def pack(kind, data, level=6, strategy=0, memory=8):
    z = zlib.compressobj(level, zlib.DEFLATED, WBITS[kind], memory, strategy)
    return z.compress(data) + z.flush()


class Bits:
    """A stream by hand. Huffman codes go in with their highest bit first."""
    def __init__(self):
        self.bits = []

    def put(self, value, count):
        self.bits += [value >> i & 1 for i in range(count)]
        return self

    def code(self, value, count):
        self.bits += [value >> i & 1 for i in reversed(range(count))]
        return self

    def fixed(self, symbol):
        for first, last, base, count in [(0, 143, 48, 8), (144, 255, 400, 9), (256, 279, 0, 7), (280, 287, 192, 8)]:
            if first <= symbol <= last:
                return self.code(base + symbol - first, count)

    def tables(self, lit, dist, items, lengths, hlit=None, hdist=None):
        """A dynamic block: `lengths` has the lengths of the codes for lengths, `items` the pairs (symbol, extra bits)."""
        self.put(1, 1).put(2, 2).put(lit - 257 if hlit is None else hlit, 5).put(dist - 1 if hdist is None else hdist, 5).put(15, 4)
        for s in [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]:
            self.put(lengths.get(s, 0), 3)
        codes = canonical(lengths)
        for symbol, *more in items:
            self.code(*codes[symbol])
            if more:
                self.put(more[0], {16: 2, 17: 3, 18: 7}[symbol])
        return self

    def done(self):
        bits = self.bits + [0] * (-len(self.bits) % 8)
        return bytes(sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8))


def canonical(lengths):
    codes, code = {}, 0
    for count in range(1, 16):
        for symbol in sorted(s for s in lengths if lengths[s] == count):
            codes[symbol] = code, count
            code += 1
        code <<= 1
    return codes


def by_hand():
    """Pairs (stream, limit, answer): a start of the answer, or the output."""
    def fixed():
        return Bits().put(1, 1).put(1, 2)
    one, two = {0: 1, 1: 1}, {0: 2, 1: 2, 2: 2, 18: 2}
    zeros = lambda n: [(18, 127)] * (n // 138) + ([(18, n % 138 - 11)] if n % 138 > 10 else [(0,)] * (n % 138))
    lit = zeros(97) + [(1,)] + zeros(158) + [(1,)]           # `a` and the end, both of 1 bit
    yield Bits().tables(257, 1, lit + [(0,)], two).code(0, 1).code(1, 1).done(), 9, b'a'  # no distance at all
    three = zeros(97) + [(2,)] + zeros(158) + [(2,), (1,)]   # `a`, the end, and the length 3
    yield Bits().tables(258, 1, three + [(1,)], two).code(2, 2).code(0, 1).code(0, 1).code(3, 2).done(), 9, b'aaaa'
    yield Bits().tables(258, 1, three + [(1,)], two).code(2, 2).code(0, 1).code(1, 1).code(3, 2).put(0, 32).done(), 9, CODE
    yield Bits().tables(258, 1, three + [(0,)], two).code(2, 2).code(0, 1).code(0, 1).code(3, 2).put(0, 32).done(), 9, CODE
    yield Bits().tables(257, 1, zeros(97) + [(2,)] + zeros(158) + [(2,), (0,)], two).put(0, 32).done(), 9, TABLE
    yield Bits().tables(257, 1, zeros(95) + [(1,)] * 3 + zeros(158) + [(1,), (0,)], two).put(0, 32).done(), 9, TABLE
    yield Bits().tables(258, 2, three + [(2,), (2,)], two).put(0, 32).done(), 9, TABLE
    yield Bits().tables(257, 1, zeros(257) + [(0,)], two).put(0, 32).done(), 9, 'a block has no code for its end'
    yield Bits().tables(257, 1, lit + [(18, 0)], two).put(0, 32).done(), 9, TABLE  # the run goes past the last length
    yield Bits().tables(257, 1, [(16, 0)], {16: 1, 0: 1}).put(0, 64).done(), 9, TABLE  # nothing to repeat
    yield Bits().tables(257, 1, [], {0: 1}).put(0, 64).done(), 9, TABLE
    yield Bits().tables(257, 1, [], {0: 1, 1: 1, 2: 1}).put(0, 64).done(), 9, TABLE
    yield Bits().tables(257, 1, [], one, hlit=30).put(0, 400).done(), 9, TABLE
    yield Bits().tables(257, 1, [], one, hdist=30).put(0, 400).done(), 9, TABLE
    for symbol in (286, 287):
        yield fixed().fixed(97).fixed(symbol).put(0, 64).done(), 9, CODE
    for distance in (30, 31):
        yield fixed().fixed(97).fixed(257).code(distance, 5).put(0, 64).done(), 9, CODE
    yield fixed().fixed(97).fixed(257).code(1, 5).fixed(256).done(), 9, BACK
    yield fixed().fixed(257).code(0, 5).fixed(256).done(), 9, BACK
    yield fixed().fixed(97).fixed(284).put(31, 5).code(0, 5).fixed(256).done(), 259, b'a' * 259  # 258 in its long form
    text = bytes(rng.randrange(256) for _ in range(32768))
    stored = b'\0' + (32768).to_bytes(2, 'little') + (32767).to_bytes(2, 'little') + text
    far = fixed().fixed(258).code(29, 5).put(8191, 13).fixed(256).done()
    yield stored + far, 40000, text + text[:4]               # the largest distance
    yield stored[:1] + (32767).to_bytes(2, 'little') + (32768).to_bytes(2, 'little') + text[1:] + far, 40000, BACK


def texts():
    words = b'the quick brown fox jumps over a lazy dog and then \n'.split(b' ')
    yield from (b'', b'a', b'ab', b'abc', b'aaaa', bytes(range(256)))
    for n in (258, 259, 1000, 70000):
        yield b'z' * n
        yield bytes(rng.randrange(256) for _ in range(n))
        yield b' '.join(rng.choice(words) for _ in range(n // 4))
    yield bytes(min(255, int(rng.expovariate(0.1))) for _ in range(40000))
    block = bytes(rng.randrange(256) for _ in range(32768))
    yield block + block + block[:-1] + block                 # copies from 32768 and 32767 bytes back
    yield block + b'!' + block                               # one byte too far
    counts = [1, 1]                                          # the code of a Fibonacci text wants more than 15 bits
    while len(counts) < 22:
        counts.append(counts[-1] + counts[-2])
    deep = bytearray(b''.join(bytes([i]) * n for i, n in enumerate(counts)))
    rng.shuffle(deep)
    yield bytes(deep)


def ask(exe, lines):
    """One answer for each line. An answer that is no output is a message."""
    r = subprocess.run([exe], input='\n'.join(lines) + '\n', capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, (r.returncode, r.stderr[-500:])
    answers = r.stdout.splitlines()
    assert len(answers) == len(lines), (len(answers), len(lines), r.stderr[-500:])
    return answers


def line(kind, limit, data):
    return f'{kind} {limit} {data.hex()}'


def ok(data):
    return 'ok ' + data.hex()


def compare(exe, cases):
    """Each case is (kind, data, limit). The answer is a start of the message, or None: then zlib decides."""
    accepted = 0
    for (kind, data, limit, want), got in zip(cases, ask(exe, [line(k, n, d) for k, d, n, _ in cases])):
        out = reference(kind, data, limit)
        accepted += out is not None
        if out is None:
            assert got[:3] != 'ok ' and got.startswith(want or ''), (kind, data.hex()[:400], limit, want, got[:200])
        else:
            assert got == ok(out) and want is None, (kind, data.hex()[:400], limit, want, got[:200], out[:40])
    return accepted


def header(flags, data, extra=b'', name=b'', comment=b'', bad=0):
    h = b'\x1f\x8b\x08' + bytes([flags]) + b'\1\2\3\4\0\3'
    h += len(extra).to_bytes(2, 'little') + extra if flags & 4 else b''
    h += name + b'\0' if flags & 8 else b''
    h += comment + b'\0' if flags & 16 else b''
    h += ((zlib.crc32(h) ^ bad) & 65535).to_bytes(2, 'little') if flags & 2 else b''
    return h + pack('raw', data) + zlib.crc32(data).to_bytes(4, 'little') + len(data).to_bytes(4, 'little')


def decode(exe):
    cases = []
    for data, limit, want in by_hand():
        good = isinstance(want, bytes)
        assert reference('raw', data, limit) == (want if good else None), (data.hex()[:400], want)
        cases.append(('raw', data, limit, None if good else want))
        if good:
            cases.append(('raw', data, len(want) - 1, OVER))
    for text in texts():
        for kind in WBITS:
            for data in {pack(kind, text, level, strategy) for level, strategy in [(0, 0), (1, 0), (6, 0), (9, 0), (6, zlib.Z_FIXED), (6, zlib.Z_HUFFMAN_ONLY), (6, zlib.Z_RLE)]}:
                cases.append((kind, data, len(text), None))
                cases.append((kind, data + b'x', len(text), 'there is data after the end'))
                if text:
                    cases.append((kind, data, len(text) - 1, OVER))
    for flags in range(32):
        data = header(flags, b'hello', b'AB\1\0x' * 9, b'na me', b'a comment')
        cases.append(('gzip', data, 5, None))
        cases += [('gzip', data[:i], 5, CUT) for i in range(len(data))]
        cases.append(('gzip', data + header(31 - flags, b'hello', b'', b'', b''), 10, None))
        cases.append(('gzip', data + data, 9, OVER))
        if flags & 2:
            cases.append(('gzip', header(flags, b'hello', bad=1), 5, 'the checksum of the header'))
    back = fixed_back()                                      # the second member looks into the first one
    cases.append(('gzip', header(0, b'hello') + back, 99, BACK))
    print(compare(exe, cases), 'of', len(cases), 'known streams are good')


def fixed_back():
    return b'\x1f\x8b\x08\0\0\0\0\0\0\3' + Bits().put(1, 1).put(1, 2).fixed(257).code(0, 5).fixed(256).done() + bytes(8)


def damaged(exe, rounds):
    seeds = [pack(kind, text, level, strategy, memory)[:3000] for kind in WBITS for text in texts() if text
             for level, strategy, memory in [(6, 0, 8), (9, 0, 1), (6, zlib.Z_FIXED, 8)]]
    seeds = [(kind, s) for s, kind in zip(seeds, [k for k in WBITS for _ in range(len(seeds) // 3)])]
    cases = []
    for kind, data in seeds:                                 # a stream that was cut is never complete
        whole = reference(kind, data, 1 << 20) is not None
        for i in {rng.randrange(len(data)) for _ in range(8)} | ({len(data) - 1} if whole else set()):
            cases.append((kind, data[:i], 1 << 20, CUT))
    for _ in range(rounds):
        kind, data = rng.choice(seeds)
        data = bytearray(data)
        for _ in range(rng.choice([1, 1, 2, 5])):
            # The header of a block is the part with the most rules, so it gets half of the changes.
            at = rng.randrange(min(len(data), 80) if rng.random() < 0.5 else len(data))
            data[at] ^= 1 << rng.randrange(8)
        cases.append((kind, bytes(data), rng.choice([0, 10, 1000, 100000]), None))
    for _ in range(rounds):                                  # a dynamic block with random content, and random bytes
        data = bytes([rng.choice([4, 5, rng.randrange(256)])]) + bytes(rng.randrange(256) for _ in range(rng.randrange(60)))
        cases.append(('raw', data, 500, None))
    accepted = compare(exe, cases)
    print(f'{len(cases)} cut, changed and random streams: {accepted} are good for zlib and for us')
    return cases


def bomb(exe):
    """A small file with a large content: the limit stops it, in many members too."""
    data = gzip.compress(bytes(50_000_000))
    many = gzip.compress(bytes(1000)) * 2000
    empty = b'\0\0\0\xff\xff' * 200_000 + b'\3\0'            # many blocks without content
    got = ask(exe, [line('gzip', 1000, data), line('gzip', 1_500_000, many), line('raw', 0, empty)])
    assert got[0].startswith(OVER) and got[1].startswith(OVER) and got[2] == 'ok ', [g[:80] for g in got]
    print('small files with a large content stop at the limit')


def tools(exe, folder):
    tool = shutil.which('gzip')
    if not tool:
        print('no gzip here: its streams are not compared')
        return
    path = os.path.join(folder, 'a name.txt')
    for text in texts():
        with open(path, 'wb') as f:
            f.write(text)
        made = [subprocess.run([tool, '-c', level, path], stdout=subprocess.PIPE, check=True).stdout for level in ('-1', '-9')]
        for got in ask(exe, [line('gzip', len(text), m) for m in made]):
            assert got == ok(text), (len(text), got[:200])
    print('we read the files of gzip')


def encode(exe, folder):
    """zlib and gzip read what we write, and it is nearly as short as what zlib writes."""
    cases = [(kind, text) for text in texts() for kind in WBITS]
    for _ in range(200):                                     # many short texts with few letters
        text = bytes(rng.choice(b'abc') for _ in range(rng.randrange(400)))
        cases.append((rng.choice(list(WBITS)), text))
    made = [bytes.fromhex(a[3:]) for a in ask(exe, [line('to-' + kind, 0, text) for kind, text in cases])]
    for (kind, text), data in zip(cases, made):
        assert reference(kind, data, len(text)) == text, (kind, len(text), data.hex()[:400])
        most = min(len(pack(kind, text)) * 1.05 + 8, len(text) + 23 + 5 * (len(text) // 32768))
        assert len(data) <= most, (kind, text[:40], len(text), len(data), most)
    back = ask(exe, [line(kind, len(text), data) for (kind, text), data in zip(cases, made)])
    assert back == [ok(text) for _, text in cases]
    tool, path = shutil.which('gzip'), os.path.join(folder, 'ours.gz')
    for (kind, text), data in zip(cases, made):
        if tool and kind == 'gzip':
            with open(path, 'wb') as f:
                f.write(data)
            assert subprocess.run([tool, '-dc', path], stdout=subprocess.PIPE, check=True).stdout == text
    print(f'{len(cases)} texts come back from zlib, from us' + (' and from gzip -d' if tool else ''))


def same_as_wasm(exe, folder, cases):
    lines = [line(k, n, d) for k, d, n, _ in cases if len(d) < 400]
    lines = lines[:150] + lines[-150:] + [line('to-' + kind, 0, text) for kind in WBITS for text in texts() if len(text) < 1001]
    source = os.path.join(folder, 'wasm.lun')
    with open(source, 'w') as f:
        f.write(ANSWER + '(defn main [] (each [s [' + '\n'.join(f'"{s}"' for s in lines) + ']] (println (answer s))))')
    subprocess.run([LUNULA, 'build', '--target', 'wasm32', source, '-o', source + '.wasm'], check=True)
    r = subprocess.run(['node', 'tests/run-wasm.mjs', source + '.wasm'], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and r.stdout.splitlines() == ask(exe, lines), r.stderr[-500:]
    print(len(lines), 'answers are the same as wasm')


def strict(folder):
    source = os.path.join(folder, 'strict.lun')
    with open(source, 'w') as f:
        f.write(STRICT)
    for option in ([], ['--checked-arith']):
        r = subprocess.run([LUNULA, 'build', '--strict', *option, source, '-o', source + '.exe'], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert subprocess.check_output([source + '.exe'], text=True).strip() == '666'


with tempfile.TemporaryDirectory() as folder:
    strict(folder)
    source, program = os.path.join(folder, 'answer.lun'), os.path.join(folder, 'answer.exe')
    with open(source, 'w') as f:
        f.write(ANSWER + STDIN)
    subprocess.run([LUNULA, 'build', source, '-o', program], check=True)
    decode(program)
    encode(program, folder)
    bomb(program)
    tools(program, folder)
    same_as_wasm(program, folder, damaged(program, int(sys.argv[1]) if len(sys.argv) > 1 else 2000))
