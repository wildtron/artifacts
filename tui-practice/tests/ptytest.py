"""A fake terminal for tests: run a program on a pty, type at it, read the screen.

The screen is kept by pyte (a terminal emulator), so a test sees what a person would see.
"""
import fcntl, os, select, signal, struct, subprocess, termios, time
import pyte


class Term:
    def __init__(self, argv, rows=24, cols=80, env=None, cwd=None):
        self.rows, self.cols = rows, cols
        self.master, slave = os.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.before = termios.tcgetattr(self.master)          # the terminal as we found it
        e = dict(os.environ, TERM="xterm-256color", LANG="C.UTF-8", **(env or {}))
        self.proc = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, env=e, cwd=cwd,
                                     start_new_session=True,
                                     preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(slave)
        self.screen = pyte.Screen(cols, rows)
        self.stream = pyte.ByteStream(self.screen)
        self.raw = bytearray()                                # everything the program wrote, in order

    def pump(self, t=0.05):
        """Read whatever the program printed and feed it to the screen."""
        while select.select([self.master], [], [], t)[0]:
            try:
                data = os.read(self.master, 65536)
            except OSError:
                return
            if not data:
                return
            self.raw += data
            self.stream.feed(data)
            t = 0.01

    def send(self, data):
        os.write(self.master, data.encode() if isinstance(data, str) else data)
        self.pump(0.15)

    def text(self):
        return "\n".join(line.rstrip() for line in self.screen.display)

    def lines(self):
        """The screen as exactly `rows` strings, so lines()[-1] is always the bottom row."""
        return [line.rstrip() for line in self.screen.display]

    def wait_for(self, needle, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            self.pump(0.05)
            if needle in self.text():
                return
        raise AssertionError(f"never saw {needle!r}; screen was:\n{self.text()}")

    def resize(self, rows, cols):
        self.rows, self.cols = rows, cols
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.screen.resize(rows, cols)      # the kernel sends SIGWINCH to the program for us
        self.pump(0.3)

    def kill(self, sig=signal.SIGTERM):
        os.kill(self.proc.pid, sig)

    def wait_exit(self, timeout=5):
        try:
            code = self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            raise AssertionError(f"still running; screen was:\n{self.text()}")
        self.pump(0.1)
        return code

    def restored(self):
        """True when the terminal modes are back to what they were before the program ran."""
        return termios.tcgetattr(self.master) == self.before

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        os.close(self.master)
