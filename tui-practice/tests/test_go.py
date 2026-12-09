"""mytmux: the Go terminal multiplexer."""
import os, signal, subprocess, time
from pathlib import Path
from ptytest import Term

TMUX = str(Path(__file__).resolve().parent.parent / "build/go/mytmux")
PREFIX = "\x02"                       # Ctrl-b


def start(rows=24, cols=80):
    t = Term([TMUX, "bash", "--norc", "--noprofile"], rows=rows, cols=cols, env={"PS1": "$ "})
    t.wait_for("$")                           # the screen text drops trailing spaces, so not "$ "
    return t


def test_runs_a_shell_in_a_pane_with_a_status_bar():
    t = start()
    try:
        t.send("echo hello-from-the-pane\r")
        t.wait_for("\nhello-from-the-pane")
        assert "[mytmux] pane 1/1" in t.lines()[-1], t.lines()[-1]
        assert t.screen.buffer[23][1].bg != "default", "the status bar should be coloured"
    finally:
        t.close()


def test_pane_gets_the_size_it_draws():
    t = start()
    try:
        t.send("stty size\r"); t.wait_for("23 80")           # 24 rows minus the status bar
        t.resize(30, 100)
        t.send("stty size\r"); t.wait_for("29 100")
    finally:
        t.close()


def test_split_side_by_side_and_switch_panes():
    t = start()
    try:
        t.send(PREFIX + "%")
        t.wait_for("pane 2/2")
        lines = t.lines()
        assert all(l[39:40] == "│" for l in lines[:23]), "a divider should run down column 39"
        t.send("echo RIGHT\r"); t.wait_for("RIGHT")
        t.send("stty size\r"); t.wait_for("23 40")
        assert any(l[40:].startswith("RIGHT") for l in t.lines()), t.text()
        t.send(PREFIX + "o"); t.wait_for("pane 1/2")
        t.send("echo LEFT\r"); t.wait_for("LEFT")
        assert any(l.startswith("LEFT") for l in t.lines()), t.text()
        assert not any("LEFT" in l[40:] for l in t.lines()), "typing must go to the active pane only"
        assert t.screen.cursor.x < 39, "the cursor belongs to the active pane"
    finally:
        t.close()


def test_split_top_and_bottom():
    t = start()
    try:
        t.send(PREFIX + '"'); t.wait_for("pane 2/2")
        assert t.lines()[11] == "─" * 80, t.lines()[11]
        t.send("stty size\r"); t.wait_for("11 80")
        assert t.screen.cursor.y > 11
    finally:
        t.close()


def test_a_pane_closes_when_its_program_exits():
    t = start()
    try:
        t.send(PREFIX + "%"); t.wait_for("pane 2/2")
        t.send("exit\r"); t.wait_for("pane 1/1")
        assert "│" not in t.text(), "the divider should be gone"
        t.send("exit\r")
        assert t.wait_exit() == 0
        assert t.restored()
    finally:
        t.close()


def test_close_pane_command_and_nested_split():
    t = start()
    try:
        t.send(PREFIX + "%"); t.wait_for("pane 2/2")
        t.send(PREFIX + '"'); t.wait_for("pane 3/3")
        assert "│" in t.text() and "─" in t.text()
        t.send(PREFIX + "x"); t.wait_for("pane 2/2")
        t.send(PREFIX + "x"); t.wait_for("pane 1/1")
    finally:
        t.close()


def test_keys_are_forwarded_untouched():
    t = start()
    try:
        t.send("echo abc"); t.send("\x1b[D"); t.send("X"); t.send("\r")      # a left arrow is three bytes
        t.wait_for("abXc")
        t.send("echo héllo ✓\r"); t.wait_for("\nhéllo ✓")
        t.send(PREFIX + PREFIX)                                              # Ctrl-b Ctrl-b sends one Ctrl-b
        t.send("\x15echo done\r"); t.wait_for("\ndone")
    finally:
        t.close()


def test_colours_pass_through():
    t = start()
    try:
        t.send("printf '\\033[31mred\\033[0m plain\\n'\r")
        t.wait_for("red plain")
        row = next(i for i, l in enumerate(t.lines()) if l.startswith("red plain"))
        assert t.screen.buffer[row][0].fg != "default", "the r of 'red' should be coloured"
        assert t.screen.buffer[row][5].fg == "default", "the reset should have worked"
    finally:
        t.close()


def test_leaving_hangs_up_the_programs_and_restores_the_terminal():
    tag = f"zzsleep{os.getpid()}"
    t = Term([TMUX, "bash", "-c", f"exec -a {tag} sleep 1000"])
    try:
        time.sleep(0.5)
        assert subprocess.run(["pgrep", "-f", tag], capture_output=True).returncode == 0
        assert not t.restored()
        t.send(PREFIX + "d")
        assert t.wait_exit() == 0
        assert t.restored()
        for _ in range(20):
            if subprocess.run(["pgrep", "-f", tag], capture_output=True).returncode != 0:
                break
            time.sleep(0.1)
        else:
            raise AssertionError("the program was left running")
    finally:
        subprocess.run(["pkill", "-f", tag])
        t.close()


def test_sigterm_restores_the_terminal():
    t = start()
    try:
        t.kill(signal.SIGTERM)
        assert t.wait_exit() == 128 + signal.SIGTERM
        assert t.restored()
    finally:
        t.close()
