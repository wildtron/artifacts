"""Run every exercise in the toolbox and write the real output into ../assembly.html.

    ./run.sh check              run all, write the page
    ./run.sh check first gdb    run only those sections, print problems, don't write

Each exercise runs in a fresh temp folder with a fixed environment, so output is the
same on every run. Every exercise lists strings that must appear in its output
(`must`) and the exit code it must end with: if a solution breaks, the check fails.
"""
import html
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "assembly.html"
EXERCISES = []
MAX_LINES = 40


def E(sec, title, q, run, files=None, given=None, hidden=None, prep=None, hint=None,
      must=(), code=0, note=None):
    """files: the solution (hidden in a fold). given: shown with the question.
    hidden: written but never shown. prep: setup command, not shown."""
    assert must or code, f"{title}: needs `must` strings or a non-zero exit code to prove it ran right"
    EXERCISES.append(dict(sec=sec, title=title, q=q, run=run, files=files or {},
                          given=given or {}, hidden=hidden or {}, prep=prep, hint=hint,
                          must=[must] if isinstance(must, str) else list(must),
                          code=code, note=note))


def execute(ex):
    with tempfile.TemporaryDirectory(prefix="ex-") as d:
        for name, text in {**ex["hidden"], **ex["given"], **ex["files"]}.items():
            p = Path(d, name)
            p.write_text(text.lstrip("\n"))
            if text.startswith("#!"):
                p.chmod(0o755)
        env = {"PATH": os.environ["PATH"], "HOME": d, "LANG": "C.UTF-8", "TERM": "dumb"}
        def sh(cmd):
            return subprocess.run(["bash", "-c", f"cd {d} && {cmd}"], env=env, timeout=60,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  errors="replace")
        if ex["prep"]:
            r = sh(ex["prep"])
            if r.returncode:
                return None, f"prep failed:\n{r.stdout}"
        r = sh(ex["run"])
        rc, out = r.returncode, r.stdout
        if rc < 0:  # killed by a signal: report it the way a shell does
            out += f"{signal.strsignal(-rc)}\n"
            rc = 128 - rc
        # Show the random temp folder as "." so output is the same on every run.
        return rc, out.replace(d, ".")


def code(name, text):
    lab = f'<div class="lang">{html.escape(name)}</div>' if name else ""
    return f"{lab}<pre><code>{html.escape(text.strip(chr(10)))}</code></pre>"


def output(rc, out):
    lines = out.rstrip("\n").split("\n") if out.strip() else []
    more = ""
    if len(lines) > MAX_LINES:
        more = f'<p class="more">… {len(lines) - MAX_LINES} more lines</p>'
        lines = lines[:MAX_LINES]
    body = html.escape("\n".join(lines)) if lines else "(no output)"
    return f'<pre class="out"><code>{body}</code></pre>{more}<p class="rows">exit code {rc}</p>'


def main():
    only = set(sys.argv[1:])
    problems, blocks = [], {}
    todo = [(n, ex) for n, ex in enumerate(EXERCISES, 1) if not only or ex["sec"] in only]
    for n, ex in todo:
        before = len(problems)
        rc, out = execute(ex)
        if rc is None:
            problems.append(f"#{n} {ex['title']}: {out}")
            continue
        if rc != ex["code"]:
            problems.append(f"#{n} {ex['title']}: exit code {rc}, expected {ex['code']}\n{out}")
        for m in ex["must"]:
            if m not in out:
                problems.append(f"#{n} {ex['title']}: output lacks {m!r}\n{out}")
        given = "".join(code(k, v) for k, v in ex["given"].items())
        sol = "".join(code(k, v) for k, v in ex["files"].items())
        hint = f'<details><summary>Hint</summary><p>{ex["hint"]}</p></details>' if ex["hint"] else ""
        note = f'<details class="sol"><summary>Notes</summary><p>{ex["note"]}</p></details>' if ex["note"] else ""
        blocks.setdefault(ex["sec"], []).append(
            f'<div class="ex" id="ex-{n}" data-ex="{n}">'
            f'<h4><span class="num">{n}</span>{html.escape(ex["title"])}</h4>'
            f'<p>{ex["q"]}</p>{given}{hint}'
            + code("Run", ex["run"])
            + (f'<details class="sol"><summary>Solution</summary>{sol}</details>' if sol else "")
            + f'<div class="expect"><div class="lbl">Expected output</div>{output(rc, out)}</div>'
            + note + '</div>')
        print(f"{'ok  ' if len(problems) == before else 'FAIL'} #{n} {ex['title']}", flush=True)

    if problems:
        print("\n\n".join(problems))
        sys.exit(1)
    if only:
        print(f"{len(todo)} exercises passed (page not written: only some sections ran)")
        return
    page = PAGE.read_text()
    for sec, items in blocks.items():
        pat = re.compile(rf"(<!--EX:{sec}-->).*?(<!--/EX:{sec}-->)", re.S)
        if not pat.search(page):
            sys.exit(f"marker <!--EX:{sec}--> missing in {PAGE.name}")
        page = pat.sub(lambda m: m.group(1) + "\n" + "\n".join(items) + "\n" + m.group(2), page)
    page = re.sub(r"(<span id=\"total\">)\d+(</span>)", rf"\g<1>{len(EXERCISES)}\2", page)
    PAGE.write_text(page)
    print(f"{len(EXERCISES)} exercises checked and written to {PAGE.name}")


if __name__ == "__main__":
    for f in sorted((HERE / "exercises").glob("*.py")):
        exec(compile(f.read_text(), str(f), "exec"), {"E": E})
    main()
