package main

import (
	"unicode/utf8"

	"mytmux/tui"
)

// VT is a small terminal emulator: it takes the bytes a program prints and keeps the screen
// those bytes would make. It understands printing, \r \n \b \t, cursor movement, erasing,
// inserting and deleting, and colours. It ignores everything else (modes, titles, mouse).
type VT struct {
	rows, cols     int
	grid           [][]tui.Cell
	x, y           int
	style          tui.Style
	savedX, savedY int
	state          int
	params         []int
	have           bool // a digit has been seen for the current parameter
	utf            []byte
}

const (
	ground = iota
	esc
	csi
	osc
	oscEsc
	skip1 // the one byte after ESC ( or ESC ), which names a character set
)

func NewVT(rows, cols int) *VT {
	v := &VT{style: tui.Plain}
	v.Resize(rows, cols)
	return v
}

func (v *VT) blank() []tui.Cell {
	row := make([]tui.Cell, v.cols)
	for i := range row {
		row[i] = tui.Cell{Ch: ' ', Style: tui.Plain}
	}
	return row
}

// Resize keeps what fits. If the cursor would fall off the bottom, the top scrolls away instead.
func (v *VT) Resize(rows, cols int) {
	old := v.grid
	v.rows, v.cols = rows, cols
	if v.y >= rows {
		shift := v.y - rows + 1
		if shift <= len(old) {
			old = old[shift:]
		}
		v.y -= shift
	}
	v.grid = make([][]tui.Cell, rows)
	for r := range v.grid {
		v.grid[r] = v.blank()
		if r < len(old) {
			copy(v.grid[r], old[r])
		}
	}
	v.x = min(v.x, cols-1)
	v.y = min(v.y, rows-1)
}

func (v *VT) Cursor() (row, col int) { return v.y, v.x }
func (v *VT) At(r, c int) tui.Cell   { return v.grid[r][c] }

func (v *VT) Write(p []byte) {
	for _, b := range p {
		switch v.state {
		case ground:
			switch {
			case b == 0x1b:
				v.state = esc
			case b < 0x20:
				v.control(b)
			case b < 0x80:
				v.print(rune(b))
			default: // UTF-8: collect bytes until they make one character
				v.utf = append(v.utf, b)
				if utf8.FullRune(v.utf) {
					r, _ := utf8.DecodeRune(v.utf)
					v.print(r)
					v.utf = v.utf[:0]
				}
			}
		case esc:
			v.state = ground
			switch b {
			case '[':
				v.state, v.params, v.have = csi, []int{0}, false
			case ']':
				v.state = osc
			case '(', ')', '*', '+':
				v.state = skip1
			case '7':
				v.savedX, v.savedY = v.x, v.y
			case '8':
				v.x, v.y = v.savedX, v.savedY
			case 'M': // reverse index: up one line, scrolling down at the top
				if v.y == 0 {
					v.insertLines(0, 1)
				} else {
					v.y--
				}
			case 'D', 'E':
				v.linefeed()
			case 'c':
				*v = *NewVT(v.rows, v.cols)
			}
		case skip1:
			v.state = ground
		case osc: // window titles and the like: swallow until BEL or ESC \
			if b == 0x07 {
				v.state = ground
			} else if b == 0x1b {
				v.state = oscEsc
			}
		case oscEsc:
			v.state = ground
		case csi:
			switch {
			case b >= '0' && b <= '9':
				v.params[len(v.params)-1] = v.params[len(v.params)-1]*10 + int(b-'0')
				v.have = true
			case b == ';':
				v.params = append(v.params, 0)
			case b >= 0x20 && b <= 0x3f: // '?' and other markers: we ignore private modes anyway
			default:
				v.state = ground
				v.csi(b)
			}
		}
	}
}

func (v *VT) control(b byte) {
	switch b {
	case '\n', '\v', '\f':
		v.linefeed()
	case '\r':
		v.x = 0
	case '\b':
		v.x = max(v.x-1, 0)
	case '\t':
		v.x = min((v.x/8+1)*8, v.cols-1)
	}
}

func (v *VT) print(r rune) {
	if v.x >= v.cols { // wrap at the right edge
		v.x = 0
		v.linefeed()
	}
	v.grid[v.y][v.x] = tui.Cell{Ch: r, Style: v.style}
	v.x++
}

func (v *VT) linefeed() {
	if v.y == v.rows-1 {
		copy(v.grid, v.grid[1:])
		v.grid[v.rows-1] = v.blank()
	} else {
		v.y++
	}
}

func (v *VT) insertLines(at, n int) {
	for i := 0; i < n; i++ {
		copy(v.grid[at+1:], v.grid[at:v.rows-1])
		v.grid[at] = v.blank()
	}
}

