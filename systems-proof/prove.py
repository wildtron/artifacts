#!/usr/bin/env python3
"""Proof for systems-programming.html. Needs Linux x86-64, gcc, nasm, rustc and go; no root.
  python3 prove.py            run the probes, check every quote and link, check the page matches claims.py
  python3 prove.py --local    the same without the network
  python3 prove.py --write    rewrite the claims table in the page from claims.py"""
import concurrent.futures as cf, html, os, pathlib, re, subprocess, sys, tempfile, time
from claims import CLAIMS
HERE = pathlib.Path(__file__).parent; PAGE = HERE.parent / 'systems-programming.html'
BUILD = {
    'probes': 'gcc -std=gnu23 -O1 -w -pthread probes.c -o {o}/probes',
    'entry': 'nasm -felf64 entry.asm -o {o}/entry.o && ld -o {o}/entry {o}/entry.o',
    'race': 'g++ -std=c++26 -g -fsanitize=thread race.cpp -o {o}/race', 'race_bad': 'g++ -std=c++26 -g -fsanitize=thread -DBROKEN race.cpp -o {o}/race_bad',
    'life': 'g++ -std=c++26 -g -fsanitize=address lifetime.cpp -o {o}/life', 'life_bad': 'g++ -std=c++26 -g -fsanitize=address -DBROKEN lifetime.cpp -o {o}/life_bad',
    'rust': 'rustc --edition 2024 -o {o}/rust sigpipe.rs', 'net': 'go build -o {o}/net net.go'}
ISOLATE = 'unshare -U -c -p -f --mount-proc --kill-child'   # the probes send signals: keep them in their own process tree

def sh(cmd, **k): return subprocess.run(cmd, shell=True, cwd=HERE, capture_output=True, text=True, errors='replace', timeout=120, **k)
def sanitizer(o, name, word):
    good, bad = sh(f'{o}/{name}'), sh(f'{o}/{name}_bad')
    ok = good.returncode == 0 and word not in good.stderr and bad.returncode != 0 and word in bad.stderr
    return ok, f'correct version: clean. Broken version: "{word}" reported' if ok else good.stderr + bad.stderr
def probe(name, o, wrap):
    if name == 'tsan': return sanitizer(o, 'race', 'data race')
    if name == 'asan': return sanitizer(o, 'life', 'heap-use-after-free')
    if name == 'entry': r = sh(f'{o}/entry a b'); return r.returncode == 0, 'stack, registers and error value as claimed' if not r.returncode else f'failed checks: {r.returncode:05b}'
    if name == 'rust': r = sh(f'{o}/rust')
    elif name[:3] == 'go:': r = sh(f'{o}/net {name[3:]}')
    elif name[:3] == 'sh:': r = sh(f'sh box.sh {name[3:]}')
    # gid_map has to start outside the wrapper: a nested namespace inherits setgroups=deny. It sends no signals.
    else: r = sh(f'{o}/probes {name}' if name == 'gid_map' or not wrap else f"{wrap} sh -c '{o}/probes {name}; exit $?'")   # sh is PID 1 there, not the probe: PID 1 is special
    out = (r.stdout + r.stderr).strip()
    return (None if r.returncode == 77 else r.returncode == 0), out

def norm(t): return re.sub(r'(?<=\w-) (?=\w)', '', re.sub(r'\s+', ' ', t.replace('\u2010\n', '').replace('\u2010', '-')))   # man pages split words at line ends
def fetch(url):
    for wait in (0, 3, 10):
        time.sleep(wait)
        with tempfile.NamedTemporaryFile() as f:
            r = subprocess.run(['curl', '-sL', '--compressed', '-m', '60', '-A', 'Mozilla/5.0', '-o', f.name, '-w', '%{http_code}', url], capture_output=True, text=True)
            if r.stdout == '200': return pathlib.Path(f.name).read_bytes().decode('utf8', 'replace')
    return 'HTTP ' + r.stdout
