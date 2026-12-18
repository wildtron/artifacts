#!/usr/bin/env python3
"""Runs the samples of one exercise against your program. It gives the input on standard input and compares what you print.
  python3 samples.py r7 ./my-word-count        (r7 is in the link "3 samples" under the exercise)
  python3 samples.py u7 my-word-count.luau     a Luau script gets the input as its argument: local input = ...
  python3 samples.py r7                        shows the samples"""
import html, pathlib, re, subprocess, sys
HERE = pathlib.Path(__file__).parent
def samples(page):
    """{exercise: [(input, expected output), ...]} for one page, read from the page itself."""
    text = lambda t: html.unescape(t)
    return {i: [(text(a), text(b)) for a, b in re.findall(r'<pre class="in">([\s\S]*?)</pre></td><td><pre>([\s\S]*?)</pre>', body)]
            for i, body in re.findall(r'<details class="io" id="io-(\w+)"[^>]*>([\s\S]*?)</details>', page)}
same = lambda a, b: [l.rstrip() for l in a.strip('\n').split('\n')] == [l.rstrip() for l in b.strip('\n').split('\n')]   # spaces at the end do not count
def main():
    found = [s[sys.argv[1]] for p in HERE.parent.glob('*.html') if len(sys.argv) > 1 and sys.argv[1] in (s := samples(p.read_text()))]
    if not found or not found[0]: sys.exit(__doc__)
    bad = 0
    for n, (given, want) in enumerate(found[0], 1):
        if len(sys.argv) == 2: print(f'--- sample {n}, input\n{given}\n--- expected\n{want}'); continue
        cmd = ['luau', sys.argv[2], '-a', given + '\n'] if sys.argv[2].endswith('.luau') and len(sys.argv) == 3 else sys.argv[2:]   # Luau has no standard input
        try: got = subprocess.run(cmd, input=given + '\n', capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired: bad += 1; print(f'FAIL sample {n}: no end after 20 seconds'); continue
        if same(got.stdout, want): print(f'ok   sample {n}')
        else: bad += 1; print(f'FAIL sample {n}\n--- input\n{given}\n--- expected\n{want}\n--- your program\n{got.stdout}{got.stderr}')
    return bad > 0
if __name__ == '__main__': sys.exit(main())
