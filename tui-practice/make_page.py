"""Fill the code listings, test lists and line counts on ../tui-development.html from the real files.

Markers in the page:
  <!--SRC path | start-regex | end-regex-->...<!--/SRC-->   lines from the first match of start to the next match of end
  <!--TESTS lang-->...<!--/TESTS-->                          the names of that language's tests, from tests/test_LANG.py
  <!--LOC path-->N<!--/LOC-->                                the number of lines in a file
Run it after you change any code; it stops with an error if an excerpt can no longer be found.
"""
import html
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "tui-development.html"
MAX_LINES = 60


def excerpt(path, start, end):
    lines = (HERE / path).read_text().split("\n")
    i = next((n for n, l in enumerate(lines) if re.search(start, l)), None)
    if i is None:
        sys.exit(f"{path}: nothing matches start {start!r}")
    j = next((n for n in range(i + 1, len(lines)) if re.search(end, lines[n])), None)
    if j is None:
        sys.exit(f"{path}: nothing matches end {end!r} after line {i + 1}")
    if j - i + 1 > MAX_LINES:
        sys.exit(f"{path}: excerpt from {start!r} is {j - i + 1} lines; make it shorter than {MAX_LINES}")
    return "\n".join(lines[i:j + 1])


def src(m):
    path, start, end = (x.strip() for x in m[1].split("|"))
    body = html.escape(excerpt(path, start, end))
    return f'<!--SRC {m[1]}--><div class="src">{path}</div><pre><code>{body}</code></pre><!--/SRC-->'


def tests(m):
    names = re.findall(r"^def test_(\w+)\(", (HERE / "tests" / f"test_{m[1]}.py").read_text(), re.M)
    items = "".join(f"<li>{html.escape(n.replace('_', ' '))}</li>" for n in names)
    return f"<!--TESTS {m[1]}--><ul class=\"tests\">{items}</ul><!--/TESTS-->"


def loc(m):
    return f"<!--LOC {m[1]}-->{len((HERE / m[1]).read_text().splitlines())}<!--/LOC-->"


page = PAGE.read_text()
page = re.sub(r"<!--SRC ([^>]*?)-->.*?<!--/SRC-->", src, page, flags=re.S)
page = re.sub(r"<!--TESTS (\w+)-->.*?<!--/TESTS-->", tests, page, flags=re.S)
page = re.sub(r"<!--LOC ([^>]*?)-->.*?<!--/LOC-->", loc, page, flags=re.S)
PAGE.write_text(page)
print("listings, test lists and line counts filled in")