def says(page, quote): return norm(quote) in norm(html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<(script|style)[\s\S]*?</\1>', '', page))))

def table():
    rows = []
    for n, (cid, claim, test, url, quote) in enumerate(CLAIMS, 1):
        how = (f'Run: <code>{test}</code>, and ' if test else '') + ('cited words checked' if quote else 'link checked')
        rows.append(f'<tr id="claim-{cid}"><td>{n}</td><td>{claim}</td><td>{how[0].upper() + how[1:]}</td><td><a href="{url}">{html.escape(url.split("//")[1].split("/")[0] if "man7" not in url else url.split("/")[-1][:-5])}</a></td></tr>')
    return '<!--claims-->\n' + '\n'.join(rows) + '\n<!--/claims-->'
def main():
    fails, skips = [], []
    def note(ok, what, detail=''):
        print({True: 'ok  ', False: 'FAIL', None: 'SKIP'}[ok], what, '|', detail)
        if ok is False: fails.append(what)
        if ok is None: skips.append(what)
    page = PAGE.read_text()
    if '--write' in sys.argv:
        new, n = re.subn(r'<!--claims-->[\s\S]*<!--/claims-->', lambda _: table(), page); assert n == 1; PAGE.write_text(new); return 0

    print('== the page and claims.py agree')
    ids = [c[0] for c in CLAIMS]; used = set(re.findall(r'href="#claim-([\w-]+)"', page))
    note(len(ids) == len(set(ids)) and used == set(ids), 'every claim is used in the text, and every mark has a claim', str(used ^ set(ids) or ''))
    note(table() in page, 'the table on the page is up to date (fix: --write)')
    blocks = re.findall(r'<div class="ex" data-ex="(\w+)">([\s\S]*?)\n</div>', page)
    note(len(blocks) == page.count('class="ex"') > 0 and all('href="http' in b for _, b in blocks), f'all {len(blocks)} exercises have reference links', str([i for i, b in blocks if 'href="http' not in b] or ''))

    prose = re.sub(r'<(script|style|pre|code)\b[\s\S]*?</\1>', '', page)
    raw = re.findall(r'@[\w:.-]+\(\w+\)|\*\*|\]\(', re.sub(r'<[^>]+>', '', prose))
    note(not raw, 'no half-made links or marks in the text', str(raw or ''))
    local = {h.split('#')[0] for h in re.findall(r'href="(?!https?:|#)([^"]+)"', page)}
    gone = [h for h in local if not (HERE.parent / h).is_file()]
    note(not gone, f'all {len(local)} links to files on this site exist', str(gone or ''))
    wrong = [c for c, n in re.findall(r'href="#claim-([\w-]+)"[^>]*>\[(\d+)\]', page) if c not in ids or ids.index(c) + 1 != int(n)]
    note(not wrong, 'every mark shows the number of its row', str(wrong or ''))

    print('== probes')
    with tempfile.TemporaryDirectory() as o:
        for name, cmd in BUILD.items():
            r = sh(cmd.format(o=o)); note(r.returncode == 0, f'build {name}', r.stderr[:300])
        wrap = ISOLATE if sh(ISOLATE + ' true').returncode == 0 else ''
        if not wrap: print('note: no private process tree available, running the probes directly')
        for name in dict.fromkeys(c[2] for c in CLAIMS if c[2]): note(*(lambda r: (r[0], name, r[1]))(probe(name, o, wrap)))
        note(probe('broken', o, wrap)[0] is False, 'known-bad probe is reported as a failure')

    if '--local' not in sys.argv:
        print('== references')
        urls = {u for u in re.findall(r'href="(https?://[^"]+)"', page.split('<!--/md3-bar-->')[-1])} | {c[3] for c in CLAIMS}
        with cf.ThreadPoolExecutor(6) as ex: pages = dict(zip(map(html.unescape, urls), ex.map(lambda u: fetch(html.unescape(u).split('#')[0]), urls)))
        for cid, _, _, url, quote in CLAIMS:
            if quote: note(says(pages[url], quote), f'quote for {cid}', f'"{quote}" in {url}' + (' -> ' + pages[url] if pages[url].startswith('HTTP ') else ''))
        dead = [u + ' ' + p for u, p in pages.items() if p.startswith('HTTP ')]
        note(not dead, f'all {len(pages)} links answer 200', '; '.join(dead))
        note(not says(pages[CLAIMS[1][3]], 'x86-64 rax rbx rcx rdx rsi rdi'), 'known-bad quote is reported as missing')
    print(f'\n{len(CLAIMS)} claims, {len({c[2] for c in CLAIMS if c[2]})} probes. {len(fails)} failed, {len(skips)} skipped. Kernel {os.uname().release}')
    return bool(fails)
if __name__ == '__main__': sys.exit(main())
