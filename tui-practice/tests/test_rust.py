"""myvi: the Rust modal editor."""
import signal, tempfile
from pathlib import Path
from ptytest import Term

VI = str(Path(__file__).resolve().parent.parent / "build/rust/release/myvi")


def make(text):
    f = Path(tempfile.mkdtemp(), "note.txt")
    f.write_text(text)
    return f


def cursor(t):
    return t.screen.cursor.y, t.screen.cursor.x


def test_opens_and_shows_the_file():
    f = make("alpha\nbeta\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("alpha")
        lines = t.lines()
        assert lines[1] == "beta" and lines[2] == "~", lines[:4]
        assert "note.txt" in lines[-2] and "1,1" in lines[-2], lines[-2]
        assert cursor(t) == (0, 0)
    finally:
        t.close()


def test_motions_move_the_real_cursor():
    f = make("foo.bar baz\nsecond line\nthird\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("foo.bar")
        t.send("l"); assert cursor(t) == (0, 1)
        t.send("$"); assert cursor(t) == (0, 10)
        t.send("0w"); assert cursor(t) == (0, 3)           # "foo" then "." is a word of its own
        t.send("w"); assert cursor(t) == (0, 4)
        t.send("j"); assert cursor(t) == (1, 4)
        t.send("G"); assert cursor(t)[0] == 2
        t.send("gg"); assert cursor(t)[0] == 0
        t.send("0\x1b[B\x1b[C"); assert cursor(t) == (1, 1)  # arrow keys work too
    finally:
        t.close()


def test_insert_and_save():
    f = make("")
    t = Term([VI, str(f)])
    try:
        t.wait_for("~")
        t.send("ihello wörld ✓\rline two"); t.wait_for("-- INSERT --")
        assert t.screen.cursor.y == 1
        t.send("\x1b")                          # Esc and the next key must arrive apart, as from a keyboard
        t.send(":wq\r")
        assert t.wait_exit() == 0
        assert f.read_text() == "hello wörld ✓\nline two\n"
    finally:
        t.close()


def test_delete_yank_put_and_undo():
    f = make("one\ntwo\nthree\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("one")
        t.send("dd"); t.wait_for("two"); assert t.lines()[0] == "two"
        t.send("p");  assert t.lines()[:3] == ["two", "one", "three"], t.text()
        t.send("u");  assert t.lines()[:2] == ["two", "three"], t.text()
        t.send("yyjp"); assert t.lines()[:4] == ["two", "three", "two", "~"], t.text()
        t.send("x");  assert t.lines()[2] == "wo"
    finally:
        t.close()


def test_open_lines_and_append():
    f = make("middle\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("middle")
        t.send("oafter"); t.send("\x1b"); t.send("Obefore"); t.send("\x1b"); assert t.lines()[:3] == ["middle", "before", "after"], t.text()   # O opens ABOVE the current line
        t.send("A!"); t.send("\x1b"); assert t.lines()[1] == "before!"
        t.send("kbiX"); t.send("\x1b"); assert t.lines()[0] == "Xmiddle"
    finally:
        t.close()


def test_backspace_joins_lines():
    f = make("ab\ncd\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("ab")
        t.send("ji\x7f"); assert t.lines()[0] == "abcd" and cursor(t) == (0, 2), t.text()
    finally:
        t.close()


def test_quit_refuses_when_dirty_and_q_bang_discards():
    f = make("keep me\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("keep me")
        t.send("x:q\r"); t.wait_for("No write since last change")
        assert t.proc.poll() is None and "[+]" in t.text()
        t.send(":q!\r")
        assert t.wait_exit() == 0
        assert f.read_text() == "keep me\n", "q! must not save"
    finally:
        t.close()


def test_scrolls_a_long_file():
    f = make("".join(f"row {i}\n" for i in range(1, 101)))
    t = Term([VI, str(f)], rows=10, cols=40)
    try:
        t.wait_for("row 1")
        t.send("G"); t.wait_for("row 100")
        lines = t.lines()
        assert lines[7] == "row 100" and cursor(t)[0] == 7, t.text()
        assert "100,1" in lines[8]
    finally:
        t.close()


def test_resize():
    f = make("a\nb\nc\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("a")
        t.resize(8, 30)
        t.wait_for("note.txt")
        assert "note.txt" in t.lines()[6], t.text()
    finally:
        t.close()


def test_cursor_shape_and_restore():
    f = make("x\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("x")
        assert not t.restored()
        t.send("i"); t.wait_for("-- INSERT --")
        t.send("\x1b"); t.send(":q\r")
        assert t.wait_exit() == 0
        assert t.restored()
    finally:
        t.close()


def test_sigterm_and_panic_restore_the_terminal():
    f = make("x\n")
    t = Term([VI, str(f)])
    try:
        t.wait_for("x")
        t.kill(signal.SIGTERM)
        assert t.wait_exit() == 128 + signal.SIGTERM
        assert t.restored(), "SIGTERM left the terminal in raw mode"
    finally:
        t.close()
    t = Term([VI, str(f)])
    try:
        t.wait_for("x")
        t.send(":panic\r")
        assert t.wait_exit() == 101
        assert t.restored(), "a panic left the terminal in raw mode"
        raw = bytes(t.raw)       # pyte ignores the alternate screen, so check the ORDER of what was written
        assert b"\x1b[?1049l" in raw and b"you asked for it" in raw
        assert raw.rindex(b"\x1b[?1049l") < raw.index(b"you asked for it"), \
            "the panic message was printed on the alternate screen, where it vanishes"
    finally:
        t.close()
