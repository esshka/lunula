#!/usr/bin/env python3
"""Lunula seed: translates the subset of Lunula used by compiler/*.lun to C.

This exists only to build the very first compiler binary from readable source.
Nothing it emits survives: the seed-built compiler compiles the real compiler,
and that one compiles itself again (see boot/bootstrap.sh).

Subset: i64/bool/str, Vec, Map, StringBuilder, Bytes, structs, plain functions.
No generics, enums, closures, floats, macros or safety checks beyond bounds.
"""
import os, re, sys

class Sym(str): pass
class Kw(str): pass
class Str(str): pass
class V(list): pass

TOK = re.compile(r'''[\s,]+|;[^\n]*|"(?:\\.|[^"\\])*"|[()\[\]]|[^\s,()\[\]";]+''')
ESC = {'n': '\n', 't': '\t', 'r': '\r', '0': '\0', '"': '"', '\\': '\\'}

def read(src, fname):
    stack, line = [[]], 1
    for m in TOK.finditer(src):
        t = m.group(0)
        if t[0] in ' \t\r\n,;': pass
        elif t in '([':
            n = V() if t == '[' else L()
            n.line, n.file = line, fname
            stack.append(n)
        elif t in ')]':
            n = stack.pop(); stack[-1].append(n)
        elif t[0] == '"':
            stack[-1].append(Str(re.sub(r'\\(.)', lambda k: ESC[k.group(1)], t[1:-1], flags=re.S)))
        elif re.fullmatch(r'-?\d+', t): stack[-1].append(int(t))
        elif re.fullmatch(r'0x[0-9a-fA-F]+', t): stack[-1].append(int(t, 16))
        elif t[0] == ':': stack[-1].append(Kw(t[1:]))
        else: stack[-1].append(Sym(t))
        line += t.count('\n')
    if len(stack) != 1: sys.exit(f'{fname}: unbalanced (opened at line {stack[-1].line})')
    return stack[0]

class L(list): pass

def die(x, msg): sys.exit(f"{getattr(x,'file','?')}:{getattr(x,'line','?')}: seed: {msg}: {str(x)[:140]}")
def mang(s): return re.sub(r'[^A-Za-z0-9]', lambda m: '_%x_' % ord(m.group(0)), s)

structs, fns, consts, globs = {}, {}, {}, {}
strs = {}
uid = 0

def ty(x):
    if isinstance(x, list): return tuple([str(x[0])] + [ty(a) for a in x[1:]])
    return str(x)

BUILTIN = {
 'str/len': 'i64', 'str/slice': 'str', 'str/byte-at': 'i64', 'str/from-i64': 'str', 'str/to-i64': 'i64',
 'str/concat': 'str', 'str/trim': 'str', 'str/starts-with': 'bool', 'str/contains': 'bool', 'str/last-index': 'i64',
 'str/f64-bits': 'i64', 'fs/read-text': 'str', 'fs/read-into': 'bool', 'fs/write-text': 'bool', 'fs/write-bytes': 'bool', 'fs/write-program': 'bool', 'fs/write-temp': 'str', 'fs/exists': 'bool', 'fs/real-path': 'str', 'fs/same-file': 'bool', 'fs/is-device': 'bool',
 'sys/arg': 'str', 'sys/argc': 'i64', 'sys/exec': 'i64', 'sys/env': 'str', 'sys/exit': 'never', 'sys/pid': 'i64', 'sys/host': 'str',
 'sys/read-line': 'str', 'panic': 'never', 'print-raw': 'void', 'eprint-raw': 'void',
}
BINOP = {'*': '*', '/': '/', '%': '%', 'bit-and': '&', 'bit-or': '|', 'bit-xor': '^', '<<': '<<', '>>': '>>'}
CMP = {'<': '<', '<=': '<=', '>': '>', '>=': '>='}

class Fn:
    def __init__(s): s.scopes = [{}]
    def look(s, n):
        for sc in reversed(s.scopes):
            if n in sc: return sc[n]

def bind(f, n, t):
    global uid; uid += 1
    c = f'l{uid}_{mang(n)}'; f.scopes[-1][str(n)] = (c, t); return c

