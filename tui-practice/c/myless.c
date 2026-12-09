// myless: a pager in the spirit of less(1). Built on tui.c, nothing else.
//   myless FILE        or        some-command | myless
#define _GNU_SOURCE
#include "tui.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static char **lines;                  // the whole file, one string per line, tabs already expanded
static int nlines;
static const char *name = "(stdin)";
static int top, hscroll;              // first visible line, columns scrolled sideways
static char pattern[256], msg[80];

static void load(FILE *f) {
    char *buf = NULL; size_t cap = 0; ssize_t n;
    while ((n = getline(&buf, &cap, f)) >= 0) {
        while (n && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) buf[--n] = 0;
        char *e = malloc((size_t)n * 8 + 1);
        size_t o = 0; int col = 0;
        for (ssize_t i = 0; i < n; i++) {
            if (buf[i] == '\t') { do e[o++] = ' '; while (++col % 8); }
            else { e[o++] = buf[i]; col += (buf[i] & 0xc0) != 0x80; }
        }
        e[o] = 0;
        lines = realloc(lines, (size_t)(nlines + 1) * sizeof *lines);
        lines[nlines++] = e;
    }
    free(buf);
}

static int chars(const char *s, const char *end) {    // how many characters (not bytes) lie before end
    int n = 0;
    for (; s < end; s++) n += (*s & 0xc0) != 0x80;
    return n;
}

static const char *skip(const char *s, int n) {       // step over n characters
    while (*s && n > 0) { s++; while ((*s & 0xc0) == 0x80) s++; n--; }
    return s;
}

static int body(void) { return tui_rows() - 1; }
static int max_top(void) { int m = nlines - body(); return m < 0 ? 0 : m; }
static void scroll(int d) { top += d; if (top > max_top()) top = max_top(); if (top < 0) top = 0; }

static const char *prompt_text;                       // while typing a search, shown on the last row

static void draw(void) {
    int C = tui_cols(), R = tui_rows();
    tui_clear();
    for (int r = 0; r < body(); r++) {
        int i = top + r;
        if (i >= nlines) { tui_put(r, 0, '~', TUI_DEFAULT, TUI_DEFAULT, TUI_DIM); continue; }
        const char *line = lines[i];
        tui_text(r, 0, skip(line, hscroll), TUI_DEFAULT, TUI_DEFAULT, 0);
        if (*pattern)
            for (const char *p = strstr(line, pattern); p; p = strstr(p + 1, pattern)) {
                char tmp[256]; snprintf(tmp, sizeof tmp, "%s", p); tmp[strlen(pattern)] = 0;
                tui_text(r, chars(line, p) - hscroll, tmp, TUI_DEFAULT, TUI_DEFAULT, TUI_REVERSE);
            }
    }
    char bar[512];
    int last = top + body() < nlines ? top + body() : nlines;
    if (prompt_text) snprintf(bar, sizeof bar, "/%s", prompt_text);
    else if (*msg) snprintf(bar, sizeof bar, "%s", msg);
    else if (last >= nlines) snprintf(bar, sizeof bar, "%s  lines %d-%d/%d  (END)", name, nlines ? top + 1 : 0, last, nlines);
    else snprintf(bar, sizeof bar, "%s  lines %d-%d/%d  %d%%", name, top + 1, last, nlines, last * 100 / nlines);
    int n = tui_text(R - 1, 0, bar, TUI_DEFAULT, TUI_DEFAULT, prompt_text ? 0 : TUI_REVERSE);
    if (prompt_text) tui_put(R - 1, n, ' ', TUI_DEFAULT, TUI_DEFAULT, TUI_REVERSE);   // a block as the cursor
    else for (; n < C; n++) tui_put(R - 1, n, ' ', TUI_DEFAULT, TUI_DEFAULT, TUI_REVERSE);
}

static bool read_pattern(void) {                      // returns false when cancelled with Esc
    char buf[256] = ""; size_t len = 0;
    for (;;) {
        prompt_text = buf; draw(); tui_flush();
        Key k = tui_key(-1);
        if (k.code == K_ENTER) { prompt_text = NULL; if (len) strcpy(pattern, buf); return true; }
        if (k.code == K_ESC) { prompt_text = NULL; return false; }
        if (k.code == K_BACKSPACE && len) { do len--; while (len && (buf[len] & 0xc0) == 0x80); buf[len] = 0; }
        if (k.code == K_CHAR && len + 5 < sizeof buf) { len += (size_t)tui_utf8(k.ch, buf + len); buf[len] = 0; }
    }
}

static void search(int dir) {                         // dir is +1 or -1; no wrap-around, like less
    for (int i = top + dir; i >= 0 && i < nlines; i += dir)
        if (strstr(lines[i], pattern)) { top = i > max_top() ? max_top() : i; return; }
    snprintf(msg, sizeof msg, "Pattern not found: %.50s", pattern);
}

int main(int argc, char **argv) {
    FILE *f = stdin;
    if (argc > 1) { name = argv[1]; f = fopen(argv[1], "r"); if (!f) { perror(argv[1]); return 1; } }
    else if (isatty(0)) { fputs("usage: myless FILE   (or pipe text into it)\n", stderr); return 1; }
    load(f);
    tui_init();                                       // reads keys from /dev/tty, so a pipe on stdin is fine
    for (;;) {
        draw(); tui_flush();
        Key k = tui_key(-1);
        msg[0] = 0;
        int page = body() > 1 ? body() - 1 : 1, half = body() / 2 ? body() / 2 : 1;
        switch (k.code) {
        case K_ENTER: case K_DOWN: scroll(1); break;
        case K_UP: scroll(-1); break;
        case K_PGDN: scroll(page); break;
        case K_PGUP: scroll(-page); break;
        case K_HOME: top = 0; break;
        case K_END: top = max_top(); break;
        case K_RIGHT: hscroll += 8; break;
        case K_LEFT: hscroll = hscroll > 8 ? hscroll - 8 : 0; break;
        case K_CTRL: if (k.ch == 'c') return 0; break;
        case K_CHAR:
            switch (k.ch) {
            case 'q': return 0;
            case 'j': scroll(1); break;
            case 'k': scroll(-1); break;
            case ' ': case 'f': scroll(page); break;
            case 'b': scroll(-page); break;
            case 'd': scroll(half); break;
            case 'u': scroll(-half); break;
            case 'g': top = 0; break;
            case 'G': top = max_top(); break;
            case 'l': hscroll += 8; break;
            case 'h': hscroll = hscroll > 8 ? hscroll - 8 : 0; break;
            case '/': if (read_pattern()) search(1); break;
            case 'n': if (*pattern) search(1); break;
            case 'N': if (*pattern) search(-1); break;
            }
            break;
        default: break;                               // K_RESIZE and the rest: just redraw
        }
    }
}
