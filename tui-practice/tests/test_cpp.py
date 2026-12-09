"""mytop: the C++ process monitor."""
import os, signal, subprocess, time
from pathlib import Path
from ptytest import Term

BURN, VICTIM, KEEP = (f"zz{n}{os.getpid()}" for n in ("burn", "victim", "keep"))
TOP = str(Path(__file__).resolve().parent.parent / "build/cpp/mytop")


def start(rows=30, cols=100):
    return Term([TOP, "-d", "300"], rows=rows, cols=cols)


def table(t):
    """The process rows as lists of columns: pid user state cpu mem res time command."""
    lines = t.text().splitlines()
    head = next(i for i, l in enumerate(lines) if l.lstrip().startswith("PID"))
    return [l.split() for l in lines[head + 1:-1] if l.strip()]


def test_screen_layout():
    t = start()
    try:
        t.wait_for("Tasks:")
        text = t.text()
        for needle in ("Mem[", "Swp[", "Load average:", "Uptime:", "COMMAND", "q Quit", "  0["):
            assert needle in text, f"{needle!r} missing:\n{text}"
        assert len(table(t)) > 5
    finally:
        t.close()


def test_sorting():
    t = start()
    try:
        t.wait_for("Tasks:")
        t.send("M"); t.wait_for("MEM%▽")
        t.send("\x1b[H")                       # Home: the selection follows its process, so go back to the top
        mem = [float(r[4]) for r in table(t)[:8]]
        assert mem == sorted(mem, reverse=True) and mem[0] > 0, mem
        t.send("N"); t.wait_for("PID▽")
        t.send("\x1b[H")
        pids = [int(r[0]) for r in table(t)[:8]]
        assert pids == sorted(pids) and pids[0] == 1, pids
    finally:
        t.close()


def test_cpu_percent_uses_two_samples():
    burner = subprocess.Popen(["bash", "-c", f"exec -a {BURN} bash -c 'while :; do :; done'"])
    time.sleep(2.5)                              # by now it has used about 250 ticks in total, not 100% worth
    t = start()
    try:
        t.wait_for("Tasks:")
        t.send(f"/{BURN}\r")
        end, seen = time.time() + 8, 0.0
        while time.time() < end and not 50 <= seen <= 150:      # one busy loop is about 100%, never 300
            t.pump(0.2)
            rows = [r for r in table(t) if BURN in " ".join(r)]
            seen = float(rows[0][3]) if rows else 0.0
        assert 50 <= seen <= 150, f"a busy loop should show about 100% CPU, saw {seen}\n{t.text()}"
    finally:
        t.close(); burner.kill(); burner.wait()


def test_filter_and_kill():
    victim = subprocess.Popen(["bash", "-c", f"exec -a {VICTIM} sleep 1000"])
    t = start()
    try:
        t.wait_for("Tasks:")
        t.send(f"/{VICTIM}\r")
        t.wait_for(f"{VICTIM} 1000")
        assert len(table(t)) == 1, t.text()
        t.send("k"); t.wait_for(f"Send SIGTERM to {victim.pid}? (y/n)")
        t.send("y"); t.wait_for(f"Sent SIGTERM to {victim.pid}")
        assert victim.wait(5) == -signal.SIGTERM
    finally:
        t.close()
        if victim.poll() is None:
            victim.kill(); victim.wait()


def test_kill_can_be_cancelled():
    victim = subprocess.Popen(["bash", "-c", f"exec -a {KEEP} sleep 1000"])
    t = start()
    try:
        t.wait_for("Tasks:")
        t.send(f"/{KEEP}\r"); t.wait_for(f"{KEEP} 1000")
        t.send("k"); t.wait_for("(y/n)")
        t.send("n"); t.wait_for("q Quit")
        time.sleep(0.2)
        assert victim.poll() is None, "answering n must not kill the process"
    finally:
        t.close(); victim.kill(); victim.wait()


def test_resize_keeps_footer_on_last_row():
    t = start()
    try:
        t.wait_for("Tasks:")
        t.resize(14, 70)
        t.wait_for("q Quit")
        assert t.text().splitlines()[13].startswith("q Quit"), t.text()
    finally:
        t.close()


def test_quit_and_sigterm_restore_the_terminal():
    for how in ("q", "term"):
        t = start()
        try:
            t.wait_for("Tasks:")
            assert not t.restored()
            if how == "q":
                t.send("q"); assert t.wait_exit() == 0
            else:
                t.kill(signal.SIGTERM); assert t.wait_exit() == 128 + signal.SIGTERM
            assert t.restored(), f"terminal modes not restored after {how}"
        finally:
            t.close()
