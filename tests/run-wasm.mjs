// node tests/run-wasm.mjs file.wasm [export [expected [args...]]]
import { readFileSync } from 'node:fs';
const [file, fn = 'main', want, ...args] = process.argv.slice(2);
let mem, seed = process.env.LUNULA_HASH_SEED;               // the same secrets in each run, for tests
const env = {
  lunula_write(fd, p, n) {
    const text = new Uint8Array(mem.buffer, Number(p), Number(n)).slice(); // a copy: a full pipe on Linux takes it later
    (fd === 2n ? process.stderr : process.stdout).write(text);
  },
  lunula_random: () => seed ? (seed = BigInt.asIntN(64, BigInt(seed) * 6364136223846793005n + 1442695040888963407n)) : crypto.getRandomValues(new BigInt64Array(1))[0],
};
const { instance } = await WebAssembly.instantiate(readFileSync(file), { env });
mem = instance.exports.memory;
const r = instance.exports[fn](...args.map(BigInt));
instance.exports.check_end?.();                            // built with LUNULA_HEAP=check
if (r !== undefined) console.log(String(r));
if (want !== undefined && String(r) !== want) { console.error(`expected ${want}, got ${r}`); process.exit(1); }
