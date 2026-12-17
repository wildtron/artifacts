"""Reference answers for the exercises in the language guides. Each takes the input text and gives the expected output.
They are in Python on purpose: they prove the samples on the pages, and do not give your solution away.
prove.py runs each one on every sample. samples.py runs the same samples against your program."""
import collections, csv, io, json, re, zlib
lines = str.splitlines
out = '\n'.join
row = lambda items: ' '.join(map(str, items))
plural = lambda n, word: f'{n} {word}' + ('' if n == 1 else 's')

# ---- first programs, text and files ----
def temperature(t):
    a, b, step = map(int, t.split()); return out(f'{c:5} {c * 9 / 5 + 32:6.1f}' for c in range(a, b + 1, step))
def average(t):
    a, b = map(int, t.split()); s = a + b; return str(s // 2 if s >= 0 else -(-s // 2))   # towards zero
def words(t): return out(f'{n} {w}' for w, n in sorted(collections.Counter(t.split()).items(), key=lambda x: (-x[1], x[0]))[:10])
def split_path(t):
    def one(p): d, slash, f = p.rpartition('/'); return f'[{d or slash}] [{f}]'
    return out(map(one, lines(t)))
def split_at(t): sep, text = t.split('\n')[:2]; return row(f'[{p}]' for p in text.split(sep))
def wc(t): return f'{t.count(chr(10))} {len(t.split())} {len(t.encode())}'
def count_bytes(t): return str(len(t.encode()))
def count_lines(t): return f'{plural(t.count(chr(10)), "line")}, {plural(len(t.encode()), "byte")}'
def reverse_numbers(t): return row(t.split()[::-1])
def reverse_lines(t): return out(lines(t)[::-1])
def sort_numbers(t): return row(sorted(map(int, t.split())))
def logsum(t):
    level = lambda l: m[1] if (m := re.fullmatch(r'\d{4}-\d\d-\d\d ([A-Z]+) .+', l)) else 'unreadable'
    return out(f'{w} {n}' for w, n in sorted(collections.Counter(map(level, lines(t))).items(), key=lambda x: (-x[1], x[0])))
def config(t, all_errors=False):
    good, bad = [], []
    for n, l in enumerate(lines(t), 1):
        if not l.strip() or l.startswith('#'): continue
        k, eq, v = (x.strip() for x in l.partition('='))
        if eq and k: good.append(f'{k} = {v}')
        else: bad.append(f'line {n}: ' + ('the key is empty' if eq else 'no ='))
    return out((bad if all_errors else bad[:1]) or good)
def config_all(t): return config(t, True)
def config_kinds(t): return out(f'{n} ' + ('blank' if not l.strip() else 'comment' if l.startswith('#') else 'pair ' + row(x.strip() for x in l.split('=', 1)) if '=' in l else 'bad') for n, l in enumerate(lines(t), 1))
def percent(t): return f'{int(t)}%' if 0 <= int(t) <= 100 else f'error: {int(t)} is not from 0 to 100'
def command_line(t):
    match t.split():
        case ['dupes', d]: return f'look for copies in {d}'
        case ['save', store, *dirs] if dirs: return f'save {plural(len(dirs), "folder")} into {store}'
        case ['save', _]: return 'error: save needs a folder'
        case _: return 'error: unknown command'
def endian(t):
    kind, data = t.split('\n')[0], bytes.fromhex(t.split('\n')[1]); size = int(kind[1:3]) // 8
    return str(int.from_bytes(data[:size], 'little' if kind.endswith('le') else 'big')) if len(data) >= size else f'error: needs {size} bytes, has {len(data)}'
def folder_sizes(t):
    sums = collections.Counter()
    for l in lines(t):
        n, p = l.split(' ', 1)
        while '/' in p: p = p.rpartition('/')[0]; sums[p] += int(n)
    return out(f'{n} {p}' for p, n in sorted(sums.items()))
def crc(t): return f'{zlib.crc32(t.encode()):08x}'

# ---- searching and tables ----
def search_any_case(t): text, *ls = lines(t); return out(f'{n}:{l}' for n, l in enumerate(ls, 1) if text.lower() in l.lower()) or 'nothing found'
def search_context(t):
    text, *ls = lines(t); hits = {i for i, l in enumerate(ls) if text in l}; show = sorted({j for i in hits for j in (i - 1, i, i + 1) if 0 <= j < len(ls)}); res = []
    for k, i in enumerate(show):
        if k and show[k - 1] != i - 1: res.append('--')
        res.append(f'{i + 1}{":" if i in hits else "-"}{ls[i]}')
    return out(res) or 'nothing found'
def search_files(t):
    text, *ls = lines(t); name, n = '', {}
    for l in ls:
        if l.startswith('== '): name = l[3:]; n[name] = 0
        else: n[name] += text in l
    return out(f'{f}: {c}' for f, c in n.items() if c) or 'nothing found'
def split_chunks(t): text, chunks = t.split('\n')[:2]; return 'up' if text in chunks.replace('|', '') else 'down: the text is not there'
def special_bytes(t): return row(i for i, c in enumerate(t) if c in ',"\n')
def read_csv(text, sep=','): return list(csv.reader(io.StringIO(text, newline=''), delimiter=sep))
def write_csv(rows): f = io.StringIO(); csv.writer(f, lineterminator='\n').writerows(rows); return f.getvalue()
def csv_again(t): return write_csv(read_csv(t))
def csv_table(t):
    sep, _, data = t.partition('\n'); rows = read_csv(data, sep); wide = [max(map(len, c)) for c in zip(*rows)]
    return out('  '.join(c.ljust(w) for c, w in zip(r, wide)).rstrip() for r in rows)
def json_groups(t):
    key, *ls = lines(t); n = collections.Counter(json.dumps(json.loads(l).get(key)).strip('"') for l in ls); return out([f'{key},count(*)', *(f'{k},{c}' for k, c in sorted(n.items()))])
def join_csv(t):
    a, b = (read_csv(x) for x in t.split('\n\n')); i, j = a[0].index('id'), b[0].index('id')
    return write_csv([a[0] + [c for c in b[0] if c != 'id']] + [x + y[:j] + y[j + 1:] for x in a[1:] for y in b[1:] if x[i] == y[j]])
def follow(t):
    n, res = collections.Counter(), []
    for l in lines(t):
        if l == '[show]': res.append(row(f'{k}={c}' for k, c in sorted(n.items())))
        elif l != '[new file]': n[l] += 1
    return out(res)
def json_print(t):
    try: return json.dumps(json.loads(t), separators=(',', ':'), ensure_ascii=False)
    except json.JSONDecodeError as e: return f'error: line {e.lineno}, column {e.colno}'
def json_diff(t):
    def walk(a, b, p):
        if type(a) is type(b) is dict: return [d for k in sorted({*a, *b}) for d in (walk(a[k], b[k], f'{p}.{k}') if k in a and k in b else [f'{p}.{k}'])]
        if type(a) is type(b) is list: return [d for i in range(max(len(a), len(b))) for d in (walk(a[i], b[i], f'{p}[{i}]') if i < min(len(a), len(b)) else [f'{p}[{i}]'])]
        return [] if type(a) is type(b) and a == b else [p]
    a, b = map(json.loads, lines(t)); return out(d.lstrip('.') for d in walk(a, b, '')) or 'equal'

# ---- things that keep state: one command on each line ----
def table(t):
    d, res = {}, []
    for c, *a in map(str.split, lines(t)):
        if c == 'put': d[a[0]] = a[1]
        elif c == 'get': res.append(d.get(a[0], '(none)'))
        elif c == 'remove': res.append('removed' if d.pop(a[0], None) is not None else '(none)')
        elif c == 'size': res.append(str(len(d)))
    return out(res)
def log_store(t):
    log, res = [], []
    def now(): d = {}; [d.pop(k, 0) if v is None else d.__setitem__(k, v) for k, v in log]; return d
    for c, *a in map(str.split, lines(t)):
        if c == 'set': log.append((a[0], a[1]))
        elif c == 'remove': log.append((a[0], None))
        elif c == 'get': res.append(now().get(a[0], '(none)'))
        elif c == 'cut': log.pop()
        elif c == 'compact': log = list(now().items()); res.append(plural(len(log), 'record'))
    return out(res)
def lru(t):
    size, *cmds = lines(t); d, res = collections.OrderedDict(), []
    for c, *a in map(str.split, cmds):
        if a[0] in d: d.move_to_end(a[0])
        if c == 'get': res.append(d.get(a[0], '(none)'))
        else:
            d[a[0]] = a[1]
            if len(d) > int(size): d.popitem(last=False)
    return out(res)
def ring(t):
    cap, *cmds = lines(t); q, res = collections.deque(), []
    for c, *a in map(str.split, cmds):
        if c == 'send': full = len(q) == int(cap); res.append('full' if full else 'ok'); full or q.append(a[0])
        else: res.append(q.popleft() if q else 'empty')
    return out(res)
def undo(t):
    done, undone, res = [''], [], []
    for c, _, a in (l.partition(' ') for l in lines(t)):
        if c == 'type': done.append(done[-1] + a); undone = []
        elif c == 'undo' and len(done) > 1: undone.append(done.pop())
        elif c == 'redo' and undone: done.append(undone.pop())
        res.append(f'[{done[-1]}]')
    return out(res)
def vector(t):
    v, res = [], []
    for c, *a in map(str.split, lines(t)):
        bad = None
        if c == 'push': v.append(a[0])
        elif c == 'pop': bad = None if v else 'error: empty'; v and v.pop()
        elif int(a[0]) > len(v) - (c == 'remove'): bad = f'error: index {a[0]}, length {len(v)}'
        elif c == 'insert': v.insert(int(a[0]), a[1])
        else: v.pop(int(a[0]))
        res.append(bad or f'[{", ".join(v)}]')
    return out(res)
def counted(t):
    strong, weak, res = 1, 0, []
    for c in lines(t):
        if c == 'clone': strong += 1
        elif c == 'drop': strong -= 1
        elif c == 'weak': weak += 1
        elif c == 'upgrade' and strong: strong += 1
        res.append('gone' if c == 'upgrade' and not strong else f'strong {strong}, weak {weak}' + (', value dropped' if c == 'drop' and not strong else ''))
    return out(res)
def owners(t):
    d, res = {}, []
    def drop(k):
        if d.get(k): res.append(f'delete {d[k]}')
        d[k] = None
    for c, *a in map(str.split, lines(t)):
        if c == 'make': drop(a[0]); d[a[0]] = a[1]
        elif c == 'move': v = d.get(a[0]); d[a[0]] = None; drop(a[1]); d[a[1]] = v
        elif c == 'reset': drop(a[0])
    for k in 'cba': drop(k)
    return out(res)
def download(t):
    state, res = 'waiting', []
    for c, *a in map(str.split, lines(t)):
        if c == 'bytes' and state in ('waiting', 'running'): state = 'running'; res.append(f'running, {100 * int(a[0]) // int(a[1])}%' if len(a) > 1 else f'running, {a[0]} bytes, size unknown')
        elif c == 'done' and state == 'running': state = 'done'; res.append(f'done, {a[0]}')
        elif c == 'fail' and state in ('waiting', 'running'): state = 'failed'; res.append(f'failed: {row(a[1:])}, {a[0]} tries')
        else: res.append(f'error: {c} while {state}')
    return out(res)
def temp_folder(t): return out({'return': 'removed', 'error': 'removed', 'crash': 'removed', 'keep': 'kept'}[l] for l in lines(t))
def prune(t):
    snap = {}
    for l in lines(t):
        a = l.split()
        if a[0] == 'forget': gone = snap.pop(a[1])
        else: snap[a[0]] = a[1:]
    used = {p for s in snap.values() for p in s}; return 'removed: ' + (row(p for p in dict.fromkeys(gone) if p not in used) or 'nothing')
def redis(t):
    d, now, res = {}, 0, []
    for c, *a in map(str.split, lines(t)):
        d = {k: v for k, v in d.items() if v[1] > now}
        if c == 'WAIT': now += int(a[0])
        elif c == 'SET': d[a[0]] = (a[1], now + int(a[3]) if len(a) > 2 else float('inf')); res.append('OK')
        elif c == 'GET': res.append(f'"{d[a[0]][0]}"' if a[0] in d else '(nil)')
        elif c == 'DEL': res.append(f'(integer) {sum(d.pop(k, None) is not None for k in a)}')
        elif c == 'INCR':
            v, end = d.get(a[0], ('0', float('inf')))
            if re.fullmatch(r'-?\d+', v): d[a[0]] = (str(int(v) + 1), end); res.append(f'(integer) {int(v) + 1}')
            else: res.append('(error) ERR value is not an integer or out of range')
    return out(res)
def paste(t):
    n, res = 0, []
    for m, a in map(str.split, lines(t)):
        if m == 'POST':
            ok = int(a) <= 65536; n += ok; res.append(f'201 /{n}' if ok else '413')
        else: res.append('200 text/plain; charset=utf-8' if a[1:].isdigit() and 1 <= int(a[1:]) <= n else '404')
    return out(res)

# ---- memory and bytes ----
SIZES = {'char': 1, 'bool': 1, 'short': 2, 'int': 4, 'float': 4, 'long': 8, 'double': 8, 'pointer': 8}
def layout(t):
    at, res, big = 0, [], 1
    for k in t.split(): s = SIZES[k]; at = -(-at // s) * s; res.append(f'{k} at {at}'); at += s; big = max(big, s)
    return out([*res, f'size {-(-at // big) * big}'])
def arena(t):
    size, *cmds = lines(t); at, res = 0, []
    for c, *a in map(str.split, cmds):
        if c == 'reset': at = 0; continue
        n, al = int(c), int(a[0]); start = -(-at // al) * al
        if start + n <= int(size): res.append(str(start)); at = start + n
        else: res.append('full')
    return out(res)
def heap(t):
    size, *cmds = lines(t); used, res = {}, []   # name: (start, size)
    for c, *a in map(str.split, cmds):
        if c == 'free': res.append('freed' if used.pop(a[0], None) else 'error: not in use'); continue
        at, n = 0, -(-int(a[1]) // 16) * 16
        for s, k in sorted(used.values()):
            if s - at >= n: break
            at = s + k
        if at + n <= int(size): used[a[0]] = (at, n); res.append(str(at))
        else: res.append('full')
    return out(res)
def varint(t):
    last, b = 0, bytearray()
    for n in map(int, t.split()):
        d, last = n - last, n
        while d > 127: b.append(d & 127 | 128); d >>= 7
        b.append(d)
    return b.hex(' ')
def checked(t):
    def one(l):
        a, op, b = l.split(); r = {'+': int.__add__, '-': int.__sub__, '*': int.__mul__}[op](int(a), int(b)); return str(r) if -2**31 <= r < 2**31 else 'overflow'
    return out(map(one, lines(t)))
def hex_bytes(t):
    t = t.strip(); bad = next((c for c in t if c not in '0123456789abcdefABCDEF'), None)
    return f"error: '{bad}' is not a hex digit" if bad else 'error: odd number of digits' if len(t) % 2 else str(list(bytes.fromhex(t)))
def my_printf(t):
    fmt, *a = lines(t); a = iter(a)
    def one(m): k = m[1]; return '%' if k == '%' else str(int(next(a))) if k == 'd' else f'{int(next(a)):x}' if k == 'x' else next(a) if k == 's' else next(a)[0]
    return re.sub('%([dxsc%])', one, fmt)

# ---- functions, types and small languages ----
def every_nth(t): n, items = lines(t); return row(items.split()[::int(n)]) if int(n) else 'error: n must not be 0'
def chain(t):
    ops, items = lines(t); read = 0
    def source():
        nonlocal read
        for x in items.split(): read += 1; yield int(x)
    def take(s, n):
        for i, x in enumerate(s, 1):
            yield x
            if i == n: return
    def batch(s, n):
        b = []
        for x in s:
            b.append(x)
            if len(b) == n: yield b; b = []
        if b: yield b
    s = source()
    for op, *a in (o.split() for o in ops.split('|')):
        s = {'even': lambda s: (x for x in s if x % 2 == 0), 'square': lambda s: (x * x for x in s), 'take': lambda s: take(s, int(a[0])), 'batch': lambda s: batch(s, int(a[0]))}[op](s)
    got = list(s); return out([row(got), f'read {read}'])
def functions(t):
    x, *fs = lines(t); x = int(x); return out('error: empty function' if f == 'empty' else str(x + int(f.split()[1]) if f.startswith('add') else x * int(f.split()[1])) for f in fs)
def calculator(t):
    """Each line: NAME = NUMBER, or a sum to work out. Only whole numbers; / rounds towards zero."""
    env, res = {}, []
    for l in lines(t):
        if m := re.fullmatch(r'(\w+) = (-?\d+)', l): env[m[1]] = int(m[2]); continue
        tok = re.findall(r'\d+|\w+|\S', l) + ['']; i = 0
        def atom():
            nonlocal i
            k = tok[i]; i += 1
            if k == '(':
                v = add()
                if tok[i] != ')': raise ValueError('a ) is missing')
                i += 1; return v
            if k == '-': return -atom()
            if k.isdigit(): return int(k)
            if k.isidentifier():
                if k in env: return env[k]
                raise ValueError(f'unknown name {k}')
            raise ValueError('a number is missing')
        def mul():
            nonlocal i
            v = atom()
            while tok[i] in ('*', '/'):
                i += 1; op, w = tok[i - 1], atom()
                if op == '/' and not w: raise ValueError('division by zero')
                v = v * w if op == '*' else abs(v) // abs(w) * (1 if (v < 0) == (w < 0) else -1)
            return v
        def add():
            nonlocal i
            v = mul()
            while tok[i] in ('+', '-'): i += 1; v = v + mul() if tok[i - 1] == '+' else v - mul()
            return v
        def all_():
            v = add()
            if tok[i]: raise ValueError(f'{tok[i]} is not expected')
            return v
        try: res.append(str(all_()))
        except ValueError as e: res.append(f'error: {e}')
    return out(res)
def stack_machine(t):
    st, words_, res = [], {}, []
    def run(tok):
        for w in tok:
            if w in words_: run(words_[w])
            elif re.fullmatch(r'-?\d+', w): st.append(int(w))
            elif w not in ('+', '-', '*', 'dup', 'swap', 'drop', '.'): raise ValueError(f'unknown word {w}')
            elif len(st) < (2 if w in ('+', '-', '*', 'swap') else 1): raise ValueError(f'{w} needs more on the stack')
            elif w in ('+', '-', '*'): b, a = st.pop(), st.pop(); st.append(a + b if w == '+' else a - b if w == '-' else a * b)
            elif w == 'dup': st.append(st[-1])
            elif w == 'swap': st[-1], st[-2] = st[-2], st[-1]
            elif w == 'drop': st.pop()
            else: res.append(str(st.pop()))
    for l in lines(t):
        tok = l.split()
        if tok[0] == ':': words_[tok[1]] = tok[2:-1]; continue
        try: run(tok)
        except ValueError as e: res.append(f'error: {e}'); st.clear()
    return out(res)
def units(t):
    a, u, op, b, v = t.split(); a, b = int(a), int(b)
    if op in '+-': return f'{a + b if op == "+" else a - b} {u}' if u == v else 'does not compile'
    return f'{a * b} {u}*{v}' if op == '*' else f'{a // b}' + ('' if u == v else f' {u}/{v}')
def glob(t):
    p, *texts = lines(t)
    if '**' in p: return 'does not compile: two stars in a row'
    r = re.compile(''.join('.*' if c == '*' else '.' if c == '?' else re.escape(c) for c in p)); return out('yes' if r.fullmatch(x) else 'no' for x in texts)
def enum_names(t):
    names, *q = lines(t); names = names.split()
    return out((names[int(a)] if int(a) < len(names) else '(none)') if c == 'name' else str(names.index(a)) if a in names else '(none)' for c, a in map(str.split, q))
def describe(t):
    m = re.match(r'(struct|enum) (\w+)', t); return f'{m[2]}: ' + ', '.join(re.findall(r'(\w+):', t)) if m[1] == 'struct' else 'error: Describe works on structs only'
def brand(t):
    a, i, b = re.fullmatch(r'index (\w+) (\d+), use on (\w+)', t.strip()).groups(); return f'{a}[{i}]' if a == b else f'does not compile: an index of {a} used on {b}'
def needs_close(t):
    at = next((n for n, l in enumerate(lines(t), 1) if 'http.Get(' in l), 0); return f'line {at}: the body is never closed' if at and 'resp.Body.Close()' not in t else 'ok'
def broken_tests(t):
    """The first line is a broken version of average(a, b). Does this pair show that it is broken?"""
    code, pair = lines(t); a, b = map(int, pair.split()); right = (a + b) // 2; wrong = eval(code.replace('/', '//'), {'a': a, 'b': b})
    return f'right {right}, broken {wrong}: ' + ('not caught' if right == wrong else 'caught')
def first_n(t):
    n, v = lines(t); v = list(map(int, v.split())); return str(sum(v[:int(n)])) if int(n) <= len(v) else f'error: only {len(v)} numbers'
def matrix(t): n = int(t); s = sum(range(n * n)); return f'by rows {s}\nby columns {s}'
def all_or_nothing(t):
    v, more, n = lines(t); v, more = v.split(), more.split(); return f'error, still {row(v)}' if 0 < int(n) <= len(more) else row(v + more)
def nodes(t): return f'{int(t)} made, {int(t)} freed'

# ---- many things at once. The times are in the input, so the answer is always the same ----
def pool(t):
    jobs = lines(t); one = lambda j: str(int(j) ** 2) if re.fullmatch(r'-?\d+', j) else 'failed'; return out([*map(one, jobs), f'{plural(len(jobs), "job")} ended'])
def counter(t): a, b = map(int, t.split()); return str(a * b)
def timers(t): return row(sorted(map(int, t.split())))
def join_time(t): return f'about {max(map(int, t.split()))} ms'
def first_answer(t):
    good = [(int(ms), n) for n, ms, ok in map(str.split, lines(t)) if ok == 'ok']; return f'{min(good)[1]} after {min(good)[0]} ms' if good else 'error: no good answer'
def limit(t):
    n, *items = lines(t); n = int(n); items = [i.split() for i in items]; running, now, most, err, started = [], 0, 0, None, 0
    while (items and not err) or running:
        while items and not err and len(running) < n: name, ms, *bad = items.pop(0); running.append((now + int(ms), name, bool(bad))); started += 1
        most = max(most, len(running)); running.sort(); now, name, bad = running.pop(0)
        if bad and not err: err = name
    return out([f'started {started}', f'most at one time {most}', f'error: {err}' if err else 'no error'])
def retry(t):
    n, results = lines(t); res = []
    for k, r in enumerate(results.split()[:int(n)]):
        if r == 'ok': return out([*res, f'ok after {plural(k + 1, "call")}'])
        if k + 1 < int(n): res.append(f'wait {2 ** k} s')
    return out([*res, f'error after {plural(int(n), "call")}'])
def shared_calls(t):
    end, asks, calls = {}, collections.Counter(), collections.Counter()
    for at, key in sorted((int(a), k) for a, k in map(str.split, lines(t))):
        asks[key] += 1
        if at >= end.get(key, 0): calls[key] += 1; end[key] = at + 100
    return out(f'{k}: {asks[k]} asked, {plural(calls[k], "call")}' for k in sorted(asks))
def task_chain(t):
    n, bad = map(int, t.split()); return f'error from task {bad}' if 0 < bad <= n else str(n)
def pipeline(t):
    stages, items = lines(t); res = []
    for x in map(int, items.split()):
        for s in stages.split():
            if s == 'double': x *= 2
            elif s == 'inc': x += 1
            elif x == int(s[5:]): return f'error: {x}'   # fail:N
        res.append(x)
    return row(res)

# ---- networks and time, with the outside world in the input ----
def ports(t):
    d = {l.split()[0]: l.split()[1:] for l in lines(t)}; a, b = map(int, d['range'][0].split('-'))
    return out(f'{p} ' + ('open' if str(p) in d.get('open', []) else 'no answer') for p in range(a, b + 1) if str(p) in d.get('open', []) + d.get('slow', [])) or 'nothing open'
def crawl(t):
    site = {l.split(':')[0]: l.split(':')[1].split() for l in lines(t)}; todo, seen, bad = ['/'], {'/'}, []
    for page in todo:
        for link in site[page]:
            if link not in site: bad.append(f'{link} on {page}')
            elif link not in seen: seen.add(link); todo.append(link)
    return out([f'{plural(len(seen), "page")}', *sorted(bad)])
def proxy(t):
    first, *cmds = lines(t); names = first.split()[1:]; dead, fails, gone, turn, res = set(), collections.Counter(), set(), 0, []
    for c in map(str.split, cmds):
        if c[0] == 'break': dead.add(c[1])
        elif c[0] == 'repair': dead.discard(c[1])
        elif c[0] == 'test': back = [s for s in names if s in gone - dead]; gone -= {*back}; [fails.pop(s) for s in back]; res.append('back: ' + (row(back) or 'none'))
        else:
            tried = []
            for k in range(len(names)):
                s = names[(turn + k) % len(names)]
                if s in gone: continue
                if s not in dead: fails[s] = 0; turn = names.index(s) + 1; tried.append(f'{s} answered'); break
                fails[s] += 1; tried.append(f'{s} failed')
                if fails[s] == 3: gone.add(s); tried.append(f'{s} is out')
            else: tried.append('no server')
            res.append(', '.join(tried))
    return out(res)
def minutes(t): h, m = t.split(':'); return int(h) * 60 + int(m)
def down_times(t):
    since, res = None, []
    for at, what in map(str.split, lines(t)):
        if what == 'down' and since is None: since = at
        elif what == 'up' and since is not None: res.append(f'{since} to {at}: {minutes(at) - minutes(since)} min'); since = None
    return out(res + ([f'{since}: still down'] if since else [])) or 'never down'
def checks(t):
    def one(l):
        kind, name, *a = l.split(); good = a[0] in ('open', 'found') if kind != 'cron' else int(a[1]) <= int(a[0]); return f'{"UP" if good else "DOWN"} {kind} {name}'
    return out(map(one, lines(t)))
def phases(t):
    v = list(map(int, t.split())); p = dict(zip(['dns', 'connect', 'tls', 'server'], (b - a for a, b in zip(v, v[1:])))); return out([*(f'{k} {ms}' for k, ms in p.items()), f'slowest: {max(p, key=p.get)}'])
def backup_age(t):
    now, last = lines(t); ok, h = last.split()[0] == 'saved', int(now.split()[1]) - int(last.split()[1])
    return 'failed: look at the log' if not ok else f'ok, {h} hours ago' if h <= 26 else f'late: the last save was {h} hours ago'
def delete_plan(t):
    quote = lambda p: "'" + p.replace("'", "'\\''") + "'"; res = []
    for g in t.strip('\n').split('\n\n'): keep, *rest = sorted(lines(g), key=lambda p: (len(p), p)); res += [f'rm -- {quote(p)}' for p in rest]
    return out(res) or 'nothing to delete'
def listing(t):
    cmd, *paths = lines(t); d = cmd[3:].strip('/'); at = d + '/' if d else ''; names = {p[len(at):].partition('/') for p in paths if p.startswith(at)}
    return out(sorted({a + s for a, s, _ in names})) or 'error: no such folder'

ANSWERS = {   # the exercise on the page, and its answer above
    # rust.html
    'r1': temperature, 'r2': average, 'r4': split_path, 'r5': download, 'r6': command_line, 'r7': words, 'r8': config, 'r9': delete_plan, 'rc1': logsum,
    'r10': table, 'r11': config_kinds, 'r12': every_nth, 'r13': words, 'r14': temp_folder, 'r15': undo, 'r16': broken_tests, 'r18': prune, 'rc2': log_store,
    'r19': pool, 'r20': counter, 'r21': timers, 'r22': join_time, 'r23': describe, 'r24': hex_bytes, 'r25': words, 'r26': backup_age, 'rc3': ports,
    'r27': vector, 'r28': counted, 'r30': brand, 'r31': crc, 'r32': first_n, 'r33': listing, 'rc4': ring,
    # go.html
    'g1': temperature, 'g2': average, 'g4': words, 'g5': count_lines, 'g6': config_all, 'g7': split_chunks, 'gc1': logsum, 'g8': first_answer, 'g9': limit,
    'g10': broken_tests, 'g11': retry, 'g12': paste, 'g13': down_times, 'gc2': crawl, 'g14': lru, 'g15': chain, 'g17': shared_calls, 'g18': words, 'g19': crawl,
    'g20': checks, 'gc3': proxy, 'g21': json_diff, 'g22': counter, 'g23': needs_close, 'g24': phases, 'gc4': redis,
    # cpp.html
    'p1': temperature, 'p2': average, 'p4': split_at, 'p5': temp_folder, 'p6': percent, 'p7': words, 'p8': sort_numbers, 'p9': csv_table, 'pc1': logsum,
    'p10': owners, 'p11': nodes, 'p12': functions, 'p13': calculator, 'p14': words, 'p15': all_or_nothing, 'p16': broken_tests, 'p17': csv_again, 'p18': json_groups, 'pc2': lru,
    'p19': vector, 'p20': units, 'p21': glob, 'p22': enum_names, 'p23': pool, 'p24': ring, 'p25': task_chain, 'p26': join_csv, 'pc3': pipeline,
    'p28': arena, 'p29': matrix, 'p30': special_bytes, 'p31': layout, 'p33': follow, 'pc4': json_print,
    # c.html
    'k1': temperature, 'k2': average, 'k3': reverse_numbers, 'k5': split_path, 'k6': config, 'k7': wc, 'k8': search_any_case, 'kc1': logsum,
    'k9': reverse_lines, 'k10': words, 'k12': table, 'k13': endian, 'k14': calculator, 'k15': folder_sizes, 'k16': broken_tests, 'k17': search_files, 'kc2': log_store,
    'k18': checked, 'k20': pool, 'k21': ring, 'k22': my_printf, 'k23': varint, 'kc3': heap,
    'k24': layout, 'k25': arena, 'k26': special_bytes, 'k27': count_bytes, 'k28': crc, 'k29': search_context, 'kc4': stack_machine,
}
