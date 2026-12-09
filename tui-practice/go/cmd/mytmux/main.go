// mytmux: a terminal multiplexer in the spirit of tmux. Splits the screen into panes, each
// running its own program on its own pseudo-terminal.
//
//	mytmux [command args...]      default command: $SHELL
//	Ctrl-b %   split side by side      Ctrl-b "   split top and bottom
//	Ctrl-b o   next pane               Ctrl-b x   close this pane
//	Ctrl-b d   leave (closes all)      Ctrl-b Ctrl-b   send a real Ctrl-b to the program
package main

import (
	"fmt"
	"io"
	"os"
	"sync"
	"syscall"

	"mytmux/pty"
	"mytmux/tui"
)

type Pane struct {
	mu     sync.Mutex // the reader goroutine writes the screen while the main loop draws it
	vt     *VT
	master *os.File
	proc   *os.Process
}

type App struct {
	term   *tui.Terminal
	argv   []string
	root   *Node
	active *Node
	prefix bool
	dirty  chan struct{} // some pane printed something
	gone   chan *Pane    // some pane's program ended
}

func newPane(app *App, rows, cols int) (*Pane, error) {
	env := append(os.Environ(), "TERM=xterm-256color")
	master, cmd, err := pty.Start(app.argv, env, rows, cols)
	if err != nil {
		return nil, err
	}
	p := &Pane{vt: NewVT(rows, cols), master: master, proc: cmd.Process}
	go func() { // program output -> emulator
		buf := make([]byte, 4096)
		for {
			n, err := master.Read(buf)
			if n > 0 {
				p.mu.Lock()
				p.vt.Write(buf[:n])
				p.mu.Unlock()
				select {
				case app.dirty <- struct{}{}:
				default: // a redraw is already queued
				}
			}
			if err != nil { // EIO means the program closed its end
				break
			}
		}
		cmd.Wait()
		app.gone <- p
	}()
	return p, nil
}

func (a *App) forward(raw []byte) {
	if p := a.active.Pane; p != nil {
		_, _ = p.master.Write(raw)
	}
}

func (a *App) split(dir Dir) {
	fresh, err := newPane(a, 24, 80) // the real size is set by layout() right below
	if err != nil {
		return
	}
	a.active = a.active.Split(dir, fresh)
	a.layout()
}

func (a *App) layout() {
	a.root.Layout(Rect{0, 0, a.term.Cols(), a.term.Rows() - 1}) // the last row is the status bar
	for _, n := range a.root.Leaves() {
		p := n.Pane
		p.mu.Lock()
		if p.vt.rows != n.Rect.H || p.vt.cols != n.Rect.W {
			p.vt.Resize(max(n.Rect.H, 1), max(n.Rect.W, 1))
			_ = pty.SetSize(p.master, max(n.Rect.H, 1), max(n.Rect.W, 1))
		}
		p.mu.Unlock()
	}
}

func (a *App) drawNode(n *Node) {
	if n.leaf() {
		p := n.Pane
		p.mu.Lock()
		for r := 0; r < n.Rect.H; r++ {
			for c := 0; c < n.Rect.W; c++ {
				cell := p.vt.At(r, c)
				a.term.Put(n.Rect.Y+r, n.Rect.X+c, cell.Ch, cell.Style)
			}
		}
		if n == a.active {
			row, col := p.vt.Cursor()
			a.term.SetCursor(n.Rect.Y+row, n.Rect.X+col)
		}
		p.mu.Unlock()
		return
	}
	a.drawNode(n.A)
	a.drawNode(n.B)
	line := tui.Style{FG: 244, BG: -1}
	if n.Dir == Vertical {
		for r := 0; r < n.Rect.H; r++ {
			a.term.Put(n.Rect.Y+r, n.A.Rect.X+n.A.Rect.W, '│', line)
		}
	} else {
		for c := 0; c < n.Rect.W; c++ {
			a.term.Put(n.A.Rect.Y+n.A.Rect.H, n.Rect.X+c, '─', line)
		}
	}
}

