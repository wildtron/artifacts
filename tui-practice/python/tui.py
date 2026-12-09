"""tui.py: a tiny terminal UI library, written from scratch on the standard library.

    with Terminal() as term:          # raw mode and alternate screen on, always put back on the way out
        term.text(0, 0, "hello")
        term.flush()
        key = term.key()              # Key("char", "q"), Key("up"), Key("resize"), ...

Python 3.15. Uses only termios, fcntl, select, signal and os.
"""
import fcntl
import os
import select
import signal
import struct
import termios
import time
from dataclasses import dataclass

BOLD, DIM, UNDERLINE, REVERSE = 1, 2, 4, 8


@dataclass(frozen=True, slots=True)
class Style:
    fg: int = -1          # colours are 0-255; -1 is the terminal's own colour
    bg: int = -1
    attr: int = 0


PLAIN = Style()
type Cell = tuple[str, Style]


@dataclass(frozen=True, slots=True)
class Key:
    code: str             # char, enter, esc, tab, backspace, delete, up, down, left, right, home, end,
    ch: str = ""          # pgup, pgdn, ctrl (ch is the letter), resize, quit (sig says which), none (timed out)
    sig: int = 0


_SIGNALS = (signal.SIGWINCH, signal.SIGTERM, signal.SIGHUP, signal.SIGINT, signal.SIGQUIT)
_CSI = {b"A": "up", b"B": "down", b"C": "right", b"D": "left", b"H": "home", b"F": "end"}
_TILDE = {1: "home", 7: "home", 4: "end", 8: "end", 3: "delete", 5: "pgup", 6: "pgdn"}


