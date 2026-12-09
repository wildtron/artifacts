#define _GNU_SOURCE
#include "tui.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <unistd.h>

static int tty = -1;                      // /dev/tty, so stdin and stdout can be pipes
static struct termios saved;              // the terminal as we found it
static sigset_t orig_mask;                // signal mask with SIGWINCH unblocked
static int rows, cols;
static Cell *back, *front;                // what we want on screen, and what is there now
static volatile sig_atomic_t got_winch;
static bool active;

static void out(const char *s, size_t n) {
    while (n) {
        ssize_t w = write(tty, s, n);
        if (w < 0) { if (errno == EINTR) continue; return; }
        s += w; n -= (size_t)w;
    }
}
#define OUT(s) out(s, sizeof s - 1)

void tui_restore(void) {                  // only async-signal-safe calls: write and tcsetattr
    if (!active) return;
    active = false;
    OUT("\x1b[0m\x1b[?25h\x1b[?1049l");   // reset colours, show cursor, leave alternate screen
    tcsetattr(tty, TCSAFLUSH, &saved);
}

static void on_signal(int sig) {
    if (sig == SIGWINCH) { got_winch = 1; return; }
    tui_restore();
    _exit(128 + sig);
}

static void resize_buffers(void) {
    struct winsize w;
    if (ioctl(tty, TIOCGWINSZ, &w) < 0 || !w.ws_col) { w.ws_row = 24; w.ws_col = 80; }
    rows = w.ws_row; cols = w.ws_col;
    free(back); free(front);
    back = calloc((size_t)rows * cols, sizeof(Cell));
    front = calloc((size_t)rows * cols, sizeof(Cell));   // ch == 0 means "unknown": draw everything
    tui_clear();
    OUT("\x1b[2J");
}

void tui_init(void) {
    tty = open("/dev/tty", O_RDWR | O_CLOEXEC);
    if (tty < 0) { perror("/dev/tty"); exit(1); }
    tcgetattr(tty, &saved);
    struct termios raw = saved;
    cfmakeraw(&raw);                      // no echo, no line editing, no Ctrl-C signal, no output tweaks
    raw.c_cc[VMIN] = 1; raw.c_cc[VTIME] = 0;
    tcsetattr(tty, TCSAFLUSH, &raw);
    active = true;
    atexit(tui_restore);

    struct sigaction sa = { .sa_handler = on_signal };
    sigemptyset(&sa.sa_mask);
    static const int sigs[] = { SIGTERM, SIGHUP, SIGINT, SIGQUIT, SIGWINCH };
    for (size_t i = 0; i < sizeof sigs / sizeof *sigs; i++) sigaction(sigs[i], &sa, NULL);
    sigset_t block;                       // SIGWINCH stays blocked except inside ppoll, so it can't be lost
    sigemptyset(&block); sigaddset(&block, SIGWINCH);
    sigprocmask(SIG_BLOCK, &block, &orig_mask);

    OUT("\x1b[?1049h\x1b[?25l");
    resize_buffers();
}

int tui_rows(void) { return rows; }
int tui_cols(void) { return cols; }

void tui_clear(void) {
    for (int i = 0; i < rows * cols; i++) back[i] = (Cell){ ' ', TUI_DEFAULT, TUI_DEFAULT, 0 };
}

void tui_put(int row, int col, uint32_t ch, int fg, int bg, int attr) {
    if (row < 0 || row >= rows || col < 0 || col >= cols) return;
    back[row * cols + col] = (Cell){ ch, (int16_t)fg, (int16_t)bg, (uint8_t)attr };
}

int tui_utf8(uint32_t c, char o[4]) {
    if (c < 0x80)    { o[0] = (char)c; return 1; }
    if (c < 0x800)   { o[0] = (char)(0xc0 | c >> 6); o[1] = (char)(0x80 | (c & 0x3f)); return 2; }
    if (c < 0x10000) { o[0] = (char)(0xe0 | c >> 12); o[1] = (char)(0x80 | (c >> 6 & 0x3f)); o[2] = (char)(0x80 | (c & 0x3f)); return 3; }
    o[0] = (char)(0xf0 | c >> 18); o[1] = (char)(0x80 | (c >> 12 & 0x3f));
    o[2] = (char)(0x80 | (c >> 6 & 0x3f)); o[3] = (char)(0x80 | (c & 0x3f)); return 4;
}

int tui_text(int row, int col, const char *s, int fg, int bg, int attr) {
    int n = 0;
    while (*s) {
        unsigned char c = (unsigned char)*s++;
        uint32_t cp = c;
        int more = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc0 ? 1 : 0;
        if (more) cp = c & (0x3f >> more);
        while (more-- > 0 && (*s & 0xc0) == 0x80) cp = cp << 6 | ((unsigned char)*s++ & 0x3f);
        tui_put(row, col + n++, cp, fg, bg, attr);    // every code point takes one column (see the page)
    }
    return n;
}