func (a *App) draw() {
	a.term.Clear()
	a.drawNode(a.root)
	leaves := a.root.Leaves()
	idx := 0
	for i, n := range leaves {
		if n == a.active {
			idx = i + 1
		}
	}
	bar := fmt.Sprintf(" [mytmux] pane %d/%d   Ctrl-b: %% split | \" split | o next | x close | d quit", idx, len(leaves))
	if a.prefix {
		bar = " [mytmux] Ctrl-b ...  (press a command key)"
	}
	last := a.term.Rows() - 1
	for c := 0; c < a.term.Cols(); c++ {
		a.term.Put(last, c, ' ', tui.Style{FG: 0, BG: 2})
	}
	a.term.Text(last, 0, bar, tui.Style{FG: 0, BG: 2})
	a.term.Flush()
}

func (a *App) command(ev tui.Event) (quit bool) {
	switch {
	case ev.Code == tui.Char && ev.Rune == '%':
		a.split(Vertical)
	case ev.Code == tui.Char && ev.Rune == '"':
		a.split(Horizontal)
	case ev.Code == tui.Char && ev.Rune == 'o':
		leaves := a.root.Leaves()
		for i, n := range leaves {
			if n == a.active {
				a.active = leaves[(i+1)%len(leaves)]
				break
			}
		}
	case ev.Code == tui.Char && ev.Rune == 'x':
		a.closePane(a.active)
		return a.root == nil
	case ev.Code == tui.Char && ev.Rune == 'd':
		return true
	case ev.Code == tui.Ctrl && ev.Rune == 'b':
		a.forward([]byte{0x02}) // Ctrl-b twice sends one real Ctrl-b
	}
	return false
}

func (a *App) closePane(n *Node) {
	if n.Pane != nil {
		_ = n.Pane.master.Close() // the program gets SIGHUP when its terminal closes
	}
	next := n.Remove()
	if next == nil {
		a.root = nil
		return
	}
	if a.active == n || a.active == nil || a.active.Pane == nil {
		a.active = next
	}
	a.layout()
}

func (a *App) find(p *Pane) *Node {
	for _, n := range a.root.Leaves() {
		if n.Pane == p {
			return n
		}
	}
	return nil
}

func run(argv []string) (int, error) {
	term, err := tui.Open()
	if err != nil {
		return 1, err
	}
	defer term.Close() // runs on every way out of this function, including a panic
	app := &App{term: term, argv: argv, dirty: make(chan struct{}, 1), gone: make(chan *Pane, 16)}
	first, err := newPane(app, term.Rows()-1, term.Cols())
	if err != nil {
		return 1, err
	}
	app.root = &Node{Pane: first}
	app.active = app.root
	app.layout()
	defer func() { // however we leave, hang up on every program still running
		if app.root != nil {
			for _, n := range app.root.Leaves() {
				_ = n.Pane.master.Close()
				_ = n.Pane.proc.Signal(syscall.SIGHUP)
			}
		}
	}()

	for {
		app.draw()
		select {
		case ev := <-term.Events():
			switch {
			case ev.Code == tui.Quit:
				return 128 + int(ev.Signal), nil
			case ev.Code == tui.Resize:
				term.Fit()
				app.layout()
			case app.prefix:
				app.prefix = false
				if app.command(ev) {
					return 0, nil
				}
			case ev.Code == tui.Ctrl && ev.Rune == 'b':
				app.prefix = true
			default:
				app.forward(ev.Raw) // everything else goes to the program, byte for byte
			}
		case <-app.dirty:
		case p := <-app.gone: // a program ended: its pane goes away
			if n := app.find(p); n != nil {
				app.closePane(n)
				if app.root == nil {
					return 0, nil
				}
			}
		}
	}
}

func main() {
	argv := os.Args[1:]
	if len(argv) == 0 {
		sh := os.Getenv("SHELL")
		if sh == "" {
			sh = "/bin/sh"
		}
		argv = []string{sh}
	}
	code, err := run(argv)
	if err != nil && err != io.EOF {
		fmt.Fprintln(os.Stderr, "mytmux:", err)
	}
	os.Exit(code)
}
