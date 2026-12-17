#!/usr/bin/env python3
"""Acceptance tests for the three tools. They only use the command line, so they test your version too.
  python3 accept.py hoard /path/to/hoard     (also: pulse, sift; no path means: build and test the one in this folder)"""
import csv, filecmp, http.server, io, json, os, pathlib, random, signal, socket, sqlite3, subprocess, sys, tempfile, threading, time
HERE = pathlib.Path(__file__).parent
BUILD = {'hoard': ('cargo build -q --release', 'target/release/hoard'), 'pulse': ('go build', 'pulse'),
         'sift': ('cmake -B build . >/dev/null && cmake --build build >/dev/null', 'build/sift')}
fails = 0
def ok(what, cond, detail=''):
    global fails
    print('ok  ' if cond else 'FAIL', what, '' if cond else f'| {detail}'); fails += not cond
def run(*a, **k): return subprocess.run([str(x) for x in a], capture_output=True, timeout=60, **k)

def tree(root):
    out = {}
    for d, ds, fs in os.walk(os.fsencode(root)):
        for n in ds + fs:
            p = os.path.join(d, n); s = os.lstat(p)
            what = os.readlink(p) if os.path.islink(p) else open(p, 'rb').read() if os.path.isfile(p) else None
            out[os.path.relpath(p, os.fsencode(root))] = (s.st_mode, what, s.st_mtime_ns if os.path.isfile(p) and not os.path.islink(p) else 0)
    return out

def hoard(b, t):
    src = t / 'src'; (src / 'a' / 'empty dir').mkdir(parents=True); store = t / 'store'
    big = random.Random(1).randbytes(3_500_000)
    (src / 'big').write_bytes(big); (src / 'a' / 'copy').write_bytes(big); (src / 'none').touch()
    (src / 'run.sh').write_text('echo hi\n'); (src / 'run.sh').chmod(0o750)
    (src / 'é 100%\nline').write_text('odd name'); open(os.path.join(os.fsencode(src), b'\xff\xfe'), 'wb').write(b'not utf-8')
    (src / 'link').symlink_to('/nowhere'); os.utime(src / 'run.sh', ns=(1, 1_234_567_890_123_456_789))
    (src / 'locked').mkdir(); (src / 'locked' / 'f').write_text('x'); (src / 'locked').chmod(0o555)
    r = run(b, 'dupes', src); ok('dupes finds the copy and counts the waste', r.returncode == 0 and b'a/copy' in r.stdout and b'wasted: 3500000 bytes' in r.stdout, r)
    os.link(src / 'big', t / 'hard'); (t / 'hl').mkdir(); os.link(src / 'big', t / 'hl' / '1'); os.link(src / 'big', t / 'hl' / '2')
    ok('dupes: hard links waste nothing', b'wasted: 0 bytes' in run(b, 'dupes', t / 'hl').stdout)
    ok('save refuses a folder that is not a store', run(b, 'save', t, src).returncode == 1)
    ok('init works', run(b, 'init', store).returncode == 0); ok('init refuses a folder in use', run(b, 'init', store).returncode == 1)
    r = run(b, 'save', store, src); ok('save works', r.returncode == 0, r); sid = r.stdout.split()[1].decode()
    size = sum(p.stat().st_size for p in (store / 'chunks').rglob('*') if p.is_file())
    ok('equal data is stored once', size < 3_600_000, size)
    r = run(b, 'save', store, src); ok('a second save adds nothing', b' 0 bytes new' in r.stdout, r)
    ok('list shows the snapshot', sid.encode() in run(b, 'list', store).stdout)
    r = run(b, 'restore', store, sid, t / 'back'); ok('restore works', r.returncode == 0, r)
    ok('every name, byte, mode, link and time comes back', tree(src) == tree(t / 'back'), tree(src).keys() ^ tree(t / 'back').keys())
    ok('restore refuses a folder in use', run(b, 'restore', store, sid, src).returncode == 1)
    ok('restore refuses an unknown id', run(b, 'restore', store, 'zzz', t / 'b2').returncode == 1)
    ok('verify passes', run(b, 'verify', store).returncode == 0)
    c = max((p for p in (store / 'chunks').rglob('*') if p.is_file()), key=lambda p: p.stat().st_size)
    d = bytearray(c.read_bytes()); d[100] ^= 1; c.write_bytes(d)
    r = run(b, 'verify', store); ok('verify finds one flipped bit and names the file', r.returncode == 1 and b'big' in r.stdout, r)
    r = run(b, 'restore', store, sid, t / 'b3'); ok('restore refuses damaged data', r.returncode == 1, r)
    (src / 'locked').chmod(0o755); [os.chmod(p / 'locked', 0o755) for p in (t / 'back', t / 'b3') if (p / 'locked').exists()]

