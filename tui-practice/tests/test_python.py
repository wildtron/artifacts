"""mylazygit: the Python git client. Runs inside the python image (see python/Dockerfile): needs git."""
import os, signal, subprocess, sys, tempfile
from pathlib import Path
import pyte.graphics
from ptytest import Term

APP = str(Path(__file__).resolve().parent.parent / "python/mylazygit.py")
GREEN, RED = pyte.graphics.FG_BG_256[2], pyte.graphics.FG_BG_256[1]


def sh(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True).stdout.strip()


def make_repo():
    repo = tempfile.mkdtemp()
    sh(repo, "init", "-q", "-b", "main")
    sh(repo, "config", "user.name", "Test"); sh(repo, "config", "user.email", "t@example.com")
    Path(repo, "a.txt").write_text("one\n"); sh(repo, "add", "."); sh(repo, "commit", "-qm", "first commit")
    Path(repo, "c.txt").write_text("see\n"); sh(repo, "add", "."); sh(repo, "commit", "-qm", "second commit")
    Path(repo, "a.txt").write_text("one\nnew line\n")
    Path(repo, "b.txt").write_text("brand new\n")
    return repo


def start(repo=None, rows=24, cols=80):
    repo = repo or make_repo()
    t = Term([sys.executable, "-X", "utf8", APP, repo], rows=rows, cols=cols)
    t.wait_for("1 Files")
    return t, repo


def row_of(t, text):
    return next(i for i, l in enumerate(t.lines()) if text in l)


def test_first_screen_shows_files_branches_commits_and_a_diff():
    t, _ = start()
    try:
        t.wait_for("+new line")
        lines = t.lines()
        for title in ("1 Files", "2 Branches", "3 Commits", "Main"):
            assert title in "\n".join(lines), title
        assert lines[1][1:9] == " M a.txt" and lines[2][1:9] == "?? b.txt", lines[:4]
        assert "* main" in t.text() and "second commit" in t.text() and "first commit" in t.text()
        assert "space stage" in lines[-1]
        r = row_of(t, "+new line")
        assert t.screen.buffer[r][28].fg == GREEN, "added lines are green"
    finally:
        t.close()


def test_moving_changes_the_right_hand_side():
    t, _ = start()
    try:
        t.wait_for("+new line")
        t.send("j"); t.wait_for("+brand new")
        assert "+new line" not in t.text()
        t.send("k"); t.wait_for("+new line")
        t.send("3"); t.send("j"); t.wait_for("first commit")   # commits panel: git show of the older commit
        assert "a.txt" in t.text() and "+one" in t.text()
    finally:
        t.close()


def test_space_stages_and_unstages():
    t, repo = start()
    try:
        t.wait_for("+new line")
        t.send(" "); t.wait_for("staged a.txt")
        assert sh(repo, "diff", "--cached", "--name-only") == "a.txt"
        assert t.lines()[1][1:9] == "M  a.txt", t.lines()[1]
        t.send(" "); t.wait_for("unstaged a.txt")
        assert sh(repo, "diff", "--cached", "--name-only") == ""
    finally:
        t.close()


def test_commit_with_a_message_prompt():
    t, repo = start()
    try:
        t.wait_for("+new line")
        t.send("a"); t.wait_for("staged everything")
        t.send("c"); t.wait_for("Commit message")
        t.send("add the things"); t.wait_for("add the things")
        assert (t.screen.cursor.y, t.screen.cursor.x) == (12, 10 + 2 + len("add the things")), "the cursor sits after the typed text"
        t.send("\r"); t.wait_for("committed: add the things")
        assert sh(repo, "log", "-1", "--format=%s") == "add the things"
        assert sh(repo, "status", "--porcelain") == ""
        lines = t.lines()
        assert "add the things" in lines[16] or any("add the things" in l[:26] for l in lines), t.text()
    finally:
        t.close()


def test_errors_from_git_are_shown_and_escape_cancels():
    t, repo = start()
    try:
        t.wait_for("+new line")
        t.send("c"); t.wait_for("Commit message")
        t.send("x"); t.send("\x1b")
        assert "Commit message" not in t.text()
        sh(repo, "stash", "-u", "-q")
        t.send("R")
        t.send("c"); t.wait_for("Commit message"); t.send("y\r")
        t.wait_for("git: nothing to commit")
    finally:
        t.close()


def test_branches_panel():
    t, repo = start()
    try:
        t.wait_for("+new line")
        sh(repo, "stash", "-u", "-q")                          # a clean tree, so checkout cannot be blocked
        t.send("2"); t.send("n"); t.wait_for("New branch name")
        t.send("feature\r"); t.wait_for("created branch feature")
        assert sh(repo, "branch", "--show-current") == "feature"
        assert "* feature" in t.text()
        t.send("j\r"); t.wait_for("checked out main")
        assert sh(repo, "branch", "--show-current") == "main"
    finally:
        t.close()


def test_discard_asks_first():
    t, repo = start()
    try:
        t.wait_for("+new line")
        t.send("d"); t.wait_for("Discard changes to a.txt? (y/n)")
        t.send("n")
        assert "Discard" not in t.text() and Path(repo, "a.txt").read_text() == "one\nnew line\n"
        t.send("d"); t.send("y"); t.wait_for("discarded changes to a.txt")
        assert Path(repo, "a.txt").read_text() == "one\n"
        t.send("d"); t.wait_for("Discard changes to b.txt"); t.send("y")
        t.wait_for("deleted b.txt")
        assert not Path(repo, "b.txt").exists()
    finally:
        t.close()


def test_resize_and_long_diffs_scroll():
    repo = make_repo()
    Path(repo, "a.txt").write_text("".join(f"line {i}\n" for i in range(100)))
    t, _ = start(repo, rows=14, cols=60)
    try:
        t.wait_for("+line 0")
        assert "+line 99" not in t.text()
        t.send("\x1b[6~"); t.send("\x1b[6~")                   # PgDn twice
        assert "+line 20" in t.text() or "+line 19" in t.text(), t.text()
        t.resize(20, 90); t.wait_for("1 Files")
        assert "space stage" in t.lines()[-1]
    finally:
        t.close()


def test_quit_and_sigterm_restore_the_terminal():
    t, _ = start()
    try:
        assert not t.restored()
        t.send("q"); assert t.wait_exit() == 0
        assert t.restored()
    finally:
        t.close()
    t, _ = start()
    try:
        t.kill(signal.SIGTERM)
        assert t.wait_exit() == 128 + signal.SIGTERM
        assert t.restored(), "SIGTERM left the terminal in raw mode"
    finally:
        t.close()


def test_a_crash_restores_the_terminal_before_the_traceback():
    repo = make_repo()
    t = Term([sys.executable, "-X", "utf8", "-c",
              f"import sys; sys.path.insert(0, {str(Path(APP).parent)!r}); import tui\n"
              "with tui.Terminal() as t:\n    t.text(0, 0, 'about to crash'); t.flush(); raise RuntimeError('boom')"])
    try:
        assert t.wait_exit() == 1
        assert t.restored()
        raw = bytes(t.raw)
        assert raw.rindex(b"\x1b[?1049l") < raw.index(b"Traceback"), "the traceback must print on the normal screen"
    finally:
        t.close()
