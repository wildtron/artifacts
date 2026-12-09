"""myless: the C pager."""
import signal, tempfile
from pathlib import Path
from ptytest import Term

ROOT = Path(__file__).resolve().parent.parent
LESS = str(ROOT / "build/c/myless")


def sample():
    d = tempfile.mkdtemp()
    f = Path(d, "book.txt")
    lines = [f"line {i:03d} some text" for i in range(1, 101)]
    lines[59] = "line 060 the needle is here"
    lines[4] = "line 005\tafter a tab"
    lines[9] = "line 010 héllo wörld ✓"
    f.write_text("\n".join(lines) + "\n")
    return str(f)


def test_first_page_and_status():
    t = Term([LESS, sample()])
    try:
        t.wait_for("line 001")
        assert "book.txt  lines 1-23/100  23%" in t.text(), t.text()
        assert "line 005        after a tab" in t.text()      # the tab became spaces up to column 16
        assert "line 010 héllo wörld ✓" in t.text()           # UTF-8 comes through intact
    finally:
        t.close()


def test_scrolling_keys():
    t = Term([LESS, sample()])
    try:
        t.wait_for("line 001")
        t.send("j");  t.wait_for("lines 2-24/100")
        t.send("\x1b[B"); t.wait_for("lines 3-25/100")        # arrow down
        t.send(" ");  t.wait_for("lines 25-47/100")           # a page, keeping one line of context
        t.send("G");  t.wait_for("(END)")
        assert "line 100" in t.text()
        t.send("g");  t.wait_for("lines 1-23/100")
        t.send("\x1b[6~"); t.wait_for("lines 23-45/100")      # PageDown
    finally:
        t.close()


def test_search_highlights_and_jumps():
    t = Term([LESS, sample()])
    try:
        t.wait_for("line 001")
        t.send("/needle\r")
        t.wait_for("line 060 the needle is here")
        assert t.text().splitlines()[0].startswith("line 060"), t.text()
        col = t.text().splitlines()[0].index("needle")
        assert t.screen.buffer[0][col].reverse, "the match should be drawn in reverse video"
        assert not t.screen.buffer[0][0].reverse
        t.send("n"); t.wait_for("Pattern not found: needle")
    finally:
        t.close()


def test_resize_redraws():
    t = Term([LESS, sample()])
    try:
        t.wait_for("line 001")
        t.resize(10, 40)
        t.wait_for("lines 1-9/100")
        assert "book.txt" in t.text().splitlines()[-1], t.text()
    finally:
        t.close()


def test_pipe_into_it():
    t = Term(["sh", "-c", f"printf 'alpha\\nbeta\\ngamma\\n' | {LESS}"])
    try:
        t.wait_for("gamma")
        assert "(stdin)  lines 1-3/3  (END)" in t.text(), t.text()
        t.send("q")
        assert t.wait_exit() == 0
    finally:
        t.close()


def test_quit_restores_the_terminal():
    t = Term([LESS, sample()])
    try:
        t.wait_for("line 001")
        assert not t.restored(), "raw mode should be on while it runs"
        t.send("q")
        assert t.wait_exit() == 0
        assert t.restored(), "terminal modes were not put back after q"
    finally:
        t.close()


def test_sigterm_restores_the_terminal():
    t = Term([LESS, sample()])
    try:
        t.wait_for("line 001")
        t.kill(signal.SIGTERM)
        assert t.wait_exit() == 128 + signal.SIGTERM
        assert t.restored(), "terminal modes were not put back after SIGTERM"
    finally:
        t.close()
