//! A tiny terminal UI library, written from scratch. No crates: the handful of C functions
//! it needs are declared by hand, because Rust's standard library has no terminal modes.
use std::ffi::c_void;
use std::fmt::Write as _;
use std::fs::{File, OpenOptions};
use std::io::{self, Read, Write};
use std::mem::zeroed;
use std::os::fd::{AsRawFd, FromRawFd};
use std::sync::OnceLock;
use std::sync::atomic::{AtomicBool, AtomicI32, Ordering};
use std::time::Duration;

// ---- the C side --------------------------------------------------------------------------

/// glibc's `struct termios` (not the kernel's: it is bigger). Cross-check with a C program:
/// `printf("%zu", sizeof(struct termios))` prints 60 on x86-64 and aarch64 Linux with glibc.
#[repr(C)]
#[derive(Clone, Copy)]
struct Termios { iflag: u32, oflag: u32, cflag: u32, lflag: u32, line: u8, cc: [u8; 32], ispeed: u32, ospeed: u32 }
#[cfg(all(target_os = "linux", target_env = "gnu"))]
const _: () = assert!(size_of::<Termios>() == 60);

#[repr(C)]
struct Winsize { rows: u16, cols: u16, xpixel: u16, ypixel: u16 }
#[repr(C)]
struct PollFd { fd: i32, events: i16, revents: i16 }

const TCSAFLUSH: i32 = 2;
const TIOCGWINSZ: u64 = 0x5413;
const POLLIN: i16 = 1;
const VTIME: usize = 5;
const VMIN: usize = 6;
const SIGWINCH: u8 = 28;

unsafe extern "C" {
    fn tcgetattr(fd: i32, t: *mut Termios) -> i32;
    fn tcsetattr(fd: i32, actions: i32, t: *const Termios) -> i32;
    fn cfmakeraw(t: *mut Termios);
    fn ioctl(fd: i32, request: u64, ...) -> i32;
    fn poll(fds: *mut PollFd, n: u64, timeout_ms: i32) -> i32;
    fn pipe(fds: *mut i32) -> i32;
    fn write(fd: i32, buf: *const c_void, n: usize) -> isize;
    fn signal(sig: i32, handler: extern "C" fn(i32)) -> usize;
}

// ---- putting the terminal back -----------------------------------------------------------

struct Saved { tty: i32, termios: Termios }
static SAVED: OnceLock<Saved> = OnceLock::new();
static ACTIVE: AtomicBool = AtomicBool::new(false);
static WAKE_W: AtomicI32 = AtomicI32::new(-1);   // write end of the "something happened" pipe

/// Safe to call twice, from Drop or from the panic hook: only the first call does anything.
fn restore() {
    if !ACTIVE.swap(false, Ordering::SeqCst) { return; }
    if let Some(s) = SAVED.get() {
        let seq = b"\x1b[0 q\x1b[0m\x1b[?25h\x1b[?1049l";   // cursor shape, colours, cursor, main screen
        unsafe { write(s.tty, seq.as_ptr().cast(), seq.len()); tcsetattr(s.tty, TCSAFLUSH, &s.termios); }
    }
}

/// A signal handler may only do very little. Ours writes the signal number into a pipe;
/// the event loop reads the pipe, so a resize or SIGTERM can never be lost between two checks.
extern "C" fn on_signal(sig: i32) {
    let b = sig as u8;
    unsafe { write(WAKE_W.load(Ordering::Relaxed), (&raw const b).cast(), 1); }
}

// ---- the public side ---------------------------------------------------------------------

pub const BOLD: u8 = 1;
pub const DIM: u8 = 2;
pub const UNDERLINE: u8 = 4;
pub const REVERSE: u8 = 8;

#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Style { pub fg: i16, pub bg: i16, pub attr: u8 }   // colours 0-255, -1 is "the terminal's own"
impl Style {
    pub const PLAIN: Style = Style { fg: -1, bg: -1, attr: 0 };
    pub const REVERSE: Style = Style { fg: -1, bg: -1, attr: REVERSE };
    pub const DIM: Style = Style { fg: -1, bg: -1, attr: DIM };
}

#[derive(Clone, Copy, PartialEq)]
struct Cell { ch: char, style: Style }

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Key {
    None,                 // the wait timed out
    Char(char), Enter, Esc, Tab, Backspace, Delete,
    Up, Down, Left, Right, Home, End, PgUp, PgDn,
    Ctrl(char),           // Ctrl-C is Ctrl('c')
    Resize,
    Quit(i32),            // a signal asked us to stop: SIGTERM, SIGHUP, SIGINT, SIGQUIT
}

#[derive(Clone, Copy, PartialEq)]
pub enum Shape { Block, Bar }

enum Read1 { Byte(u8), Timeout, Wake(u8) }

