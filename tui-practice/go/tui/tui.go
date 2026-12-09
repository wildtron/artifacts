// Package tui is a tiny terminal UI library written from scratch on top of termios, via the
// syscall package. Keys, resizes and signals all arrive as events on one channel.
package tui

import (
	"fmt"
	"os"
	"os/signal"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"
	"unsafe"
)

const (
	Bold uint8 = 1 << iota
	Dim
	Underline
	Reverse
)

// Style: colours are 0-255, -1 means the terminal's own colour.
type Style struct {
	FG, BG int16
	Attr   uint8
}

var Plain = Style{FG: -1, BG: -1}

type Cell struct {
	Ch    rune
	Style Style
}

type Code int

const (
	None Code = iota
	Char
	Enter
	Esc
	Tab
	Backspace
	Delete
	Up
	Down
	Left
	Right
	Home
	End
	PgUp
	PgDn
	Ctrl   // Rune is the letter: Ctrl-B is Ctrl, 'b'
	Resize // call Fit before you draw again
	Quit   // a signal asked us to stop; Signal says which
)

type Event struct {
	Code   Code
	Rune   rune
	Raw    []byte // the exact bytes the terminal sent: a multiplexer forwards these untouched
	Signal syscall.Signal
}

type Terminal struct {
	tty        *os.File
	saved      syscall.Termios
	rows, cols int
	back       []Cell
	front      []Cell
	curRow     int
	curCol     int
	curShown   bool
	events     chan Event
	sigs       chan os.Signal
	once       sync.Once
}

// The syscall package has no name for "set the terminal modes, after letting output drain and
// discarding pending input" (the C library calls it TCSAFLUSH). On Linux it is ioctl number 0x5404.
const tcsetsf = 0x5404

func ioctl(fd uintptr, req uintptr, arg unsafe.Pointer) error {
	if _, _, e := syscall.Syscall(syscall.SYS_IOCTL, fd, req, uintptr(arg)); e != 0 {
		return e
	}
	return nil
}

func (t *Terminal) ioctl(req uintptr, arg unsafe.Pointer) error {
	rc, err := t.tty.SyscallConn()
	if err != nil {
		return err
	}
	var e error
	if err := rc.Control(func(fd uintptr) { e = ioctl(fd, req, arg) }); err != nil {
		return err
	}
	return e
}

// Open puts the terminal in raw mode on the alternate screen. Always `defer t.Close()`.
func Open() (*Terminal, error) {
	tty, err := os.OpenFile("/dev/tty", os.O_RDWR, 0) // works even when stdin is a pipe
	if err != nil {
		return nil, err
	}
	t := &Terminal{tty: tty, events: make(chan Event, 64), sigs: make(chan os.Signal, 8)}
	if err := t.ioctl(syscall.TCGETS, unsafe.Pointer(&t.saved)); err != nil {
		return nil, fmt.Errorf("not a terminal: %w", err)
	}
	raw := t.saved // what cfmakeraw does: no echo, no line editing, no signals from keys, no output tweaks
	raw.Iflag &^= syscall.IGNBRK | syscall.BRKINT | syscall.PARMRK | syscall.ISTRIP | syscall.INLCR | syscall.IGNCR | syscall.ICRNL | syscall.IXON
	raw.Oflag &^= syscall.OPOST
	raw.Lflag &^= syscall.ECHO | syscall.ECHONL | syscall.ICANON | syscall.ISIG | syscall.IEXTEN
	raw.Cflag &^= syscall.CSIZE | syscall.PARENB
	raw.Cflag |= syscall.CS8
	raw.Cc[syscall.VMIN], raw.Cc[syscall.VTIME] = 1, 0
	if err := t.ioctl(tcsetsf, unsafe.Pointer(&raw)); err != nil {
		return nil, err
	}
	t.write("\x1b[?1049h\x1b[?25l")
	t.Fit()

	signal.Notify(t.sigs, syscall.SIGWINCH, syscall.SIGTERM, syscall.SIGHUP, syscall.SIGINT, syscall.SIGQUIT)
	go func() {
		for s := range t.sigs {
			if s == syscall.SIGWINCH {
				t.events <- Event{Code: Resize}
			} else {
				t.events <- Event{Code: Quit, Signal: s.(syscall.Signal)}
			}
		}
	}()
	bytes := make(chan byte, 256)
	go func() { // one goroutine only reads bytes...
		buf := make([]byte, 256)
		for {
			n, err := t.tty.Read(buf)
			for _, b := range buf[:n] {
				bytes <- b
			}
			if err != nil {
				close(bytes)
				return
			}
		}
	}()
	go t.decode(&reader{ch: bytes}) // ...another turns them into events
	return t, nil
}

// Close gives the terminal back. It is safe to call more than once.
func (t *Terminal) Close() {
	t.once.Do(func() {
		signal.Stop(t.sigs)
		t.write("\x1b[0m\x1b[?25h\x1b[?1049l")
		_ = t.ioctl(tcsetsf, unsafe.Pointer(&t.saved))
		t.tty.Close()
	})
}

func (t *Terminal) Events() <-chan Event { return t.events }
func (t *Terminal) Rows() int            { return t.rows }
func (t *Terminal) Cols() int            { return t.cols }

func (t *Terminal) write(s string) { _, _ = t.tty.WriteString(s) }

// Fit re-reads the window size. Call it when you get a Resize event.
func (t *Terminal) Fit() {
	var ws [4]uint16
	rows, cols := 24, 80
	if t.ioctl(syscall.TIOCGWINSZ, unsafe.Pointer(&ws)) == nil && ws[1] > 0 {
		rows, cols = int(ws[0]), int(ws[1])
	}
	t.rows, t.cols = rows, cols
	t.back = make([]Cell, rows*cols)
	t.front = make([]Cell, rows*cols) // Ch == 0 never matches a blank: the next flush draws everything
	t.Clear()
	t.write("\x1b[2J")
}