def pulse(b, t):
    state = {'code': 200}
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == '/slow': time.sleep(3)
            self.send_response(404 if self.path == '/gone' else state['code']); self.end_headers()
        def log_message(self, *a): pass
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    u = f'http://127.0.0.1:{s.server_port}'
    r = run(b, 'check', u + '/'); ok('check: up gives exit 0', r.returncode == 0 and r.stdout.startswith(b'UP'), r)
    r = run(b, 'check', u + '/', u + '/gone', 'http://127.0.0.1:1/'); ok('check: one line each, exit 1 if any is down', r.returncode == 1 and [l.split()[0] for l in r.stdout.splitlines()] == [b'UP', b'DOWN', b'DOWN'], r)
    ok('check refuses something that is not a web address', run(b, 'check', 'file:///etc/passwd').returncode == 1)
    with socket.socket() as f: f.bind(('127.0.0.1', 0)); port = f.getsockname()[1]
    (t / 'sites.json').write_text(json.dumps([{'name': '<b>web', 'url': u + '/', 'every': '100ms'}, {'name': 'slow', 'url': u + '/slow', 'every': '100ms', 'timeout': '200ms'}]))
    (t / 'n.sh').write_text(f'#!/bin/sh\necho "$1 $2" >> {t}/alerts\n'); (t / 'n.sh').chmod(0o755)
    def start(): return subprocess.Popen([b, 'serve', '-config', t / 'sites.json', '-addr', f'127.0.0.1:{port}', '-data', t / 'h.jsonl', '-notify', t / 'n.sh'], stderr=subprocess.PIPE)
    def get(path='/api/status'): return subprocess.run(['curl', '-s', f'http://127.0.0.1:{port}{path}'], capture_output=True).stdout
    def wait(f):
        for _ in range(80):
            try:
                if f({x['site']: x for x in json.loads(get())}): return True
            except ValueError: pass
            time.sleep(.1)
        return False
    p = start()
    ok('serve: up and down are told apart', wait(lambda d: d['<b>web']['state'] == 'up' and d['slow']['state'] == 'down'), get())
    ok('a slow site does not hold up a fast one', wait(lambda d: d['<b>web']['checks'] >= 5), get())
    page = get('/'); ok('the page shows names as text, not as HTML', b'&lt;b&gt;web' in page and b'<b>web' not in page, page[:300])
    state['code'] = 500; ok('a change to down is seen', wait(lambda d: d['<b>web']['state'] == 'down'), get()); time.sleep(.5)
    state['code'] = 200; ok('and back up', wait(lambda d: d['<b>web']['state'] == 'up'), get()); time.sleep(.3)
    a = (t / 'alerts').read_text(); ok('one alert per change, not one per check', a.count('<b>web down') == 1 and a.count('<b>web up') == 1 and a.count('slow down') == 1, a)
    began = time.time(); p.send_signal(signal.SIGTERM); ok('SIGTERM stops it cleanly and fast', p.wait(10) == 0 and time.time() - began < 3, p.returncode)
    n = len((t / 'h.jsonl').read_text().splitlines())
    with open(t / 'h.jsonl', 'a') as f: f.write('{"site":"slo')
    p = start(); ok('a restart keeps the history, even after a cut-off line', wait(lambda d: sum(x['checks'] for x in d.values()) >= n), get())
    time.sleep(.5); p.terminate(); p.wait(10); ok('a restart does not repeat an alert', (t / 'alerts').read_text().count('slow down') == 1); s.shutdown()