pub struct Terminal {
    tty: File,
    wake: File,
    rows: usize,
    cols: usize,
    back: Vec<Cell>,
    front: Vec<Cell>,
    cursor: Option<(usize, usize)>,
    shape: Shape,
    shown_shape: Option<Shape>,
    stash: Option<u8>,    // a wake-up that arrived while we were reading an escape sequence
}

impl Terminal {
    pub fn new() -> io::Result<Terminal> {
        let tty = OpenOptions::new().read(true).write(true).open("/dev/tty")?;   // works even when stdin is a pipe
        let fd = tty.as_raw_fd();
        let mut saved: Termios = unsafe { zeroed() };
        if unsafe { tcgetattr(fd, &mut saved) } != 0 { return Err(io::Error::last_os_error()); }
        let _ = SAVED.set(Saved { tty: fd, termios: saved });
        let mut raw = saved;
        unsafe { cfmakeraw(&mut raw); }               // no echo, no line editing, no Ctrl-C signal
        raw.cc[VMIN] = 1;
        raw.cc[VTIME] = 0;
        if unsafe { tcsetattr(fd, TCSAFLUSH, &raw) } != 0 { return Err(io::Error::last_os_error()); }

        let mut p = [0i32; 2];
        if unsafe { pipe(p.as_mut_ptr()) } != 0 { return Err(io::Error::last_os_error()); }
        WAKE_W.store(p[1], Ordering::Relaxed);
        let wake = unsafe { File::from_raw_fd(p[0]) };
        for sig in [1, 2, 3, 15, SIGWINCH as i32] { unsafe { signal(sig, on_signal); } }

        ACTIVE.store(true, Ordering::SeqCst);
        // A panic prints its message. If we are still on the alternate screen the message vanishes
        // when we leave it, so the hook restores the terminal FIRST, then lets the normal hook print.
        let previous = std::panic::take_hook();
        std::panic::set_hook(Box::new(move |info| { restore(); previous(info); }));

        let mut t = Terminal { tty, wake, rows: 0, cols: 0, back: vec![], front: vec![], cursor: None,
                               shape: Shape::Block, shown_shape: None, stash: None };
        t.send("\x1b[?1049h\x1b[?25l");               // alternate screen, hide the cursor
        t.resize();
        Ok(t)
    }

    pub fn rows(&self) -> usize { self.rows }
    pub fn cols(&self) -> usize { self.cols }

    pub fn clear(&mut self) {
        self.back.fill(Cell { ch: ' ', style: Style::PLAIN });
        self.cursor = None;
    }

    pub fn put(&mut self, row: usize, col: usize, ch: char, style: Style) {
        if row < self.rows && col < self.cols { self.back[row * self.cols + col] = Cell { ch, style }; }
    }

    /// Draws text starting at (row, col); every char takes one column (see the page for the limit).
    pub fn text(&mut self, row: usize, col: usize, s: &str, style: Style) -> usize {
        let mut n = 0;
        for ch in s.chars() { self.put(row, col + n, ch, style); n += 1; }
        n
    }

    pub fn set_cursor(&mut self, pos: Option<(usize, usize)>, shape: Shape) { self.cursor = pos; self.shape = shape; }

    pub fn flush(&mut self) {
        let mut out = String::new();
        let (mut cr, mut cc) = (usize::MAX, usize::MAX);              // where the terminal's cursor is
        let mut cur = Style { fg: -2, bg: -2, attr: 0xff };           // the style it is in ("unknown")
        for r in 0..self.rows {
            for c in 0..self.cols {
                let i = r * self.cols + c;
                let b = self.back[i];
                if b == self.front[i] { continue; }
                if cr != r || cc != c { let _ = write!(out, "\x1b[{};{}H", r + 1, c + 1); }
                if cur != b.style {
                    out.push_str("\x1b[0");
                    for (bit, code) in [(BOLD, ";1"), (DIM, ";2"), (UNDERLINE, ";4"), (REVERSE, ";7")] {
                        if b.style.attr & bit != 0 { out.push_str(code); }
                    }
                    if b.style.fg >= 0 { let _ = write!(out, ";38;5;{}", b.style.fg); }
                    if b.style.bg >= 0 { let _ = write!(out, ";48;5;{}", b.style.bg); }
                    out.push('m');
                    cur = b.style;
                }
                out.push(b.ch);
                self.front[i] = b; cr = r; cc = c + 1;
            }
        }
        if self.shown_shape != Some(self.shape) {
            out.push_str(if self.shape == Shape::Bar { "\x1b[6 q" } else { "\x1b[2 q" });
            self.shown_shape = Some(self.shape);
        }
        match self.cursor {
            Some((r, c)) => { let _ = write!(out, "\x1b[{};{}H\x1b[?25h", r + 1, c + 1); }
            None => out.push_str("\x1b[?25l"),
        }
        self.send(&out);                                              // one write for the whole frame
    }