func (t *Terminal) Clear() {
	for i := range t.back {
		t.back[i] = Cell{Ch: ' ', Style: Plain}
	}
	t.curShown = false
}

func (t *Terminal) Put(row, col int, ch rune, s Style) {
	if row >= 0 && row < t.rows && col >= 0 && col < t.cols {
		t.back[row*t.cols+col] = Cell{ch, s}
	}
}

// Text draws s from (row, col) and returns the columns used. Every rune takes one column.
func (t *Terminal) Text(row, col int, s string, st Style) int {
	n := 0
	for _, r := range s {
		t.Put(row, col+n, r, st)
		n++
	}
	return n
}

func (t *Terminal) SetCursor(row, col int) { t.curRow, t.curCol, t.curShown = row, col, true }

// Flush sends only the cells that changed since the last flush, in one write.
func (t *Terminal) Flush() {
	var out strings.Builder
	cr, cc := -1, -1                        // where the terminal's cursor is
	cur := Style{FG: -2, BG: -2, Attr: 255} // the style it is in ("unknown")
	for r := 0; r < t.rows; r++ {
		for c := 0; c < t.cols; c++ {
			i := r*t.cols + c
			b := t.back[i]
			if b == t.front[i] {
				continue
			}
			if cr != r || cc != c {
				fmt.Fprintf(&out, "\x1b[%d;%dH", r+1, c+1)
			}
			if cur != b.Style {
				out.WriteString("\x1b[0")
				for bit, code := range [4]string{";1", ";2", ";4", ";7"} {
					if b.Style.Attr&(1<<bit) != 0 {
						out.WriteString(code)
					}
				}
				if b.Style.FG >= 0 {
					fmt.Fprintf(&out, ";38;5;%d", b.Style.FG)
				}
				if b.Style.BG >= 0 {
					fmt.Fprintf(&out, ";48;5;%d", b.Style.BG)
				}
				out.WriteByte('m')
				cur = b.Style
			}
			out.WriteRune(b.Ch)
			t.front[i] = b
			cr, cc = r, c+1
		}
	}
	if t.curShown {
		fmt.Fprintf(&out, "\x1b[%d;%dH\x1b[?25h", t.curRow+1, t.curCol+1)
	} else {
		out.WriteString("\x1b[?25l")
	}
	t.write(out.String())
}

// ---- input ---------------------------------------------------------------------------

type reader struct {
	ch   chan byte
	back []byte
}

// next gives one byte, or ok == false if none arrives within d (or the terminal closed).
func (r *reader) next(d time.Duration) (b byte, ok bool) {
	if n := len(r.back); n > 0 {
		b, r.back = r.back[n-1], r.back[:n-1]
		return b, true
	}
	if d < 0 {
		b, ok = <-r.ch
		return
	}
	select {
	case b, ok = <-r.ch:
		return
	case <-time.After(d):
		return 0, false
	}
}

func (r *reader) unread(b byte) { r.back = append(r.back, b) }

func (t *Terminal) decode(r *reader) {
	for {
		b, ok := r.next(-1)
		if !ok {
			return
		}
		t.events <- decodeOne(r, b)
	}
}

func decodeOne(r *reader, b byte) Event {
	raw := []byte{b}
	switch {
	case b == 0x1b:
		return escape(r)
	case b == '\r' || b == '\n':
		return Event{Code: Enter, Raw: raw}
	case b == 0x7f || b == 8:
		return Event{Code: Backspace, Raw: raw}
	case b == '\t':
		return Event{Code: Tab, Raw: raw}
	case b < 32:
		return Event{Code: Ctrl, Rune: rune('a' + b - 1), Raw: raw}
	case b < 0x80:
		return Event{Code: Char, Rune: rune(b), Raw: raw}
	}
	for !utf8.FullRune(raw) { // a UTF-8 lead byte says how many bytes follow
		c, ok := r.next(25 * time.Millisecond)
		if !ok {
			break
		}
		raw = append(raw, c)
	}
	ru, _ := utf8.DecodeRune(raw)
	return Event{Code: Char, Rune: ru, Raw: raw}
}

func escape(r *reader) Event {
	raw := []byte{0x1b}
	c, ok := r.next(25 * time.Millisecond) // a real Esc key is followed by nothing
	if !ok {
		return Event{Code: Esc, Raw: raw}
	}
	if c != '[' && c != 'O' {
		r.unread(c) // Alt+key: report Esc now, and the key as the next event
		return Event{Code: Esc, Raw: raw}
	}
	raw = append(raw, c)
	param, first, semi := 0, 0, false
	for {
		f, ok := r.next(25 * time.Millisecond)
		if !ok {
			return Event{Code: None, Raw: raw}
		}
		raw = append(raw, f)
		switch {
		case f >= '0' && f <= '9':
			param = param*10 + int(f-'0')
		case f == ';':
			if !semi {
				first, semi = param, true
			}
			param = 0
		default:
			if !semi {
				first = param
			}
			code := None
			switch f {
			case 'A':
				code = Up
			case 'B':
				code = Down
			case 'C':
				code = Right
			case 'D':
				code = Left
			case 'H':
				code = Home
			case 'F':
				code = End
			case '~':
				code = map[int]Code{1: Home, 7: Home, 4: End, 8: End, 3: Delete, 5: PgUp, 6: PgDn}[first]
			}
			return Event{Code: code, Raw: raw}
		}
	}
}