def sift(b, t):
    rng = random.Random(7); names = ['plain', 'a,b', 'say "hi"', 'two\nlines', 'é', 'x y']
    rows = [(rng.choice(names), rng.choice(['200', '404', '500']), str(rng.randrange(1000)), str(rng.randrange(-50, 50) / 4)) for _ in range(5000)]
    with open(t / 'd.csv', 'w', newline='') as f: w = csv.writer(f); w.writerow(['name', 'status', 'ms', 'x']); w.writerows(rows)
    db = sqlite3.connect(':memory:'); db.execute('create table d(name text, status int, ms int, x real)'); db.executemany('insert into d values(?,?,?,?)', rows)
    def same(a, b):
        try: return abs(float(a) - float(b)) < 1e-6
        except ValueError: return str(a) == str(b)
    for q in ["select *", "select name, ms where ms > 990", "select count(*)", "select count(*) where ms > 5000", "select status, count(*), sum(ms), min(x), max(x), avg(ms) group by status order by 3 desc",
              "select name, status, sum(x) where not (status = 200 or ms < 100) and x >= 1.5 group by name, status order by 3 limit 4", "select min(name), max(name)", "select name, count(*) where name != 'a,b' group by name order by 2 desc",
              "select name, ms where status = 404 or status = 500 and ms <= 10", "select sum(x)", "SELECT ms WHERE name = 'say \"hi\"' ORDER BY 1 LIMIT 3"]:
        head, _, tail = q.partition(' where ' if ' where ' in q else ' WHERE ')
        sql = f'{head} from d where {tail}' if tail else (q.replace(' group by', ' from d group by') if ' group by' in q else q + ' from d')
        r = run(b, q, t / 'd.csv'); got = list(csv.reader(io.StringIO(r.stdout.decode(), newline='')))[1:]; want = db.execute(sql).fetchall()
        if 'order' not in q.lower(): got.sort(); want = sorted(want, key=lambda r: [str(c) for c in r]); got, want = (sorted(map(lambda r: [str(float(c)) if c.replace('.', '', 1).lstrip('-').isdigit() else str(c) for c in map(str, r)], z)) for z in (got, want))
        ok(f'same answer as SQLite: {q}', r.returncode == 0 and len(got) == len(want) and all(same(x, y) for g, w in zip(got, want) for x, y in zip(g, w)), (r.stderr, got[:3], want[:3]))
    r = run(b, "select name where name contains 'lines' limit 1", t / 'd.csv'); ok('contains, and a line break inside quotes', r.stdout == b'name\n"two\nlines"\n', r)
    ok('reads standard input and another separator', run(b, '-d', ';', 'select b', '-', input=b'a;b\r\n1;2\r\n').stdout == b'b\n2\n')
    ok('an empty cell is not zero', run(b, 'select avg(a), sum(b)', '-', input=b'a,b\n4,\n,\n').stdout == b'avg(a),sum(b)\n4,\n')
    ok('the table lines up', run(b, '-t', 'select *', '-', input=b'a,b\nlong,1\n').stdout == b'a     b\nlong  1\n')
    for q, data in [('select nope', b'a\n1\n'), ('select a where', b'a\n1\n'), ('select a where a ~ 1', b'a\n1\n'), ('select a, count(*)', b'a\n1\n'), ('select a', b'a,b\n1\n'), ('select a', b'a\n"1\n'), ('select a', b''), ("select a where a = 'x", b'a\n'),
                    ('select a order by 9', b'a\n1\n'), ('select a limit -1', b'a\n1\n'), ('select a where ' + '(' * 100000, b'a\n1\n'), ('', b'a\n')]:
        r = run(b, q, '-', input=data); ok(f'a clear error, not a crash: {q[:24]!r}', r.returncode == 1 and r.stderr.startswith(b'sift:'), r)

if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in BUILD: sys.exit(__doc__)
    tool = sys.argv[1]
    if len(sys.argv) == 3: binary = pathlib.Path(sys.argv[2]).resolve()
    else: subprocess.run(BUILD[tool][0], shell=True, cwd=HERE / tool, check=True); binary = (HERE / tool / BUILD[tool][1]).resolve()
    with tempfile.TemporaryDirectory() as d:
        try: {'hoard': hoard, 'pulse': pulse, 'sift': sift}[tool](binary, pathlib.Path(d))
        except Exception as e: ok('the rest could not run: a command above is missing or broken', False, repr(e))
    print('ALL OK' if not fails else f'{fails} FAILED'); sys.exit(bool(fails))
