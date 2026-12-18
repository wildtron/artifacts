#!/usr/bin/env python3
"""Acceptance tests for the tools. They only use the command line, so they test your version too.
  python3 accept.py hoard /path/to/hoard     (also: pulse, sift, spot, checkup, chore; no path means: build and test the one in this folder)"""
import csv, filecmp, http.server, io, json, os, pathlib, random, signal, socket, sqlite3, subprocess, sys, tempfile, threading, time
HERE = pathlib.Path(__file__).parent
BUILD = {'hoard': ('cargo build -q --release', 'target/release/hoard'), 'pulse': ('go build', 'pulse'),
         'sift': ('cmake -B build . >/dev/null && cmake --build build >/dev/null', 'build/sift'), 'spot': ('make -s', 'spot'), 'checkup': ('true', 'checkup'), 'chore': ('make -s', 'chore')}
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

def spot(b, t):
    """grep -F is the judge. Level 1: the files on the command line. Level 2: the index."""
    rng = random.Random(3); d = t / 'd'; (d / 'deep' / 'er').mkdir(parents=True); (d / '.git').mkdir(); env = {**os.environ, 'LC_ALL': 'C'}
    alphabet = ['a', 'b', 'ab', ' ', 'é', '\n', 'abc', '.', '*']
    for i in range(300): (d / rng.choice(['', 'deep', 'deep/er']) / f'f {i}').write_text(''.join(rng.choice(alphabet) for _ in range(rng.randrange(60))))
    (d / 'bin').write_bytes(b'abc\0abc\n'); (d / 'empty').touch(); (d / 'loop').symlink_to('..'); (d / '.git' / 'x').write_text('abc'); os.mkfifo(d / 'pipe')
    (d / 'long').write_text('x' * 3_000_000 + 'abcabc' + 'y' * 3_000_000)
    files = sorted(p for p in d.rglob('*') if p.is_file() and not p.is_symlink() and '.git' not in p.parts and p.name != 'bin')
    want = lambda text: subprocess.run(['grep', '-nHF', '--', text, *files], capture_output=True, env=env)
    a = files[0]; a.write_text('one\ntwo abc abc\nlast abc')
    r = run(b, 'abc', a); ok('each line once, with its number, also the last one', r.returncode == 0 and r.stdout == f'{a}:2:two abc abc\n{a}:3:last abc\n'.encode(), r)
    ok('nothing found gives exit 1', run(b, 'nope', a).returncode == 1)
    r = run(b, 'abc', t / 'missing', a); ok('a missing file gives an error, and the rest is still searched', r.returncode == 2 and b'missing' in r.stderr and b'two abc' in r.stdout, r)
    ok('a binary file is left alone', run(b, 'abc', d / 'bin').returncode == 1)
    ok('reads standard input', run(b, 'b', input=b'a\nb\n').stdout == b'-:2:b\n')
    with open('/dev/full', 'w') as full: ok('a full disk is an error', subprocess.run([b, 'abc', a], stdout=full, stderr=subprocess.PIPE).returncode == 2)
    ok('no arguments, an empty text or a line break: exit 2', [run(b, *x).returncode for x in ([], ['', a], ['a\nb', a])] == [2, 2, 2])
    texts = ['abc', 'a', 'ab', 'é', 'bé', '.*', 'nope', 'abcabcab', ' a ', 'yyyy'] + [''.join(rng.choice([x for x in alphabet if x != '\n']) for _ in range(rng.randrange(1, 6))) for _ in range(90)]
    bad = [x for x in texts if sorted(run(b, x, *files).stdout.splitlines()) != sorted(want(x).stdout.splitlines())]; ok(f'the same lines as grep, for {len(texts)} texts', not bad, bad[:5])
    index = t / 'i.spot'; r = run(b, 'index', index, d); ok('index works', r.returncode == 0 and index.exists(), r)
    def wrong(): return [x for x in texts if (r := run(b, 'find', index, x)).stdout.splitlines() != (w := want(x)).stdout.splitlines() or r.returncode != w.returncode]
    bad = wrong(); ok(f'find gives the same lines as grep, in order, for {len(texts)} texts', not bad, bad[:5])
    r = subprocess.run([b, 'find', index, 'abc'], cwd='/', capture_output=True); ok('find works from another folder', r.stdout == want('abc').stdout)
    files[5].write_text('now with abcabcab\n'); files[6].unlink(); del files[6]
    bad = wrong(); ok('a changed file is read again, and a removed one is skipped', not bad, bad[:5])
    ok('a folder that is not there gives exit 2', run(b, 'index', t / 'j', t / 'missing').returncode == 2); ok('and leaves no index', not (t / 'j').exists())
    good = index.read_bytes(); crash = []; n = 0
    places = [k for k in range(len(good)) if k < 60 or rng.random() < 1500 / len(good)]
    for k in places:
        x = bytearray(good); x[k] ^= 1 << rng.randrange(8); (t / 'x').write_bytes(x); n += 1
        if run(b, 'find', t / 'x', 'abcab').returncode not in (0, 1, 2): crash.append(k)
    for k in [0, 1, 39, 40, 41, len(good) // 2, len(good) - 1]:
        (t / 'x').write_bytes(good[:k]); n += 1
        if run(b, 'find', t / 'x', 'abc').returncode != 2: crash.append(f'cut at {k}')
    ok(f'{n} damaged indexes: an answer or an error, never a crash', not crash, crash[:5])
    r = run(b, 'find', a, 'abc'); ok('a file that is not an index is refused', r.returncode == 2, r)

def checkup(b, t):
    """Each test is a made-up machine: its own /proc, /etc and /lib/modules, and its own df, dmesg, ss and so on."""
    bin_ = t / 'bin'; bin_.mkdir(); root = t / 'root'
    def command(name, text, code=0): (bin_ / name).write_text(f"#!/bin/sh\ncat <<'EOF'\n{text}\nEOF\nexit {code}\n"); (bin_ / name).chmod(0o755)
    def put(path, text): (root / path).parent.mkdir(parents=True, exist_ok=True); (root / path).write_text(text)
    head = 'Filesystem 1024-blocks Used Available Capacity Mounted on\n'
    def disk(space, inodes='5%', mount='/'): (bin_ / 'df').write_text(f'#!/bin/sh\necho "{head}"\ncase $1 in *i) u={inodes};; *) u={space};; esac\necho "/dev/sda1 100 50 50 $u {mount}"\necho "tmpfs 100 99 1 99% /run"\n'); (bin_ / 'df').chmod(0o755)
    def healthy():
        disk('40%'); command('dmesg', 'all fine'); command('uname', '6.9.0'); command('systemctl', '', 1); command('rc-status', '', 1)
        command('chronyc', 'Leap status     : Normal'); command('ss', 'LISTEN 0 128 0.0.0.0:22 0.0.0.0:*\nLISTEN 0 128 [::]:22 [::]:*\nLISTEN 0 5 127.0.0.1:631 0.0.0.0:*')
        put('proc/meminfo', 'MemTotal: 1000 kB\nMemFree: 1 kB\nMemAvailable: 500 kB\n'); put('proc/mounts', '/dev/sda1 / ext4 rw,relatime 0 0\n'); put('etc/fstab', '/dev/sda1 / ext4 defaults 0 1\n')
        for x in ('memory', 'io'): put(f'proc/pressure/{x}', 'some avg10=0.00 avg60=0.00 avg300=50.00 total=0\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0\n')
        (root / 'lib/modules/6.9.0').mkdir(parents=True, exist_ok=True); (root / 'lib/modules/5.9.0').mkdir(exist_ok=True)
        (t / 'conf').write_text('# mine\nports = 22 443\n')
    env = {**os.environ, 'PATH': f'{bin_}:{os.environ["PATH"]}', 'CHECKUP_ROOT': str(root)}
    def check(*a): return subprocess.run([b, *(a or ('-c', t / 'conf'))], capture_output=True, text=True, env=env, timeout=60)
    def finds(what, code, *words): r = check(); bad = [l for l in r.stdout.splitlines() if l[:4] in ('WARN', 'FAIL')]; ok(what, r.returncode == code and len(bad) == 1 and all(w in bad[0] for w in words), (r.returncode, r.stdout, r.stderr)); healthy()
    healthy(); r = check(); ok('a healthy machine: exit 0, no warning', r.returncode == 0 and 'WARN' not in r.stdout and 'FAIL' not in r.stdout and 'ok' in r.stdout, r)
    r = check('-q', '-c', t / 'conf'); ok('-q says nothing when all is well', r.returncode == 0 and r.stdout == r.stderr == '', r)
    disk('90%'); finds('a disk at 90% is a warning', 1, 'WARN', '90%'); disk('97%'); finds('a disk at 97% is a failure', 2, 'FAIL'); disk('5%', '99%', '/my disk'); finds('no inodes left is found too, and a name with a space is right', 2, '/my disk', 'inodes')
    put('proc/mounts', '/dev/sda1 / ext4 ro,relatime 0 0\n'); finds('a disk that turned read-only', 2, 'read-only')
    put('proc/mounts', '/dev/sda1 / ext4 ro 0 0\n'); put('etc/fstab', '/dev/sda1 / ext4 noatime,ro 0 1\n'); ok('but not if fstab asks for it', check().returncode == 0); healthy()
    put('proc/meminfo', 'MemTotal: 1000 kB\nMemFree: 900 kB\nMemAvailable: 80 kB\n'); finds('little memory left, by MemAvailable and not by MemFree', 1, 'memory', '8%')
    put('proc/pressure/io', 'some avg10=0.00 avg60=0.00 avg300=90.00 total=0\nfull avg10=0.00 avg60=0.00 avg300=35.20 total=0\n'); finds('everything waits for the disk', 1, 'io', '35%')
    command('systemctl', 'web.service loaded failed failed My web\ndb.service loaded failed failed Data'); finds('a failed service under systemd', 2, 'web.service db.service')
    command('rc-status', ' nginx      [  crashed  ]'); finds('a crashed service under OpenRC', 2, 'nginx')
    command('dmesg', '[1.0] Out of memory: Killed process 7 (java)'); finds('a program killed for memory', 1, 'killed 1'); command('dmesg', '[1.0] blk_update_request: I/O error, dev sda'); finds('a disk error', 2, 'disk errors')
    (root / 'lib/modules/6.10.0').mkdir(); finds('a newer kernel waits for a restart (6.10 is newer than 6.9)', 1, '6.10.0'); (root / 'lib/modules/6.10.0').rmdir()
    command('uname', '6.0.0'); finds('the modules of the running kernel are gone', 1, '6.0.0'); command('chronyc', 'Leap status     : Not synchronised'); finds('a clock that nobody checks', 1, 'clock')
    command('ss', 'LISTEN 0 128 *:8080 *:*\nLISTEN 0 128 [::1]:9 [::]:*'); finds('an open port that is not on the list, but loopback is fine', 1, '8080')
    (t / 'conf').write_text(f'skip=disk\nports=$(touch {t}/ran)\n'); check(); ok('a settings file cannot run anything', not (t / 'ran').exists()); healthy()
    disk('99%'); (t / 'conf').write_text('skip=disk time\n'); ok('skip leaves a check out', check().returncode == 0); healthy()
    for bad in ('nonsense', 'disk_wran=5', 'disk_warn=lots'): (t / 'conf').write_text(bad + '\n'); r = check(); ok(f'a clear error for the setting "{bad}"', r.returncode == 3 and 'line 1' in r.stderr, r)
    ok('a wrong option or a missing settings file: exit 3', [check('-x').returncode, check('-c', t / 'none').returncode, check('extra').returncode] == [3, 3, 3])

def chore(b, t):
    """Level 1: tasks in order, each once, with clear errors. Level 2: up to date or not, by the times of the files."""
    def go(text, *args, file='chore.luau'):
        (t / file).write_text(text); return run(b, *args, cwd=t)
    said = lambda r: r.stdout.decode().splitlines()
    names = ['zeta', 'b', 'a', 'mid', 'x1', 'x10', 'x2', 'beta']
    r = go('return {' + ', '.join(f'{n} = {{run = "true"}}' for n in names) + ', b = {desc = "the b one", run = "true"}}')
    ok('no task and no default: the tasks, sorted, with what they do', r.returncode == 0 and said(r) == [n + ('  the b one' if n == 'b' else '') for n in sorted(names)], r)
    diamond = 'return {a = {run = "echo a >> log"}, b = {deps = {"a"}, run = "echo b >> log"}, c = {deps = {"a"}, run = "echo c >> log"}, d = {deps = {"b", "c"}, run = "echo d >> log"}, default = {deps = {"d"}}}'
    r = go(diamond); ok('each task after the ones it needs, and only once', r.returncode == 0 and (t / 'log').read_text() == 'a\nb\nc\nd\n', r)
    (t / 'log').unlink(); r = go(diamond, 'c', 'b'); ok('several goals, in the order given', (t / 'log').read_text() == 'a\nc\nb\n', r)
    r = go('return {a = {run = {"echo one", "echo two"}}}', 'a'); ok('the command line is printed before its output, also when it goes to a pipe', said(r) == ['> echo one', 'one', '> echo two', 'two'], r)
    r = go('return {a = {run = {"echo one", "false", "echo never"}}, b = {deps = {"a"}, run = "echo never"}}', 'b')
    ok('a failing command stops everything, with exit 1 and the name of the task', r.returncode == 1 and b'never' not in r.stdout and b' a ' in r.stderr and b'false' in r.stderr, r)
    r = go('return {a = {deps = {"f", "b"}}, f = {}, b = {deps = {"c"}}, c = {deps = {"a"}}}', 'a'); ok('a cycle is refused and shown, without the tasks that are done', r.returncode == 2 and b'a cycle: a -> b -> c -> a\n' in r.stderr, r)
    r = go('return {a = {}}', 'x'); ok('an unknown task: exit 2', r.returncode == 2 and b'x' in r.stderr, r)
    r = go('return {a = {deps = {"nope"}}, b = {run = "echo b"}}', 'b'); ok('a dependency that does not exist: exit 2, even in a task you did not ask for', r.returncode == 2 and b'nope' in r.stderr and not r.stdout, r)
    r = go('return {a = {dep = {"b"}}}', 'a'); ok('a typo in a field name is caught', r.returncode == 2 and b'dep' in r.stderr, r)
    for bad, why in (('return {a = {run = 5}}', 'run is not a command'), ('return {a = {outputs = {"x", 3}}}', 'an output is not a string'), ('return {a = "echo"}', 'a task is not a table'), ('return {a = {deps = {"b", nil, "c"}}, b = {}, c = {}}', 'a list has a hole'), ('return {a = {inputs = {x = "y"}}}', 'a list has names'), ('return 7', 'the file returns no table')):
        r = go(bad, 'a'); ok(f'a clear error when {why}', r.returncode == 2 and r.stderr.startswith(b'chore: ') and not r.stdout, r)
    r = go('return {\n a = {run = "true"},,\n}', 'a'); ok('a syntax error names the line', r.returncode == 2 and b':2:' in r.stderr, r)
    r = go('string.upper = nil\nreturn {a = {run = "true"}}', 'a'); ok('the task file cannot change the standard library', r.returncode == 2 and b'readonly' in r.stderr, r)
    r = go('local t = {}\nfor i = 1, 3 do\n  t["p" .. i] = {run = `echo {i}`}\nend\nreturn t', 'p1', 'p3'); ok('the task file is a program: tasks made in a loop', said(r) == ['> echo 1', '1', '> echo 3', '3'], r)
    r = go('return {a = {run = "touch made"}}', '-n', 'a'); ok('-n shows the commands and runs nothing', said(r) == ['> touch made'] and not (t / 'made').exists(), r)
    (t / 'other.luau').write_text('return {x = {run = "echo other"}}'); r = run(b, '-f', 'other.luau', 'x', cwd=t); ok('-f reads another task file', said(r)[-1:] == ['other'], r)
    ok('a wrong option or a missing task file: exit 2', [run(b, '-z', cwd=t).returncode, run(b, '-f', 'none.luau', cwd=t).returncode] == [2, 2])
    make = 'return {gen = {run = "echo gen >> log; cp in.txt mid.txt", inputs = {"in.txt"}, outputs = {"mid.txt"}}, out = {deps = {"gen"}, run = "echo out >> log; cp mid.txt out.txt", inputs = {"mid.txt"}, outputs = {"out.txt"}}}'
    def times(**at):
        for name, sec in at.items(): os.utime(t / f'{name}.txt', (1e9 + sec, 1e9 + sec))
    def log(): s = (t / 'log').read_text() if (t / 'log').exists() else ''; (t / 'log').unlink(missing_ok=True); return s
    log(); (t / 'in.txt').write_text('x'); r = go(make, 'out'); ok('missing outputs: everything runs', log() == 'gen\nout\n', r)
    times(**{'in': 0, 'mid': 10, 'out': 20}); r = go(make, 'out'); ok('outputs newer than inputs: nothing runs, and it says so', log() == '' and said(r) == ['chore: gen is up to date', 'chore: out is up to date'], r)
    times(**{'in': 30}); r = go(make, 'out'); ok('a changed input: its task and the tasks after it run again', log() == 'gen\nout\n', r)
    times(**{'in': 0, 'mid': 10, 'out': 5}); r = go(make, 'out'); ok('only the task with an old output runs', log() == 'out\n', r)
    (t / 'out.txt').unlink(); times(**{'in': 0, 'mid': 10}); r = go(make, 'out'); ok('a deleted output is made again', log() == 'out\n', r)
    r = go('return {two = {run = "echo two >> log", inputs = {"in.txt"}, outputs = {"mid.txt", "out.txt"}}}', 'two'); times(**{'in': 5, 'mid': 10, 'out': 0}); r = go('return {two = {run = "echo two >> log", inputs = {"in.txt"}, outputs = {"mid.txt", "out.txt"}}}', 'two')
    ok('with two outputs, the older one counts', log() == 'two\n', r)
    r = go('print = function() end\nreturn {a = {run = "true", outputs = {"in.txt"}}}', 'a'); ok('the task file cannot break chore', said(r) == ['chore: a is up to date'], r)
    (t / 'gone.txt').unlink(missing_ok=True); r = go('return {a = {run = "echo ran >> log", inputs = {"gone.txt"}, outputs = {"in.txt"}}}', 'a'); ok('a missing input: the task runs, so its command can say what is wrong', log() == 'ran\n', r)
    r = go('greeting = "hi"\nreturn {a = {run = "echo " .. greeting}}', 'a'); ok('the task file can make globals of its own', said(r)[-1:] == ['hi'], r)
    r = go('return {a = {run = "echo ran >> log", inputs = {"in.txt"}}}', 'a'); go('return {a = {run = "echo ran >> log", inputs = {"in.txt"}}}', 'a'); ok('a task without outputs always runs', log() == 'ran\nran\n', r)

if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in BUILD: sys.exit(__doc__)
    tool = sys.argv[1]
    if len(sys.argv) == 3: binary = pathlib.Path(sys.argv[2]).resolve()
    else: subprocess.run(BUILD[tool][0], shell=True, cwd=HERE / tool, check=True); binary = (HERE / tool / BUILD[tool][1]).resolve()
    with tempfile.TemporaryDirectory() as d:
        try: {'hoard': hoard, 'pulse': pulse, 'sift': sift, 'spot': spot, 'checkup': checkup, 'chore': chore}[tool](binary, pathlib.Path(d))
        except Exception as e: ok('the rest could not run: a command above is missing or broken', False, repr(e))
    print('ALL OK' if not fails else f'{fails} FAILED'); sys.exit(bool(fails))
