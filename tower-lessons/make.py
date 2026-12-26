#!/usr/bin/env python3
"""Writes ../tower-adventure.html from page.html and the lesson stages. Then run `node build.js`.

In page.html:
  {{new STAGE FILE}}            a whole new file
  {{diff STAGE FILE N [N..]}}   changes number N of that file since the stage before (python3 steps.py lists them)
  {{gone STAGE FILE}}           a file this stage deletes; the text around it must say so
  {{full STAGE}}                every file this stage touched, folded, to compare with
  {{img NAME|ALT}}              a picture from img/
It stops if a change is left out or shown twice, so following the page gives exactly the tested code."""
import base64, html, re, sys
from pathlib import Path
from steps import HERE, STAGES, files, hunks, read

LANG = {'.cpp': 'cpp', '.hpp': 'cpp', '.vert': 'cpp', '.frag': 'cpp', '.txt': 'sh'}
used = {}
esc = html.escape

def before(stage): return STAGES[STAGES.index(stage) - 1]
def lang(file): return LANG[Path(file).suffix]
def head(file, note): return f'<div class="file"><b>{file}</b> <span>{note}</span></div>'
def use(*key):
    if key in used: sys.exit(f'shown twice: {key}')
    used[key] = True

def place(new, at):
    """The function a line belongs to, so the reader can find it."""
    if new[at:at + 1] and re.match(r'\S', new[at]): return ''
    for line in reversed(new[:at]):
        if re.match(r'[})]', line): return ''
        m = re.match(r'(?:static |struct |class )?[\w:*&<> ]*?[*& ]?(\w+)\(', line)
        if m and not line.startswith(('static_assert', 'set', 'add_', 'target_')): return f'in {m[1]}()'
        m = re.match(r'(?:struct|class) (\w+)', line)
        if m: return f'in {m[1]}'
    return ''

def show_new(stage, file):
    use(stage, file, 'new')
    return head(file, 'new file') + f'<pre data-lang="{lang(file)}"><code>{esc(chr(10).join(read(stage, file)[0]))}</code></pre>'

def show_diff(stage, file, *numbers):
    old, new = read(before(stage), file)[0], read(stage, file)[0]
    every = hunks(before(stage), stage, file)
    out, last, first = [], None, None
    def line(kind, text): out.append(f'<span class="{kind}">{esc(text) or " "}</span>')
    for n in map(int, numbers):
        use(stage, file, n)
        o0, o1, n0, n1 = every[n]
        start = max(n0 - 2, 0) if last is None else n0 - 2
        if last is not None:
            if start - last <= 8: start = last
            else:
                for l in new[last:last + 2]: line('ctx', l)
                line('gap', '…')
        else: first = n0
        for l in new[start:n0]: line('ctx', l)
        for l in old[o0:o1]: line('del', l)
        for l in new[n0:n1]: line('add', l)
        last = n1
    for l in new[last:last + 2]: line('ctx', l)
    return head(file, place(new, first) if file.endswith('pp') else '') + f'<pre class="diff"><code>{"".join(out)}</code></pre>'

def show_gone(stage, file): use(stage, file, 'gone'); return ''

def show_full(stage):
    old = set(files(before(stage)))
    changed = [f for f in files(stage) if f not in old or read(before(stage), f)[0] != read(stage, f)[0]]
    body = ''.join(f'<details><summary>{f}</summary><pre data-lang="{lang(f)}"><code>{esc(chr(10).join(read(stage, f)[0]))}</code></pre></details>' for f in changed)
    return f'<details class="full"><summary>Lost? Compare with the finished files</summary>{body}</details>'

def show_img(rest):
    name, alt = rest.split('|')
    data = base64.b64encode((HERE / 'img' / f'{name}.webp').read_bytes()).decode()
    return f'<img src="data:image/webp;base64,{data}" alt="{esc(alt)}" width="640" height="360" loading="lazy">'

def fill(m):
    kind, rest = m[1], m[2]
    if kind == 'img': return show_img(rest)
    return {'new': show_new, 'diff': show_diff, 'gone': show_gone, 'full': show_full}[kind](*rest.split())

template = (HERE / 'page.html').read_text()
MARKER = r'\{\{(\w+) ([^}]+)\}\}'
if template.count('{{') != len(re.findall(MARKER, template)): sys.exit('page.html has a broken {{...}}')
page = re.sub(MARKER, fill, template)

missing = []
for a, b in zip(STAGES, STAGES[1:]):
    for f in sorted(set(files(a)) | set(files(b))):
        old, new = read(a, f)[0], read(b, f)[0]
        if not old: need = [(b, f, 'new')]
        elif not new: need = [(b, f, 'gone')]
        else:
            hs = hunks(a, b, f); need = [(b, f, i) for i in range(len(hs))]
            built, at = [], 0      # apply the changes to the old file: it must become the new one
            for o0, o1, n0, n1 in hs: built += old[at:o0] + new[n0:n1]; at = o1
            assert built + old[at:] == new, (b, f)
        missing += [k for k in need if k not in used]
if missing: sys.exit('not on the page:\n' + '\n'.join(' '.join(map(str, k)) for k in missing))
(HERE.parent / 'tower-adventure.html').write_text(page)
print(f'wrote tower-adventure.html, {len(used)} changes shown')