def body(f, forms, new=True):
    """statement-expression for a sequence; returns (code, type)"""
    if new: f.scopes.append({})
    out, t = [], 'void'
    for i, x in enumerate(forms):
        if isinstance(x, L) and x and x[0] in ('def', 'var'):
            c, t0 = ex(f, x[2]); n = bind(f, x[1], t0)
            out.append(f'int64_t {n} = {c};'); t = 'void'
        else:
            c, t = ex(f, x); out.append(c + ';')
    if new: f.scopes.pop()
    if t in ('void', 'never'): out.append('(int64_t)0;')
    return '({' + ' '.join(out) + '})', t

def cstr(s):
    if s not in strs: strs[s] = len(strs)
    return f'((int64_t)&S{strs[s]})'

def fold(f, op, xs):
    c, t = ex(f, xs[0])
    if len(xs) == 1 and op == '-': return f'(-{c})', 'i64'
    for x in xs[1:]: c = f'({c} {op} {ex(f, x)[0]})'
    return c, 'i64'

def ex(f, x):
    if isinstance(x, bool): die(x, 'bool')
    if isinstance(x, int): return f'INT64_C({x})' if x > -(1 << 63) else 'INT64_MIN', 'i64'
    if isinstance(x, Str): return cstr(x), 'str'
    if isinstance(x, Sym):
        if x == 'true': return '1', 'bool'
        if x == 'false': return '0', 'bool'
        v = f.look(x)
        if v: return v
        if x in consts: return ex(f, consts[x])
        if x in globs: return 'g_' + mang(x), globs[x]
        die(x, 'unbound ' + x)
    if not isinstance(x, L): die(x, 'bad expr')
    h, a = x[0], x[1:]
    if h == 'do': return body(f, a)
    if h == 'if-target' and a[0] == 'windows': return ex(f, a[2])  # stage zero runs on Unix
    if h == 'let':
        f.scopes.append({}); pre, bs, i = '', a[0], 0
        while i < len(bs):
            if bs[i] == 'mut': i += 1
            c, t = ex(f, bs[i + 1]); pre += f'int64_t {bind(f, bs[i], t)} = {c}; '; i += 2
        c, t = body(f, a[1:]); f.scopes.pop()
        return '({' + pre + c + ';})', t
    if h == 'if':
        c = ex(f, a[0])[0]; p, t = ex(f, a[1])
        if len(a) < 3: return f'({{ if ({c}) {{ {p}; }} (int64_t)0; }})', 'void'
        q, t2 = ex(f, a[2])
        return f'({c} ? {p} : {q})', (t2 if t == 'never' else t)
    if h in ('when', 'unless'):
        c = ex(f, a[0])[0]; b, _ = body(f, a[1:])
        return f'({{ if ({"!" if h == "unless" else ""}({c})) {{ {b}; }} (int64_t)0; }})', 'void'
    if h == 'cond':
        code, t, close = '', 'void', 0
        for cl in a:
            if cl[0] == 'else': c = '1'
            else: c = ex(f, cl[0])[0]
            b, bt = body(f, cl[1:])
            if t in ('void', 'never'): t = bt if bt != 'never' or t == 'void' else t
            code += f'({c} ? {b} : '; close += 1
        return code + '(int64_t)0' + ')' * close, t
    if h == 'while':
        return f'({{ while ({ex(f, a[0])[0]}) {{ {body(f, a[1:])[0]}; }} (int64_t)0; }})', 'void'
    if h == 'for':
        f.scopes.append({}); lo = ex(f, a[0][1])[0]; hi = ex(f, a[0][2])[0]; i = bind(f, a[0][0], 'i64')
        b = body(f, a[1:])[0]; f.scopes.pop()
        return f'({{ int64_t {i}h = {hi}; for (int64_t {i} = {lo}; {i} < {i}h; {i}++) {{ {b}; }} (int64_t)0; }})', 'void'
    if h == 'break': return '({ break; (int64_t)0; })', 'never'
    if h == 'continue': return '({ continue; (int64_t)0; })', 'never'
    if h == 'return': return f'({{ return {ex(f, a[0])[0] if a else 0}; (int64_t)0; }})', 'never'
    if h == 'and': return '(' + ' && '.join(ex(f, y)[0] for y in a) + ')', 'bool'
    if h == 'or': return '(' + ' || '.join(ex(f, y)[0] for y in a) + ')', 'bool'
    if h == 'not': return f'(!{ex(f, a[0])[0]})', 'bool'
    if h == 'the': return ex(f, a[1])[0], ty(a[0])
    if h == 'as': return ex(f, a[1])[0], ty(a[0])
    if h == 'set!': return assign(f, a[0], ex(f, a[1])[0]), 'void'
    if h in ('+=', '-='):
        c, _ = ex(f, a[0]); return assign(f, a[0], f'({c} {h[0]} {ex(f, a[1])[0]})'), 'void'
    if h == 'inc!': return assign(f, a[0], f'({ex(f, a[0])[0]} + 1)'), 'void'
    if h == 'dec!': return assign(f, a[0], f'({ex(f, a[0])[0]} - 1)'), 'void'
    if h == 'at':
        v, t = ex(f, a[0]); i = ex(f, a[1])[0]
        if t == 'str': return f'str_at({v}, {i})', 'i64'
        if t == 'Bytes': return f'bytes_at({v}, {i})', 'i64'
        if t[0] != 'Vec': die(x, f'at on {t}')
        return f'vec_at({v}, {i}, __LINE__)', t[1]
    if h == 'new':
        t = ty(a[0]); k = t if isinstance(t, str) else t[0]
        return {'Vec': 'vec_new()', 'Map': 'map_new()', 'StringBuilder': 'sb_new()', 'Bytes': 'sb_new()'}[k], t
    if h == 'str':
        c = 'sb_new()'
        for y in a:
            v, t = ex(f, y); c = f'{"sb_i" if t in ("i64", "bool") else "sb_s"}({c}, {v})'
        return f'sb_fin({c})', 'str'
    if h in ('println', 'eprintln', 'print'):
        s = ex(f, L([Sym('str')] + a + ([Str('\n')] if h != 'print' else [])))[0]
        return f'{"f_eprint_2d_raw" if h == "eprintln" else "f_print_2d_raw"}({s})', 'void'
    if h in ('+', '-') or h in BINOP: return fold(f, h if h in '+-' else BINOP[h], a)
    if h == 'bit-not': return f'(~{ex(f, a[0])[0]})', 'i64'
    if h in ('=', '!='):
        p, t = ex(f, a[0]); q = ex(f, a[1])[0]
        if t == 'str': return f'({"!" if h == "!=" else ""}str_eq({p}, {q}))', 'bool'
        return f'({p} {"==" if h == "=" else "!="} {q})', 'bool'
    if h in CMP: return f'({ex(f, a[0])[0]} {h} {ex(f, a[1])[0]})', 'bool'
    if isinstance(h, Sym) and h[0] == '.' and len(h) > 1:
        o, t = ex(f, a[0]); m = h[1:]; r = [ex(f, y)[0] for y in a[1:]]
        if t in structs:
            names = [n for n, _ in structs[t]]
            if m not in names: die(x, f'no field {m} in {t}')
            i = names.index(m); return f'(((int64_t*){o})[{i}])', structs[t][i][1]
        k = t if isinstance(t, str) else t[0]
        if m == 'len': return (f'((int64_t*){o})[0]' if t == 'str' else f'((int64_t*){o})[1]'), 'i64'
        T = {('Vec', 'push'): 'void', ('Vec', 'pop'): t[1] if k == 'Vec' else 0, ('Vec', 'clear'): 'void', ('Vec', 'truncate'): 'void',
             ('Map', 'put'): 'void', ('Map', 'get-or'): t[2] if k == 'Map' else 0, ('Map', 'has'): 'bool',
             ('StringBuilder', 'push'): 'void', ('StringBuilder', 'push-byte'): 'void', ('StringBuilder', 'push-i64'): 'void',
             ('StringBuilder', 'finish'): 'str', ('StringBuilder', 'clear'): 'void',
             ('Bytes', 'push'): 'void', ('Bytes', 'append'): 'void', ('Bytes', 'clear'): 'void', ('Bytes', 'to-str'): 'str'}
        if (k, m) not in T: die(x, f'no method {m} on {t}')
        fn = {'StringBuilder': 'sb', 'Bytes': 'by'}.get(k, k.lower())
        return f'{fn}_{mang(m)}({", ".join([o] + r)})', T[(k, m)]
    if h in structs:
        vals = {}
        for i in range(0, len(a), 2): vals[str(a[i])] = ex(f, a[i + 1])[0]
        fs = structs[h]
        if set(vals) != {n for n, _ in fs}: die(x, f'fields of {h}: {set(n for n, _ in fs) ^ set(vals)}')
        s = '({ int64_t* o = malloc(%d);' % (8 * len(fs))
        for i, (n, _) in enumerate(fs): s += f' o[{i}] = {vals[n]};'
        return s.replace('int64_t* o', 'int64_t* o') + ' (int64_t)o; })', str(h)
    if h in fns:
        if len(fns[h][0]) != len(a): die(x, 'arity')
        return f'f_{mang(h)}({", ".join(ex(f, y)[0] for y in a)})', fns[h][1]
    if h in BUILTIN: return f'f_{mang(h)}({", ".join(ex(f, y)[0] for y in a)})', BUILTIN[h]
    die(x, f'unknown form {h}')

