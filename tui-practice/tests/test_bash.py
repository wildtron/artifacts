"""myfzf: the Bash fuzzy finder."""
import os, signal, tempfile
from pathlib import Path
from ptytest import Term

ROOT = Path(__file__).resolve().parent.parent
FZF = str(ROOT / "bash/myfzf")
FRUIT = "apple\nbanana\ncherry\nblueberry\napricot\n"


class Run:
    """myfzf with stdin from a file and stdout to a file, on a pty. exec makes our pid the script's pid."""
    def __init__(self, items=FRUIT, args="", rows=24, cols=80):
        d = tempfile.mkdtemp()
        Path(d, "in").write_text(items)
        self.out = Path(d, "out")
        self.t = Term(["bash", "-c", f'exec {FZF} {args} < "{d}/in" > "{d}/out"'], rows=rows, cols=cols)

    def __getattr__(self, name):
        return getattr(self.t, name)

    def result(self):
        return self.out.read_text()


def rows_of(t, word):
    return [i for i, l in enumerate(t.lines()) if l.lstrip(" >").startswith(word)]


def test_lists_everything_with_a_count():
    r = Run()
    try:
        r.wait_for("5/5")
        for w in ("apple", "banana", "cherry", "blueberry", "apricot"):
            assert rows_of(r.t, w), (w, r.text())
        assert r.lines()[-1] == ">" and r.lines()[-2].strip() == "5/5", r.lines()[-3:]   # trailing spaces are dropped
        assert r.screen.cursor.y == 23 and r.screen.cursor.x == 2
    finally:
        r.close()


def test_typing_narrows_with_a_fuzzy_match():
    r = Run()
    try:
        r.wait_for("5/5")
        r.send("an"); r.wait_for("1/5")
        assert rows_of(r.t, "banana") and not rows_of(r.t, "apple"), r.text()
        assert r.lines()[-1] == "> an"
        r.send("\x7f\x7f"); r.wait_for("5/5")                  # backspace twice
        r.send("br"); r.wait_for("1/5")                        # b...r in order: blueberry (not banana: no r)
        assert rows_of(r.t, "blueberry")
    finally:
        r.close()


def test_best_match_is_nearest_the_prompt():
    r = Run("zzap\nap\nxxxxapple\nbap\n")
    try:
        r.wait_for("4/4")
        r.send("ap"); r.wait_for("4/4")
        order = [l.lstrip(" >") for l in r.lines()[:-2] if l.strip()]
        assert order == ["xxxxapple", "zzap", "bap", "ap"], order    # worst at the top, best just above the prompt
        assert r.lines()[-3].startswith("> ap"), r.lines()[-3]       # the selection starts on the best one
    finally:
        r.close()


def test_enter_prints_the_selection_to_stdout():
    r = Run()
    try:
        r.wait_for("5/5")
        r.send("cher"); r.wait_for("1/5")
        r.send("\r")
        assert r.wait_exit() == 0
        assert r.result() == "cherry\n"
    finally:
        r.close()


def test_arrow_and_ctrl_keys_move_the_selection():
    r = Run()
    try:
        r.wait_for("5/5")
        r.send("ap"); r.wait_for("2/5")                        # apple (best), apricot
        r.send("\x1b[A")                                       # up: towards the worse match
        r.send("\r"); assert r.wait_exit() == 0
        assert r.result() == "apricot\n"
    finally:
        r.close()
    r = Run()
    try:
        r.wait_for("5/5")
        r.send("ap\x0e\x10\x0b"); r.wait_for("2/5")            # Ctrl-n (down, stays), Ctrl-p (up), Ctrl-k (up, stays at the end)
        r.send("\x0e\r"); assert r.wait_exit() == 0            # Ctrl-n back down to the best
        assert r.result() == "apple\n"
    finally:
        r.close()


def test_no_match_exits_1_and_cancel_exits_130():
    r = Run()
    try:
        r.wait_for("5/5")
        r.send("zzz"); r.wait_for("0/5")
        r.send("\r"); assert r.wait_exit() == 1
        assert r.result() == ""
        assert r.restored()
    finally:
        r.close()
    r = Run()
    try:
        r.wait_for("5/5")
        r.send("a"); r.send("\x1b")                            # Esc, on its own
        assert r.wait_exit() == 130
        assert r.result() == "", "a cancelled search prints nothing"
        assert r.restored()
    finally:
        r.close()


def test_smart_case_and_clear_keys():
    r = Run("Apple\napple\nBanana\n")
    try:
        r.wait_for("3/3")
        r.send("a"); r.wait_for("3/3")                         # lower case: matches both cases
        r.send("\x15"); r.send("A"); r.wait_for("1/3")         # Ctrl-u clears; a capital makes it case sensitive
        assert rows_of(r.t, "Apple") and not rows_of(r.t, "apple")
        r.send("\x15b"); r.wait_for("1/3")
        r.send("\x17"); r.wait_for("3/3")                      # Ctrl-w deletes the word
    finally:
        r.close()


def test_matched_letters_are_coloured():
    r = Run("banana\n")
    try:
        r.wait_for("1/1")
        r.send("nn"); r.wait_for("1/1")
        row = rows_of(r.t, "banana")[0]
        cols = [x for x in range(2, 8) if r.screen.buffer[row][x].fg == "green"]
        assert cols == [4, 6], cols                            # the n at index 2 and 4 of "banana", after the "> " marker
    finally:
        r.close()


def test_unicode_items_and_query():
    r = Run("café\ncafe\nnaïve ✓\n")
    try:
        r.wait_for("3/3")
        r.send("é"); r.wait_for("1/3")
        assert rows_of(r.t, "café")
        r.send("\x7f"); r.wait_for("3/3")
        r.send("✓"); r.wait_for("1/3")
        r.send("\r"); r.wait_exit()
        assert r.result() == "naïve ✓\n"
    finally:
        r.close()


def test_long_list_scrolls_and_resizes():
    r = Run("".join(f"item{i}\n" for i in range(1, 501)), rows=10, cols=40)
    try:
        r.wait_for("500/500")
        assert len([l for l in r.lines() if l.strip(" >").startswith("item")]) == 8
        r.send("\x1b[5~"); r.send("\x1b[5~")                   # PgUp twice moves the selection past the first screen
        assert r.lines()[0] == "> item15", r.lines()          # 2 pages of 7 further, drawn at the top of the list
        r.resize(14, 50); r.wait_for("500/500")
        assert r.lines()[-1] == ">", r.lines()[-1]
        assert r.lines()[-2].strip() == "500/500"
    finally:
        r.close()


def test_works_in_a_pipeline_and_stdout_stays_clean():
    d = tempfile.mkdtemp()
    out = Path(d, "out")
    t = Term(["bash", "-c", f'printf "one\\ntwo\\nthree\\n" | {FZF} -q tw > "{d}/out"'])
    try:
        t.wait_for("1/3")
        assert t.lines()[-1] == "> tw"
        t.send("\r"); t.wait_exit()
        assert out.read_text() == "two\n"
    finally:
        t.close()


def test_sigterm_and_quit_restore_the_terminal():
    r = Run()
    try:
        r.wait_for("5/5")
        assert not r.restored()
        r.kill(signal.SIGTERM)
        assert r.wait_exit() == 143
        assert r.restored(), "SIGTERM left the terminal in raw mode"
        assert r.result() == ""
    finally:
        r.close()
