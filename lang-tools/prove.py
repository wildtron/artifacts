#!/usr/bin/env python3
"""Proof for rust.html, go.html, cpp.html, c.html, linux.html and luau.html. Needs Linux, rustc, cargo, go, gcc and g++ 16, cmake, make, curl and the network.
linux.html needs bubblewrap, shellcheck, and the lab (./lab build) instead of the compilers. luau.html needs Luau 0.749 with its static libraries.
  python3 prove.py [--local] [rust|go|cpp|c|linux|luau ...]     --local leaves out everything that needs the network
It runs every program on the page and compares what it prints, checks the samples of every exercise against the
reference answers in answers.py, opens every link, looks up every quoted sentence,
compares the coverage tables with the official tables of contents, and runs the acceptance tests of the tools."""
import concurrent.futures as cf, functools, html, pathlib, re, subprocess, sys, tempfile, threading, time
import answers, samples
HERE = pathlib.Path(__file__).parent
TOOL = {'rust': 'hoard', 'go': 'pulse', 'cpp': 'sift', 'c': 'spot', 'linux': 'checkup', 'luau': 'chore'}
LUAU = '-I/usr/include/Luau -no-pie -lLuau.Compiler -lLuau.Bytecode -lLuau.Ast -lLuau.VM -lLuau.Common'   # data-flags="luau": a C++ program that embeds Luau
fails = 0
def note(ok, what, detail=''):
    global fails
    fails += not ok
    if not ok: print('FAIL', what, '|', str(detail)[:1500])
def sh(cmd, cwd, t=240): return subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, errors='replace', timeout=t)

def build(lang, flags, d):
    """Returns the command that builds the program in folder d; the program is ./p."""
    if lang == 'rust' and 'deps' in flags:
        (d / 'src').mkdir(); (d / 'p.rs').rename(d / 'src/main.rs')
        (d / 'Cargo.toml').write_text('[package]\nname = "p"\nversion = "0.1.0"\nedition = "2024"\n[dependencies]\n' + flags.split('deps ')[1].replace(';', '\n'))
        return 'cargo build -q && cp target/debug/p p'
    return {'rust': f'rustc --edition 2024 {flags} p.rs -o p', 'go': f'go mod init p && go mod edit -go=1.27 && go build {flags} -o p .', 'gotest': f'go mod init p && go mod edit -go=1.27 && go vet . && go test -c {flags} -o p .',
            'cpp': f'g++ -std=c++26 -Wall -Wextra -g p.cpp -o p {flags.replace("luau", LUAU)} -lstdc++exp',   # flags after the file: a library must come after the code that uses it
            'c': f'gcc -std=gnu23 -Wall -Wextra -g {flags} p.c -o p -lm'}[lang]
def still(t): return re.sub(r'finished in [\d.]+s', '', t).strip()   # a test run prints how long it took
def script(lang, d):
    """Returns the command for a shell script: "sh" runs as the user ana with an empty home, "lab" as root on a kernel of its own."""
    if lang == 'lab': return f'"{HERE}/lab" run p'
    (d / 'passwd').write_text('root:x:0:0:root:/root:/bin/bash\nana:x:1000:1000:Ana:/home/ana:/bin/bash\n'); (d / 'group').write_text('root:x:0:\nana:x:1000:\n')
    return ('bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /home --dir /home/ana --ro-bind passwd /etc/passwd --ro-bind group /etc/group --ro-bind p /tmp/.script --chdir /home/ana --unshare-all --uid 1000 --gid 1000 '
            '--hostname box --die-with-parent --new-session --clearenv --setenv PATH "$PATH" --setenv HOME /home/ana --setenv USER ana --setenv LC_ALL C.UTF-8 --setenv TZ UTC bash /tmp/.script')