func (v *VT) deleteLines(at, n int) {
	for i := 0; i < n; i++ {
		copy(v.grid[at:], v.grid[at+1:])
		v.grid[v.rows-1] = v.blank()
	}
}

func (v *VT) p(i, def int) int { // parameter i, or def when it was left out or zero
	if i < len(v.params) && v.params[i] > 0 {
		return v.params[i]
	}
	return def
}

func (v *VT) csi(final byte) {
	n := v.p(0, 1)
	switch final {
	case 'A':
		v.y = max(v.y-n, 0)
	case 'B':
		v.y = min(v.y+n, v.rows-1)
	case 'C':
		v.x = min(v.x+n, v.cols-1)
	case 'D':
		v.x = max(v.x-n, 0)
	case 'G':
		v.x = min(n-1, v.cols-1)
	case 'd':
		v.y = min(n-1, v.rows-1)
	case 'H', 'f':
		v.y, v.x = min(v.p(0, 1)-1, v.rows-1), min(v.p(1, 1)-1, v.cols-1)
	case 'J':
		switch v.p(0, 0) {
		case 0:
			v.erase(v.y, v.x, v.cols)
			for r := v.y + 1; r < v.rows; r++ {
				v.erase(r, 0, v.cols)
			}
		case 1:
			for r := 0; r < v.y; r++ {
				v.erase(r, 0, v.cols)
			}
			v.erase(v.y, 0, v.x+1)
		default:
			for r := 0; r < v.rows; r++ {
				v.erase(r, 0, v.cols)
			}
		}
	case 'K':
		switch v.p(0, 0) {
		case 0:
			v.erase(v.y, v.x, v.cols)
		case 1:
			v.erase(v.y, 0, v.x+1)
		default:
			v.erase(v.y, 0, v.cols)
		}
	case 'L':
		v.insertLines(v.y, n)
	case 'M':
		v.deleteLines(v.y, n)
	case '@': // insert blanks, pushing the rest of the line right
		row := v.grid[v.y]
		n = min(n, v.cols-v.x)
		copy(row[v.x+n:], row[v.x:])
		v.erase(v.y, v.x, v.x+n)
	case 'P': // delete characters, pulling the rest of the line left
		row := v.grid[v.y]
		n = min(n, v.cols-v.x)
		copy(row[v.x:], row[v.x+n:])
		v.erase(v.y, v.cols-n, v.cols)
	case 'X':
		v.erase(v.y, v.x, min(v.x+n, v.cols))
	case 's':
		v.savedX, v.savedY = v.x, v.y
	case 'u':
		v.x, v.y = v.savedX, v.savedY
	case 'm':
		v.sgr()
	}
}

func (v *VT) erase(row, from, to int) {
	for c := from; c < to && c < v.cols; c++ {
		v.grid[row][c] = tui.Cell{Ch: ' ', Style: tui.Plain}
	}
}

func (v *VT) sgr() {
	ps := v.params
	for i := 0; i < len(ps); i++ {
		n := ps[i]
		switch {
		case n == 0:
			v.style = tui.Plain
		case n == 1:
			v.style.Attr |= tui.Bold
		case n == 2:
			v.style.Attr |= tui.Dim
		case n == 4:
			v.style.Attr |= tui.Underline
		case n == 7:
			v.style.Attr |= tui.Reverse
		case n == 22:
			v.style.Attr &^= tui.Bold | tui.Dim
		case n == 24:
			v.style.Attr &^= tui.Underline
		case n == 27:
			v.style.Attr &^= tui.Reverse
		case n >= 30 && n <= 37:
			v.style.FG = int16(n - 30)
		case n >= 40 && n <= 47:
			v.style.BG = int16(n - 40)
		case n >= 90 && n <= 97:
			v.style.FG = int16(n - 90 + 8)
		case n >= 100 && n <= 107:
			v.style.BG = int16(n - 100 + 8)
		case n == 39:
			v.style.FG = -1
		case n == 49:
			v.style.BG = -1
		case n == 38 || n == 48:
			var c int16 = -1
			if i+2 < len(ps) && ps[i+1] == 5 { // 38;5;N
				c, i = int16(ps[i+2]), i+2
			} else if i+4 < len(ps) && ps[i+1] == 2 { // 38;2;R;G;B -> the nearest of the 6x6x6 cube
				c, i = int16(16+36*(ps[i+2]*5/255)+6*(ps[i+3]*5/255)+ps[i+4]*5/255), i+4
			}
			if n == 38 {
				v.style.FG = c
			} else {
				v.style.BG = c
			}
		}
	}
}
