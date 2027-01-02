# Release protocol

## Versions

Lunula uses [Semantic Versioning](https://semver.org). The number is in `VERSION` in `compiler/main.lun`
and nowhere else in the code.

| Change | Before 1.0 | From 1.0 |
|---|---|---|
| Code that compiled before is refused or behaves differently | minor: `0.1.0` to `0.2.0` | major |
| New feature | minor | minor |
| Bug fix, faster code, better message | patch: `0.1.0` to `0.1.1` | patch |

These are the public parts. A change to one of them is a change for users:

- the syntax and rules in `docs/LANGUAGE.md`
- the public functions in `std/`, and the procedures of `std/lisp`
- commands, options, exit codes, and error codes such as `type_mismatch`
- the wasm interface: export names, `env.lunula_write`, `env.lunula_dom`, `env.lunula_random`

If the prover gets weaker, some `--strict` programs no longer compile. That is a breaking change too.
One exception: to fix a wrong proof is always a patch.

## When a release must stop

Do not release if one of these is true:

- a test group fails on macOS, Linux or Windows
- the fuzzer or `--paranoid` reports `VERIFIER BUG`
- AddressSanitizer reports an error
- the bootstrap does not reach the fixed point
- a benchmark is more than 10% slower than in the last release, and nobody knows why

## Steps

Set the version one time, and use the same shell for all steps:

```sh
V=0.2.0
```

**1. Check the start.** You are on `main`, `git status` is clean, and CI is green.

**2. Test from zero**, longer than usual:

```sh
make clean && make test
make fuzz N=10000
python3 tests/loops.py 1000    # random loops, our backend against LLVM
python3 tests/names.py 1000    # objects with several names, the same
python3 tests/memory.py 1000   # values that go away too early, twice or never
make bench                     # compare with the numbers of the last release
```

**3. Write the version.**

- `compiler/main.lun`: set the number in `VERSION`.
- `CHANGELOG.md`: move the `[Unreleased]` entries to `## [0.2.0] - YYYY-MM-DD`. Leave `[Unreleased]` empty.
  For a breaking change, write what the user must do.
- `docs/ROADMAP.md`: remove what is done.

**4. Try the archive** on your computer. `make dist` packs it, unpacks it in an empty folder, and runs a program with
it. It refuses a version that has no section in the changelog.

```sh
make test && make dist
```

**5. Commit and tag.**

```sh
git commit -am "Release $V"
git tag -a "v$V" -m "Lunula $V"
```

**6. Push.** The tag is public after this step. Look at it one more time.

```sh
git push origin main "v$V"
```

The tag starts `.github/workflows/release.yml`. It tests and packs Lunula on macOS arm64, Linux x86-64,
Linux arm64 and Windows x86-64, and makes a **draft** release with the four archives and the notes from the changelog. Only people with write access see the draft.
If one system fails, there is no draft: see "Bad release".

The Windows job transfers the PE compiler from macOS, compares it byte for byte with a native rebuild
and runs the tests before packing the zip. The zip contains `lunula.exe`, `lunula-hot.exe`, the library,
examples and documentation. Its smoke test runs outside the checkout. The audit uses Git Bash on the test runner.

The Unix archives work on macOS 11 or later, and on Linux with glibc 2.34 or later (Debian 12, Ubuntu 22.04). The macOS
limit is `MACOSX_DEPLOYMENT_TARGET` in the workflow. The Linux limit comes from the Ubuntu version of the runner.

**7. Publish the draft** when it has four archives and four `.sha256` files:

```sh
gh release view "v$V"
gh release edit "v$V" --draft=false
```

**8. Check the result.** Download one archive from the release page, unpack it, and run `bin/lunula run examples/hello.lun`.

To see if the archives build without a release, start the workflow by hand: `gh workflow run release.yml`.
It publishes nothing.

## Urgent fix

A wrong proof, a memory error, or a miscompiled program does not wait for the next release.

1. Make a branch from the last tag: `git switch -c fix-name v0.2.0`.
2. Add a test that fails. Fix the bug. Change nothing else.
3. Do the steps above with the next patch number. In step 6, push the branch in place of `main`.
4. Merge the branch into `main`.

## Bad release

Never move or reuse a tag that is public. Release the next patch version. In the changelog, write
`[0.2.0] - YYYY-MM-DD - do not use` and the reason, and mark the old release on GitHub:
`gh release edit v0.2.0 --prerelease`.

## Before the first public release

- [ ] Create the GitHub repository, and see CI pass on macOS and Linux.