def assign(f, t, v):
    if isinstance(t, L) and t[0] == 'at':
        o, ot = ex(f, t[1]); i = ex(f, t[2])[0]
        if ot == 'Bytes': return f'bytes_set({o}, {i}, {v})'
        return f'(vec_at({o}, {i}, __LINE__) = {v})'
    return f'({ex(f, t)[0]} = {v})'

RT = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#define I int64_t
#define P(x) ((I*)(x))
static int g_argc; static char** g_argv;
static I mkstr(const char* s, I n) { I* p = malloc(n + 9); p[0] = n; memcpy(p + 1, s, n); ((char*)(p + 1))[n] = 0; return (I)p; }
static char* cs(I s) { return (char*)(P(s) + 1); }
static void f_eprint_2d_raw(I s) { fwrite(cs(s), 1, *P(s), stderr); }
static void f_print_2d_raw(I s) { fwrite(cs(s), 1, *P(s), stdout); fflush(stdout); }
static I f_panic(I s) { fprintf(stderr, "seed panic: %s\n", cs(s)); abort(); }
static I f_sys_2f_exit(I c) { exit((int)c); }
static I str_eq(I a, I b) { return *P(a) == *P(b) && !memcmp(cs(a), cs(b), *P(a)); }
static I str_at(I s, I i) { if ((uint64_t)i >= (uint64_t)*P(s)) { fprintf(stderr, "seed: str index\n"); abort(); } return ((unsigned char*)cs(s))[i]; }
static I f_str_2f_len(I s) { return *P(s); }
static I f_str_2f_byte_2d_at(I s, I i) { return (uint64_t)i >= (uint64_t)*P(s) ? 0 : ((unsigned char*)cs(s))[i]; }
static I f_str_2f_slice(I s, I a, I b) { I n = *P(s); if (a < 0) a = 0; if (b > n) b = n; if (a > b) a = b; return mkstr(cs(s) + a, b - a); }
static I f_str_2f_from_2d_i64(I v) { char b[32]; return mkstr(b, snprintf(b, 32, "%lld", (long long)v)); }
static I f_str_2f_to_2d_i64(I s) { return strtoll(cs(s), 0, 10); }
static I f_str_2f_concat(I a, I b) { I* p = malloc(*P(a) + *P(b) + 9); p[0] = *P(a) + *P(b); memcpy(p + 1, cs(a), *P(a)); memcpy((char*)(p + 1) + *P(a), cs(b), *P(b) + 1); return (I)p; }
static I f_str_2f_trim(I s) { return s; }
static I f_str_2f_starts_2d_with(I s, I p) { return *P(s) >= *P(p) && !memcmp(cs(s), cs(p), *P(p)); }
static I f_str_2f_contains(I s, I p) { return strstr(cs(s), cs(p)) != 0; }
static I f_str_2f_last_2d_index(I s, I c) { for (I i = *P(s) - 1; i >= 0; i--) if (cs(s)[i] == c) return i; return -1; }
static I f_str_2f_f64_2d_bits(I s) { double d = strtod(cs(s), 0); I r; memcpy(&r, &d, 8); return r; }
static I f_fs_2f_exists(I p) { return access(cs(p), 0) == 0; }
static I f_fs_2f_real_2d_path(I p) { char* v = realpath(cs(p), 0); return v ? mkstr(v, strlen(v)) : mkstr("", 0); }
static I f_fs_2f_same_2d_file(I a, I b) { struct stat x, y; return stat(cs(a), &x) == 0 && stat(cs(b), &y) == 0 && x.st_dev == y.st_dev && x.st_ino == y.st_ino; }
static I f_fs_2f_is_2d_device(I a) { struct stat x; return stat(cs(a), &x) == 0 && S_ISCHR(x.st_mode); }
static I f_fs_2f_read_2d_text(I p) { FILE* f = fopen(cs(p), "rb"); if (!f) return mkstr("", 0); fseek(f, 0, 2); I n = ftell(f); rewind(f); char* b = malloc(n + 1); n = fread(b, 1, n, f); fclose(f); return mkstr(b, n); }
static I f_fs_2f_write_2d_text(I p, I s) { FILE* f = fopen(cs(p), "wb"); if (!f) return 0; I r = fwrite(cs(s), 1, *P(s), f) == (size_t)*P(s); return fclose(f) == 0 && r; }
static I f_fs_2f_write_2d_bytes(I p, I b) { FILE* f = fopen(cs(p), "wb"); if (!f) return 0; fwrite((void*)P(b)[0], 1, P(b)[1], f); return fclose(f) == 0; }
static I f_fs_2f_write_2d_program(I p, I b) { unlink(cs(p)); return f_fs_2f_write_2d_bytes(p, b) && chmod(cs(p), 0755) == 0; }
static I f_fs_2f_write_2d_temp(I p, I e, I s) { I t = f_str_2f_concat(f_str_2f_concat(p, mkstr("XXXXXX", 6)), e); int fd = mkstemps(cs(t), *P(e)); if (fd < 0) return mkstr("", 0); close(fd); if (f_fs_2f_write_2d_text(t, s)) return t; unlink(cs(t)); return mkstr("", 0); }
static I f_sys_2f_argc(void) { return g_argc; }
static I f_sys_2f_arg(I i) { return i < g_argc ? mkstr(g_argv[i], strlen(g_argv[i])) : mkstr("", 0); }
static I f_sys_2f_env(I n) { char* v = getenv(cs(n)); return v ? mkstr(v, strlen(v)) : mkstr("", 0); }
static I f_sys_2f_exec(I c) { int r = system(cs(c)); return WIFEXITED(r) ? WEXITSTATUS(r) : 128 + WTERMSIG(r); }
static I f_sys_2f_pid(void) { return getpid(); }
static I f_sys_2f_host(void) { struct utsname u; char b[600]; uname(&u); return mkstr(b, snprintf(b, 600, "%s-%s", u.sysname[0] == 'D' ? "darwin" : "linux", u.machine)); }
static I f_sys_2f_read_2d_line(void) { return mkstr("", 0); }
static I vec_new(void) { return (I)calloc(3, 8); }
static void vec_push(I v, I x) { I* p = P(v); if (p[1] == p[2]) { p[2] = p[2] ? p[2] * 2 : 8; p[0] = (I)realloc((void*)p[0], p[2] * 8); } P(p[0])[p[1]++] = x; }
static I* vec_ref(I v, I i, int ln) { if ((uint64_t)i >= (uint64_t)P(v)[1]) { fprintf(stderr, "seed: index %lld of %lld at C line %d\n", (long long)i, (long long)P(v)[1], ln); abort(); } return P(P(v)[0]) + i; }
#define vec_at(v, i, ln) (*vec_ref(v, i, ln))
static I vec_pop(I v) { return P(P(v)[0])[--P(v)[1]]; }
static void vec_clear(I v) { P(v)[1] = 0; }
static void vec_truncate(I v, I n) { if (n < P(v)[1]) P(v)[1] = n; }
static I sb_new(void) { return (I)calloc(3, 8); }
static void sb_room(I b, I n) { I* p = P(b); if (p[1] + n > p[2]) { p[2] = (p[1] + n) * 2 + 32; p[0] = (I)realloc((void*)p[0], p[2]); } }
static void sb_push(I b, I s) { I n = *P(s); sb_room(b, n); memcpy((char*)P(b)[0] + P(b)[1], cs(s), n); P(b)[1] += n; }
static void sb_push_2d_byte(I b, I c) { sb_room(b, 1); ((char*)P(b)[0])[P(b)[1]++] = (char)c; }
static void sb_push_2d_i64(I b, I v) { char t[32]; I n = snprintf(t, 32, "%lld", (long long)v); sb_room(b, n); memcpy((char*)P(b)[0] + P(b)[1], t, n); P(b)[1] += n; }
static void sb_clear(I b) { P(b)[1] = 0; }
static I sb_finish(I b) { return mkstr((char*)P(b)[0], P(b)[1]); }
static I sb_s(I b, I s) { sb_push(b, s); return b; }
static I sb_i(I b, I v) { sb_push_2d_i64(b, v); return b; }
static I sb_fin(I b) { I s = sb_finish(b); free((void*)P(b)[0]); free((void*)b); return s; }
static void by_push(I b, I c) { sb_push_2d_byte(b, c); }
static void by_clear(I b) { P(b)[1] = 0; }
static void by_append(I b, I c) { sb_room(b, P(c)[1]); memcpy((char*)P(b)[0] + P(b)[1], (char*)P(c)[0], P(c)[1]); P(b)[1] += P(c)[1]; }
static I by_to_2d_str(I b) { return sb_finish(b); }
static I f_fs_2f_read_2d_into(I p, I b) { FILE* f = fopen(cs(p), "rb"); if (!f) return 0; I n; do { sb_room(b, 65536); n = fread((char*)P(b)[0] + P(b)[1], 1, 65536, f); P(b)[1] += n; } while (n); I ok = !ferror(f); fclose(f); return ok; }
static I bytes_at(I b, I i) { if ((uint64_t)i >= (uint64_t)P(b)[1]) abort(); return ((unsigned char*)P(b)[0])[i]; }
static void bytes_set(I b, I i, I v) { if ((uint64_t)i >= (uint64_t)P(b)[1]) abort(); ((unsigned char*)P(b)[0])[i] = (unsigned char)v; }
static I map_new(void) { I* m = calloc(4, 8); m[2] = 16; m[3] = (I)calloc(16, 16); return (I)m; }
static uint64_t sh(I s) { uint64_t h = 1469598103934665603u; for (I i = 0; i < *P(s); i++) h = (h ^ (unsigned char)cs(s)[i]) * 1099511628211u; return h; }
static I* mslot(I* m, I k) { uint64_t i = sh(k) & (m[2] - 1); I* t = P(m[3]); while (t[i * 2] && !str_eq(t[i * 2], k)) i = (i + 1) & (m[2] - 1); return t + i * 2; }
static void map_put(I mm, I k, I v) { I* m = P(mm); if (m[1] * 2 >= m[2]) { I* o = P(m[3]); I n = m[2]; m[2] *= 2; m[3] = (I)calloc(m[2], 16); for (I i = 0; i < n; i++) if (o[i * 2]) { I* s = mslot(m, o[i * 2]); s[0] = o[i * 2]; s[1] = o[i * 2 + 1]; } free(o); } I* s = mslot(m, k); if (!s[0]) { s[0] = k; m[1]++; } s[1] = v; }
static I map_get_2d_or(I m, I k, I d) { I* s = mslot(P(m), k); return s[0] ? s[1] : d; }
static I map_has(I m, I k) { return mslot(P(m), k)[0] != 0; }
'''

def load(path, out):
    for x in read(open(path, encoding='utf-8').read(), path):
        if isinstance(x, L) and x[0] == 'include': load(os.path.join(os.path.dirname(path), x[1]), out)
        else: out.append(x)

def main():
    tops = []; load(sys.argv[1], tops)
    for x in tops:
        if x[0] == 'defstruct': structs[str(x[1])] = [(str(x[2][i]), ty(x[2][i + 1])) for i in range(0, len(x[2]), 2)]
        elif x[0] == 'def': consts[str(x[1])] = x[2]
    defs = []
    for x in tops:
        if x[0] in ('defn', 'defn-'):
            ps = [(str(x[2][i]), ty(x[2][i + 1])) for i in range(0, len(x[2]), 2)]
            k, r = 3, 'void'
            if len(x) > 3 and x[3] == '->': r, k = ty(x[4]), 5
            fns[str(x[1])] = (ps, r); defs.append((str(x[1]), ps, r, x[k:]))
    init, code = [], []
    for x in tops:
        if x[0] == 'var':
            c, t = ex(Fn(), x[2]); globs[str(x[1])] = t; init.append(f'g_{mang(x[1])} = {c};')
    for n, ps, r, b in defs:
        f = Fn(); args = ', '.join('int64_t ' + bind(f, p, t) for p, t in ps) or 'void'
        c, _ = body(f, b)
        code.append((f'static int64_t f_{mang(n)}({args})', f'{{ return {c}; }}'))
    o = [RT]
    for s, i in strs.items():
        b = s.encode('utf-8'); esc = ''.join('\\%03o' % c for c in b)
        o.append(f'static struct {{ int64_t n; char s[{len(b) + 1}]; }} S{i} = {{ {len(b)}, "{esc}" }};')
    o += [f'static int64_t g_{mang(g)};' for g in globs]
    o += [h + ';' for h, _ in code] + [h + ' ' + b for h, b in code]
    o.append('int main(int c, char** v) { g_argc = c; g_argv = v; ' + ' '.join(init) + ' return (int)f_main(); }')
    open(sys.argv[2], 'w').write('\n'.join(o) + '\n')

main()
