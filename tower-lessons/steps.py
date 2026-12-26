"""Works out what changes between two lesson stages. Each stage folder holds the whole game as it
should be at the end of that stage; a line like `//@ name` ... `//@ /name` marks a piece the page shows."""
import re, subprocess, tempfile
from pathlib import Path

HERE = Path(__file__).parent
STAGES = ['s0', 's1a', 's1b', 's2a', 's2b', 's3', 's4', 's5', 's6', 's7', 's8']
MARK = re.compile(r'^\s*(?://|#)@ (/?)(\w+)$')

def read(stage, file):
    """The file without its marks, and where each marked piece is: name -> (first line, line after the last)."""
    path, lines, pieces = HERE / stage / file, [], {}
    if not path.exists(): return [], {}
    for line in path.read_text().split('\n')[:-1]:
        m = MARK.match(line)
        if not m: lines.append(line)
        elif m[1]: pieces[m[2]] = (pieces[m[2]][0], len(lines))
        else: pieces[m[2]] = (len(lines), None)
    return lines, pieces

def files(stage):
    return sorted(str(p.relative_to(HERE / stage)) for p in (HERE / stage).rglob('*') if p.is_file())

def hunks(old_stage, new_stage, file):
    """Changes as (old start, old end, new start, new end), split where a marked piece starts."""
    old, _ = read(old_stage, file); new, pieces = read(new_stage, file)
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d, 'a'), Path(d, 'b')
        a.write_text(''.join(l + '\n' for l in old)); b.write_text(''.join(l + '\n' for l in new))
        out = subprocess.run(['git', 'diff', '--no-index', '--patience', '-U0', a, b], capture_output=True, text=True).stdout
    result = []
    for m in re.finditer(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', out, re.M):
        o, on, n, nn = int(m[1]), int(m[2] or 1), int(m[3]), int(m[4] or 1)
        o0 = o - 1 if on else o; n0 = n - 1 if nn else n
        cuts = sorted({s for s, _ in pieces.values() if n0 < s < n0 + nn} | {n0, n0 + nn}) if nn else [n0, n0]
        for i, (x, y) in enumerate(zip(cuts, cuts[1:])):
            result.append((o0, o0 + on, x, y) if i == 0 else (o0 + on, o0 + on, x, y))
    return result

if __name__ == '__main__':
    for a, b in zip(STAGES, STAGES[1:]):
        print(f'##### {b}')
        for f in sorted(set(files(a)) | set(files(b))):
            old, new = read(a, f)[0], read(b, f)[0]
            if not old and new: print(f'{f}: new, {len(new)} lines'); continue
            for i, (o0, o1, n0, n1) in enumerate(hunks(a, b, f)):
                first = next((l.strip() for l in new[n0:n1] if l.strip()), '') or '-' + next((l.strip() for l in old[o0:o1] if l.strip()), '')
                print(f'{f} {i}: -{o1-o0} +{n1-n0} @{n0+1}  {first[:70]}')