class Terminal:
    def __enter__(self):
        self.tty = os.open("/dev/tty", os.O_RDWR)           # works even when stdin is a pipe
        self.saved = termios.tcgetattr(self.tty)
        a = termios.tcgetattr(self.tty)                     # [iflag, oflag, cflag, lflag, ispeed, ospeed, cc]
        a[0] &= ~(termios.IGNBRK | termios.BRKINT | termios.PARMRK | termios.ISTRIP
                  | termios.INLCR | termios.IGNCR | termios.ICRNL | termios.IXON)
        a[1] &= ~termios.OPOST                              # raw mode, the way cfmakeraw does it
        a[2] = (a[2] & ~(termios.CSIZE | termios.PARENB)) | termios.CS8
        a[3] &= ~(termios.ECHO | termios.ECHONL | termios.ICANON | termios.ISIG | termios.IEXTEN)
        a[6][termios.VMIN], a[6][termios.VTIME] = 1, 0
        termios.tcsetattr(self.tty, termios.TCSAFLUSH, a)

        # A signal handler may run between any two lines. So the handler does nothing, and Python writes
        # the signal number into a pipe that we wait on together with the keyboard: nothing is lost.
        self._r, self._w = os.pipe()
        os.set_blocking(self._w, False)
        self._old_wakeup = signal.set_wakeup_fd(self._w, warn_on_full_buffer=False)
        self._old_handlers = {s: signal.signal(s, lambda *_: None) for s in _SIGNALS}

        self._buf = b""
        self._stalled = False                               # we waited for the rest of a sequence and it never came
        self._cursor = None
        self._write("\x1b[?1049h\x1b[?25l")                 # alternate screen, hide the cursor
        self._fit()
        return self

    def __exit__(self, *exc):                               # runs on return, on exceptions, on everything
        self._write("\x1b[0m\x1b[?25h\x1b[?1049l")
        termios.tcsetattr(self.tty, termios.TCSAFLUSH, self.saved)
        for s, h in self._old_handlers.items():
            signal.signal(s, h)
        signal.set_wakeup_fd(self._old_wakeup)
        os.close(self._r); os.close(self._w); os.close(self.tty)
        return False                                        # an exception goes on, and prints on a normal screen

    # ---- drawing ------------------------------------------------------------------------

    def _fit(self):
        rows, cols, *_ = struct.unpack("HHHH", fcntl.ioctl(self.tty, termios.TIOCGWINSZ, b"\0" * 8))
        self.rows, self.cols = (rows, cols) if cols else (24, 80)
        self._back: list[Cell] = [(" ", PLAIN)] * (self.rows * self.cols)
        self._front: list[Cell] = [("", PLAIN)] * (self.rows * self.cols)    # "" never matches: draw everything
        self._write("\x1b[2J")

    def _write(self, s: str):
        data = s.encode()
        while data:
            data = data[os.write(self.tty, data):]

    def clear(self):
        self._back = [(" ", PLAIN)] * (self.rows * self.cols)
        self._cursor = None

    def put(self, row: int, col: int, ch: str, style: Style = PLAIN):
        if 0 <= row < self.rows and 0 <= col < self.cols:
            self._back[row * self.cols + col] = (ch, style)

    def text(self, row: int, col: int, s: str, style: Style = PLAIN, width: int | None = None) -> int:
        """Draw s, cut off after `width` columns. Every character takes one column (see the page for the limit)."""
        s = s if width is None else s[:width]
        for i, ch in enumerate(s):
            self.put(row, col + i, ch, style)
        return len(s)

    def box(self, row: int, col: int, h: int, w: int, title: str = "", style: Style = PLAIN):
        for c in range(col + 1, col + w - 1):
            self.put(row, c, "─", style); self.put(row + h - 1, c, "─", style)
        for r in range(row + 1, row + h - 1):
            self.put(r, col, "│", style); self.put(r, col + w - 1, "│", style)
        for (r, c, ch) in ((row, col, "┌"), (row, col + w - 1, "┐"), (row + h - 1, col, "└"), (row + h - 1, col + w - 1, "┘")):
            self.put(r, c, ch, style)
        if title:
            self.text(row, col + 2, f" {title} ", Style(style.fg, style.bg, style.attr | BOLD), w - 4)

    def set_cursor(self, row: int, col: int):
        self._cursor = (row, col)

    def flush(self):
        out, cr, cc, cur = [], -1, -1, Style(-2, -2, 255)    # cursor position, and style the terminal is in ("unknown")
        for i, cell in enumerate(self._back):
            if cell == self._front[i]:
                continue
            r, c = divmod(i, self.cols)
            if (cr, cc) != (r, c):
                out.append(f"\x1b[{r + 1};{c + 1}H")
            ch, st = cell
            if st != cur:
                codes = [code for bit, code in ((BOLD, "1"), (DIM, "2"), (UNDERLINE, "4"), (REVERSE, "7")) if st.attr & bit]
                if st.fg >= 0: codes.append(f"38;5;{st.fg}")
                if st.bg >= 0: codes.append(f"48;5;{st.bg}")
                out.append("\x1b[0" + "".join(";" + c for c in codes) + "m")
                cur = st
            out.append(ch)
            self._front[i] = cell
            cr, cc = r, c + 1
        out.append("\x1b[%d;%dH\x1b[?25h" % (self._cursor[0] + 1, self._cursor[1] + 1) if self._cursor else "\x1b[?25l")
        self._write("".join(out))                           # one write for the whole frame

    # ---- input --------------------------------------------------------------------------

    def key(self, timeout: float | None = None) -> Key:
        """Wait for a key. A timeout gives Key("none")."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            parsed = self._parse()
            if parsed:
                self._stalled = False
                return parsed
            if self._buf:
                wait = 0.025                                # a real Esc key is followed by nothing: don't wait long
            else:
                wait = None if deadline is None else max(0.0, deadline - time.monotonic())
            ready, _, _ = select.select([self.tty, self._r], [], [], wait)
            if not ready:
                if self._buf:
                    self._stalled = True
                    continue
                return Key("none")
            if self._r in ready:
                sig = os.read(self._r, 1)[0]
                if sig == signal.SIGWINCH:
                    self._fit()
                    return Key("resize")
                return Key("quit", sig=sig)
            data = os.read(self.tty, 4096)
            if not data:
                return Key("quit", sig=signal.SIGHUP)       # the terminal went away
            self._buf += data

    def _take(self, n: int) -> bytes:
        taken, self._buf = self._buf[:n], self._buf[n:]
        return taken

    def _parse(self) -> Key | None:
        b = self._buf
        if not b:
            return None
        c = b[0]
        if c == 0x1b:
            if len(b) == 1:
                if not self._stalled:
                    return None                             # maybe the start of a longer sequence: wait a moment
                self._take(1)
                return Key("esc")
            if b[1] not in b"[O":
                self._take(1)                               # Alt+key: report Esc, the key comes next
                return Key("esc")
            i = 2
            while i < len(b) and (0x30 <= b[i] <= 0x3f):    # parameters: digits and ';'
                i += 1
            if i == len(b):
                if self._stalled:
                    self._take(i); return Key("none")
                return None
            params, final = b[2:i].split(b";"), b[i:i + 1]
            self._take(i + 1)
            if final == b"~":
                return Key(_TILDE.get(int(params[0] or 0), "none"))
            return Key(_CSI.get(final, "none"))
        self._take(1)
        match c:
            case 13 | 10: return Key("enter")
            case 127 | 8: return Key("backspace")
            case 9: return Key("tab")
            case _ if c < 32: return Key("ctrl", chr(c + 96))
            case _ if c < 128: return Key("char", chr(c))
        n = 3 if c >= 0xf0 else 2 if c >= 0xe0 else 1       # a UTF-8 lead byte says how many bytes follow
        if len(self._buf) < n:
            if not self._stalled:
                self._buf = bytes([c]) + self._buf          # not all here yet: put it back and wait
                return None
            self._take(n)
            return Key("char", "�")
        return Key("char", (bytes([c]) + self._take(n)).decode(errors="replace"))