def program(job):
    page, n, lang, flags, want, text, code, out = job
    with tempfile.TemporaryDirectory() as d:
        if lang in ('sh', 'lab'):
            d = pathlib.Path(d); (d / 'p').write_text(code + '\n'); name = f'{page} program {n} ({lang}): {code.strip().splitlines()[0][:50]}'
            lint = sh(f'shellcheck -s bash -S warning -e SC2164 {flags} p', d)   # flags: a warning that the example is about
            if lint.returncode: return False, name, lint.stdout
            for _ in range(10):
                try: r = sh(script(lang, d) + ' 2>&1', d, 90)
                except subprocess.TimeoutExpired: return False, name, 'it hangs'
                if r.returncode or out is None or still(r.stdout) != still(out): return False, name, f'exit {r.returncode}\n--- printed\n{r.stdout}\n--- page says\n{out}'
            return True, name, ''
        if lang == 'luau':   # the checker first: it must say nothing, or the error the page shows
            d = pathlib.Path(d); (d / 'p.luau').write_text(code + '\n'); name = f'{page} program {n} (luau): {code.strip().splitlines()[0][:50]}'
            a = sh('luau-analyze p.luau', d)
            if want == 'no-compile': return a.returncode != 0 and text in a.stdout + a.stderr, name, a.stdout + a.stderr or 'the checker found nothing'
            if a.stdout + a.stderr: return False, name, a.stdout + a.stderr
            for _ in range(10):
                try: r = sh(f'luau {flags} p.luau', d, 30)
                except subprocess.TimeoutExpired: return False, name, 'it hangs'
                good = r.returncode != 0 and text in r.stdout + r.stderr if want == 'crash' else r.returncode == 0 and out is not None and r.stdout.rstrip('\n') == out
                if not good: break
            return good, name, f'exit {r.returncode}\n--- printed\n{r.stdout}{r.stderr}\n--- page says\n{out or text}'
        d = pathlib.Path(d); (d / {'rust': 'p.rs', 'go': 'p.go', 'gotest': 'p_test.go', 'cpp': 'p.cpp', 'c': 'p.c'}[lang]).write_text(code + '\n')
        b = sh(build(lang, flags, d), d); name = f'{page} program {n} ({lang}): {code.strip().splitlines()[0][:50]}'
        if want == 'no-compile': return b.returncode != 0 and text in b.stdout + b.stderr, name, b.stderr or 'it compiled'
        if b.returncode or lang == 'c' and not want and b.stderr: return False, name, b.stderr   # in C a warning is nearly always a mistake
        for _ in range(10):   # ten times: a mistake with threads does not show every time
            try: r = sh('RUST_TEST_THREADS=1 ./p', d, 30)   # one test at a time: the order of the lines is fixed
            except subprocess.TimeoutExpired: return False, name, 'it hangs'
            if want == 'crash': good = r.returncode != 0 and text in r.stdout + r.stderr
            elif lang == 'gotest': good = r.returncode == 0
            else: good = r.returncode == 0 and out is not None and still(r.stdout) == still(out)
            if not good: break
        return good, name, f'exit {r.returncode}\n--- printed\n{r.stdout}{r.stderr}\n--- page says\n{out or text}'

SLOW = threading.Semaphore(1)   # pkg.go.dev answers 429 to anyone in a hurry
@functools.cache
def fetch(url):
    if 'pkg.go.dev' in url:
        with SLOW: time.sleep(1.5); return get(url)
    return get(url)
