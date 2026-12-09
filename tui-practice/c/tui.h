// tui.h: a tiny terminal UI library, written from scratch on top of termios.
#pragma once
#include <stdint.h>

enum { TUI_BOLD = 1, TUI_DIM = 2, TUI_UNDERLINE = 4, TUI_REVERSE = 8 };
#define TUI_DEFAULT (-1)          // the terminal's own colour

typedef struct { uint32_t ch; int16_t fg, bg; uint8_t attr; } Cell;

typedef enum {
    K_NONE,                       // timed out: nothing was pressed
    K_CHAR, K_ENTER, K_ESC, K_TAB, K_BACKSPACE, K_DELETE,
    K_UP, K_DOWN, K_LEFT, K_RIGHT, K_HOME, K_END, K_PGUP, K_PGDN,
    K_CTRL,                       // ch is the letter: Ctrl-C gives 'c'
    K_RESIZE                      // the window changed size; buffers are already resized
} KeyCode;
typedef struct { KeyCode code; uint32_t ch; } Key;

void tui_init(void);              // raw mode, alternate screen, hidden cursor
void tui_restore(void);           // put everything back (also runs at exit and on signals)
int  tui_rows(void);
int  tui_cols(void);
void tui_clear(void);             // blank the back buffer
void tui_put(int row, int col, uint32_t ch, int fg, int bg, int attr);
int  tui_text(int row, int col, const char *utf8, int fg, int bg, int attr);  // returns columns used
void tui_flush(void);             // send only the cells that changed since the last flush
Key  tui_key(int timeout_ms);     // -1 waits forever
int  tui_utf8(uint32_t ch, char out[4]);   // encode one code point, returns bytes written