    /// Waits for a key. `None` waits forever; a timeout gives `Key::None`.
    pub fn key(&mut self, timeout: Option<Duration>) -> Key {
        if let Some(s) = self.stash.take() { return self.wake_key(s); }
        match self.read1(timeout.map_or(-1, |d| d.as_millis() as i32)) {
            Read1::Timeout => Key::None,
            Read1::Wake(s) => self.wake_key(s),
            Read1::Byte(b) => self.decode(b),
        }
    }

    // ---- inside --------------------------------------------------------------------------

    fn send(&mut self, s: &str) { let _ = self.tty.write_all(s.as_bytes()); let _ = self.tty.flush(); }

    fn resize(&mut self) {
        let mut w = Winsize { rows: 0, cols: 0, xpixel: 0, ypixel: 0 };
        let ok = unsafe { ioctl(self.tty.as_raw_fd(), TIOCGWINSZ, &mut w as *mut Winsize) } == 0 && w.cols > 0;
        let (r, c) = if ok { (w.rows as usize, w.cols as usize) } else { (24, 80) };
        self.rows = r; self.cols = c;
        self.back = vec![Cell { ch: ' ', style: Style::PLAIN }; r * c];
        self.front = vec![Cell { ch: '\0', style: Style::PLAIN }; r * c];   // '\0' never matches: draw everything
        self.shown_shape = None;
        self.send("\x1b[2J");
    }

    fn wake_key(&mut self, sig: u8) -> Key {
        if sig == SIGWINCH { self.resize(); Key::Resize } else { Key::Quit(sig as i32) }
    }

    fn read1(&mut self, ms: i32) -> Read1 {
        let mut fds = [PollFd { fd: self.tty.as_raw_fd(), events: POLLIN, revents: 0 },
                       PollFd { fd: self.wake.as_raw_fd(), events: POLLIN, revents: 0 }];
        loop {
            let r = unsafe { poll(fds.as_mut_ptr(), 2, ms) };
            if r == 0 { return Read1::Timeout; }
            if r < 0 { if io::Error::last_os_error().kind() == io::ErrorKind::Interrupted { continue; } return Read1::Timeout; }
            let mut b = [0u8; 1];
            if fds[1].revents & POLLIN != 0 && self.wake.read(&mut b).unwrap_or(0) == 1 { return Read1::Wake(b[0]); }
            if fds[0].revents != 0 {
                if fds[0].revents & POLLIN != 0 && self.tty.read(&mut b).unwrap_or(0) == 1 { return Read1::Byte(b[0]); }
                return Read1::Wake(1);                                // hang-up: the terminal went away
            }
        }
    }

    fn decode(&mut self, c: u8) -> Key {
        match c {
            0x1b => self.escape(),
            b'\r' | b'\n' => Key::Enter,
            0x7f | 8 => Key::Backspace,
            b'\t' => Key::Tab,
            0..=31 => Key::Ctrl((b'a' + c - 1) as char),
            32..=127 => Key::Char(c as char),
            _ => {                                                    // a UTF-8 lead byte says how many bytes follow
                let more = if c >= 0xf0 { 3 } else if c >= 0xe0 { 2 } else { 1 };
                let mut cp = (c as u32) & (0x3f >> more);
                for _ in 0..more {
                    match self.read1(25) {
                        Read1::Byte(b) => cp = cp << 6 | (b as u32 & 0x3f),
                        Read1::Wake(s) => { self.stash = Some(s); return Key::Char('\u{fffd}'); }
                        Read1::Timeout => return Key::Char('\u{fffd}'),
                    }
                }
                Key::Char(char::from_u32(cp).unwrap_or('\u{fffd}'))
            }
        }
    }

    fn escape(&mut self) -> Key {
        let next = |t: &mut Terminal| match t.read1(25) { Read1::Byte(b) => Some(b), Read1::Wake(s) => { t.stash = Some(s); None } Read1::Timeout => None };
        match next(self) { Some(b'[') | Some(b'O') => {} _ => return Key::Esc }   // a real Esc key is followed by nothing
        let (mut param, mut first, mut semi) = (0u32, 0u32, false);
        let fin = loop {
            match next(self) {
                Some(d @ b'0'..=b'9') => param = param * 10 + (d - b'0') as u32,
                Some(b';') => { if !semi { first = param; semi = true; } param = 0; }
                Some(f) => break f,
                None => return Key::None,
            }
        };
        if !semi { first = param; }
        match (fin, first) {
            (b'A', _) => Key::Up, (b'B', _) => Key::Down, (b'C', _) => Key::Right, (b'D', _) => Key::Left,
            (b'H', _) | (b'~', 1 | 7) => Key::Home, (b'F', _) | (b'~', 4 | 8) => Key::End,
            (b'~', 3) => Key::Delete, (b'~', 5) => Key::PgUp, (b'~', 6) => Key::PgDn,
            _ => Key::None,
        }
    }
}

impl Drop for Terminal {
    fn drop(&mut self) { restore(); }
}