def get(url):
    for wait in (0, 5, 20, 60):
        time.sleep(wait)
        with tempfile.NamedTemporaryFile() as f:
            r = subprocess.run(['curl', '-sL', '--compressed', '-m', '60', '-A', 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36', '-o', f.name, '-w', '%{http_code}', url], capture_output=True, text=True)
            if r.stdout == '200': return pathlib.Path(f.name).read_bytes().decode('utf8', 'replace')
            if r.stdout == '404': break
    return 'HTTP ' + r.stdout
norm = lambda t: re.sub(r'\s+', ' ', t.replace('’', "'").replace('“', '"').replace('”', '"')).strip()
def text_of(page): return norm(html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<(script|style)[\s\S]*?</\1>', '', page))))

def official(kind):
    """The complete list of pages in the official table of contents."""
    mdbook = lambda b: {h[:-5] for h in re.findall(r'href="([^"#:]+\.html)"', fetch(f'https://doc.rust-lang.org/{b}/toc.html'))}
    heads = lambda u: set(re.findall(r'<h[23] id="([^"]+)"', fetch(u)))
    if kind in ('book', 'ref', 'nom'): return mdbook({'book': 'book', 'ref': 'reference', 'nom': 'nomicon'}[kind])
    if kind in ('lpic1', 'lpic2'): return {html.unescape(i) for i in re.findall(r'<h\d[^>]*\bid="([^"]*\d{3}\.\d_[^"]*)"', fetch(f'https://www.lpi.org/our-certifications/exam-{"1" if kind == "lpic1" else "2"}01-objectives/')) if 'Removed' not in i}
    if kind == 'kadmin': return {p for p in re.findall(r'<li class="toctree-l1"><a class="reference internal" href="([^"]+)\.html"', fetch('https://docs.kernel.org/admin-guide/index.html')) if not p.startswith('../')}
    if kind == 'luaudoc': return {p for p in re.findall(r'<loc>https://luau\.org/([^<]*)</loc>', fetch('https://luau.org/sitemap-0.xml')) if p and not re.match(r'news|brand', p)}
    if kind == 'lint': return set(re.findall(r'<h2 id="([a-z]+-\d+)"', fetch('https://luau.org/lint/')))
    if kind == 'luaulib':   # what Luau really has, and what the library page adds
        docs = re.findall(r'(?:function\s+|^)([a-z]\w*\.\w+)\s*(?:<[^>()]*>)?\(', html.unescape(re.sub(r'<[^>]+>', '', fetch('https://luau.org/library/'))), re.M)
        with tempfile.NamedTemporaryFile('w', suffix='.luau') as f:
            f.write('for k, v in _G do if type(v) == "function" then print(k) end if type(v) == "table" and k ~= "_G" then for f, g in v do if type(g) == "function" then print(k .. "." .. f) end end end end'); f.flush()
            return set(subprocess.run(['luau', f.name], capture_output=True, text=True).stdout.split()) | set(docs)
    if kind == 'spec': return heads('https://go.dev/ref/spec')
    if kind == 'mem': return heads('https://go.dev/ref/mem')
    if kind == 'gostd': return {p for p in re.findall(r'href="/([a-z0-9/]+)@go1', fetch('https://pkg.go.dev/std')) if 'internal' not in p and p != 'std'}
    if kind in ('clang', 'clib'):   # the two main menus together, cut in two
        every = {p for u in ('c.html', 'c/language.html') for p in re.findall(r'href="/c/([^"#]+)"', fetch('https://en.cppreference.com/w/' + u))}
        if kind == 'clang': return {p[9:] for p in every if p.startswith('language/')}
        return {p for p in every if not re.match(r'language|experimental|compiler_support|links|\d\d|index|symbol_index', p)}
    main = fetch('https://en.cppreference.com/w/cpp.html') if kind == 'cpplib' else fetch('https://en.cppreference.com/w/cpp/language.html')
    if kind == 'cpplang': return set(re.findall(r'href="/cpp/language/([^"#]+)"', main))
    return {p for p in re.findall(r'href="/cpp/([^"#]+)"', main) if not re.match(r'language|experimental|compiler_support|links|\d\d|index|symbol_index', p)}

def main():
    args = [a for a in sys.argv[1:] if a != '--local']; local = '--local' in sys.argv; jobs = []; links = {}; quotes = []
    for page in args or TOOL:
        s = (HERE.parent / f'{page}.html').read_text(); ids = set(re.findall(r'\bid="([^"]+)"', s)); n = 0
        for m in re.finditer(r'<pre data-run="(\w+)"(?: data-flags="([^"]*)")?(?: data-want="([^"]*)" data-text="([^"]*)")?><code>([\s\S]*?)</code></pre>(?:\s*<p class="lang">It prints</p><pre class="out"><code>([\s\S]*?)</code></pre>)?', s):
            n += 1; jobs.append((page, n, *(html.unescape(g) if g is not None else '' for g in m.groups()[:5]), html.unescape(m[6]) if m[6] is not None else None))
        note(n == s.count('data-run='), f'{page}: every program was found', (n, s.count('data-run=')))
        io = samples.samples(s); exs = re.findall(r'data-ex="(\w+)"', s); total = 0
        for e in exs:   # at least three samples for each exercise: programs (run above) or input and expected output
            body = re.search(rf'<details class="io" id="io-{e}">([\s\S]*?)</details>', s); count = len(io.get(e, [])) or (body[1].count('data-run=') if body else 0); total += count
            note(count >= 3, f'{page}: exercise {e} has three samples', count)
            for k, (given, want_out) in enumerate(io.get(e, []), 1):
                try: right = answers.ANSWERS[e](given + '\n')
                except Exception as x: right = repr(x)
                note(samples.same(right, want_out), f'{page}: exercise {e}, sample {k}', f'input {given!r}\n--- answer\n{right}\n--- page says\n{want_out}')
        for e, code in re.findall(r'<pre data-lang="luau" data-solves="(\w+)"><code>([\s\S]*?)</code></pre>', s):   # a full answer on the page: run it the way a reader would
            with tempfile.TemporaryDirectory() as d:
                (pathlib.Path(d) / 'answer.luau').write_text(html.unescape(code) + '\n'); r = sh(f'python3 "{HERE}/samples.py" {e} answer.luau', d)
                note(r.returncode == 0 and r.stdout.count('ok   sample') >= 3, f'{page}: the answer to {e} passes samples.py', r.stdout + r.stderr); total += 3
        print(f'{page}: {len(exs)} exercises, {total} samples checked')
        for a, u in re.findall(r'<a( data-says="[^"]*")? ?href="([^"]+)"', s):
            u = html.unescape(u)
            if u.startswith('#'): note(u[1:] in ids, f'{page}: link inside the page {u}')
            elif u.startswith('http'): links.setdefault(u, page)
            if a: quotes.append((page, html.unescape(a[12:-1]), u))
        print(f'{page}: {n} programs, {len(quotes)} quotes so far, {len(links)} links so far')
        if not local:
            for kind, t in re.findall(r'data-cover="(\w+)"([\s\S]*?)</table>', s):
                have = re.findall(r'href="([^"#][^"]*)"', t); want = official(kind)
                cut = {'book': r'book/(.*)\.html', 'ref': r'reference/(.*)\.html', 'nom': r'nomicon/(.*)\.html', 'spec': '#(.*)', 'mem': '#(.*)', 'gostd': r'go\.dev/(.*)', 'cpplang': r'language/(.*)', 'cpplib': r'\.com/cpp/(.*)', 'clang': r'language/(.*)', 'clib': r'\.com/c/(.*)', 'lpic1': '#(.*)', 'lpic2': '#(.*)', 'kadmin': r'admin-guide/(.*)\.html', 'luaudoc': r'luau\.org/(.*)', 'lint': r'lint/#(.*)', 'luaulib': ''}[kind]
                got = [html.unescape(m[1]) for h in have if (m := re.search(cut, h))] if kind != 'luaulib' else re.findall(r'<code>([^<]+)</code>', t)
                note(len(want) > 10 and want == set(got) and len(got) == len(set(got)), f'{page}: covers {kind}', f'missing {sorted(want - set(got))} extra {sorted(set(got) - want)} twice {sorted({g for g in got if got.count(g) > 1})}')
                print(f'{page}: {kind} table of contents: {len(want)} parts, all placed' if want == set(got) else f'{page}: {kind} does not match')
    with cf.ThreadPoolExecutor(6) as ex:
        for r in ex.map(program, jobs): note(*r)
    print(f'{len(jobs)} programs run')
    if not local:
        std = {'https://pkg.go.dev/' + p for p in official('gostd')} if 'go' in (args or TOOL) else set()   # listed there, so the page exists
        links = {u: p for u, p in links.items() if u not in std}
        with cf.ThreadPoolExecutor(8) as ex: list(ex.map(fetch, {u.split('#')[0] for u in links}))
        for u, page in links.items():
            b, _, frag = u.partition('#'); t = fetch(b)
            if u.startswith('https://github.com/wildtron/artifacts/tree/main/'): note((HERE.parent / u.split('/main/')[1]).exists(), f'{page}: {u}'); continue
            if u.startswith('https://artifacts.sjf.gdn/'): note((HERE.parent / u.split('.gdn/')[1]).exists(), f'{page}: {u}'); continue
            note(not t.startswith('HTTP '), f'{page}: {u}', t[:20])
            if frag and not t.startswith('HTTP '): note(re.search(r'\b(id|name)=["\']?' + re.escape(frag) + r'["\' >]', html.unescape(t)), f'{page}: no such part {u}')
        for page, q, u in quotes: note(norm(q) in text_of(fetch(u.split('#')[0])), f'{page}: quote not found: {q}', u)
        print(f'{len(links) + len(std)} links checked, {len(quotes)} quotes looked up')
    for page in args or TOOL:
        r = sh(f'python3 accept.py {TOOL[page]}', HERE, 600); note(r.returncode == 0, f'{TOOL[page]} acceptance', r.stdout + r.stderr); print(TOOL[page], 'acceptance:', r.stdout.count('ok   '), 'checks passed')
        unit = {'rust': 'cargo test -q', 'go': 'go vet . && go test -race .', 'luau': 'luau-analyze runner.luau test.luau && luau test.luau'}.get(page)
        if unit: r = sh(unit, HERE / TOOL[page], 600); note(r.returncode == 0, f'{TOOL[page]} unit tests', r.stdout + r.stderr)
    print('ALL PROVEN' if not fails else f'{fails} FAILED'); return bool(fails)
if __name__ == '__main__': sys.exit(main())