static bool same(const Cell *a, const Cell *b) {      // field by field: struct padding is not zeroed
    return a->ch == b->ch && a->fg == b->fg && a->bg == b->bg && a->attr == b->attr;
}

void tui_flush(void) {
    char *buf = NULL; size_t len = 0, cap = 0;
    #define ADD(...) do { if (len + 64 > cap) buf = realloc(buf, cap = cap * 2 + 4096); \
                          len += (size_t)sprintf(buf + len, __VA_ARGS__); } while (0)
    int cr = -1, cc = -1;                              // where the terminal's cursor is
    Cell cur = { 0, -2, -2, 0xff };                    // the style the terminal is in ("unknown")
    for (int r = 0; r < rows; r++)
        for (int c = 0; c < cols; c++) {
            Cell *b = &back[r * cols + c], *f = &front[r * cols + c];
            if (same(b, f)) continue;
            if (cr != r || cc != c) ADD("\x1b[%d;%dH", r + 1, c + 1);
            if (cur.fg != b->fg || cur.bg != b->bg || cur.attr != b->attr) {
                ADD("\x1b[0");
                if (b->attr & TUI_BOLD) ADD(";1");
                if (b->attr & TUI_DIM) ADD(";2");
                if (b->attr & TUI_UNDERLINE) ADD(";4");
                if (b->attr & TUI_REVERSE) ADD(";7");
                if (b->fg >= 0) ADD(";38;5;%d", b->fg);
                if (b->bg >= 0) ADD(";48;5;%d", b->bg);
                ADD("m");
                cur = *b;
            }
            char u[4]; int n = tui_utf8(b->ch, u);
            memcpy(buf + len, u, (size_t)n); len += (size_t)n;
            *f = *b; cr = r; cc = c + 1;
        }
    if (len) out(buf, len);                            // one write for the whole frame
    free(buf);
}

// ---- input -------------------------------------------------------------------------------

static int rd(int ms) {                                // one byte, -1 on timeout, -2 on resize
    struct pollfd p = { tty, POLLIN, 0 };
    struct timespec ts = { ms / 1000, (ms % 1000) * 1000000L };
    for (;;) {
        if (got_winch) return -2;
        int r = ppoll(&p, 1, ms < 0 ? NULL : &ts, &orig_mask);   // unblocks SIGWINCH only while waiting
        if (r == 0) return -1;
        if (r > 0) {
            unsigned char c;
            ssize_t n = read(tty, &c, 1);
            if (n == 1) return c;
            if (n == 0) exit(0);                       // the terminal went away
        } else if (errno != EINTR) return -1;
    }
}

static Key escape(void) {
    int c = rd(25);                                    // a real Esc key is not followed by anything
    if (c != '[' && c != 'O') return (Key){ K_ESC, 0 };
    int param = 0, first = 0, semi = 0, f;
    while ((f = rd(25)) >= 0) {                        // read digits and ';' up to the final letter
        if (f >= '0' && f <= '9') { param = param * 10 + f - '0'; continue; }
        if (f == ';' && !semi) { first = param; semi = 1; param = 0; continue; }
        if (f == ';') { param = 0; continue; }
        break;
    }
    if (!semi) first = param;
    switch (f) {
    case 'A': return (Key){ K_UP, 0 };    case 'B': return (Key){ K_DOWN, 0 };
    case 'C': return (Key){ K_RIGHT, 0 }; case 'D': return (Key){ K_LEFT, 0 };
    case 'H': return (Key){ K_HOME, 0 };  case 'F': return (Key){ K_END, 0 };
    case '~': switch (first) {
        case 1: case 7: return (Key){ K_HOME, 0 };  case 4: case 8: return (Key){ K_END, 0 };
        case 3: return (Key){ K_DELETE, 0 };        case 5: return (Key){ K_PGUP, 0 };
        case 6: return (Key){ K_PGDN, 0 };
    }
    }
    return (Key){ K_NONE, 0 };
}

Key tui_key(int ms) {
    int c = rd(ms);
    if (c == -1) return (Key){ K_NONE, 0 };
    if (c == -2) { got_winch = 0; resize_buffers(); return (Key){ K_RESIZE, 0 }; }
    if (c == 0x1b) return escape();
    if (c == '\r' || c == '\n') return (Key){ K_ENTER, 0 };
    if (c == 0x7f || c == 8) return (Key){ K_BACKSPACE, 0 };
    if (c == '\t') return (Key){ K_TAB, 0 };
    if (c < 32) return (Key){ K_CTRL, (uint32_t)('a' + c - 1) };
    if (c < 0x80) return (Key){ K_CHAR, (uint32_t)c };
    int more = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : 1;      // a UTF-8 lead byte says how many bytes follow
    uint32_t cp = (uint32_t)c & (0x3f >> more);
    while (more--) { int b = rd(25); if (b < 0) return (Key){ K_CHAR, 0xfffd }; cp = cp << 6 | ((uint32_t)b & 0x3f); }
    return (Key){ K_CHAR, cp };
}
