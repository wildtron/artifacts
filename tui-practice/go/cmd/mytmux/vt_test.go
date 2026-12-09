package main

import (
	"strings"
	"testing"

	"mytmux/tui"
)

func row(v *VT, r int) string {
	var b strings.Builder
	for c := 0; c < v.cols; c++ {
		b.WriteRune(v.At(r, c).Ch)
	}
	return strings.TrimRight(b.String(), " ")
}

func TestPrintAndNewline(t *testing.T) {
	v := NewVT(3, 10)
	v.Write([]byte("hi\r\nthere"))
	if row(v, 0) != "hi" || row(v, 1) != "there" {
		t.Fatalf("got %q %q", row(v, 0), row(v, 1))
	}
}

func TestScrollsAtTheBottomAndWraps(t *testing.T) {
	v := NewVT(2, 4)
	v.Write([]byte("abcdefg\r\nxy")) // wraps after 4, then scrolls
	if row(v, 0) != "efg" || row(v, 1) != "xy" {
		t.Fatalf("got %q %q", row(v, 0), row(v, 1))
	}
}

func TestCursorMovesAndErases(t *testing.T) {
	v := NewVT(3, 10)
	v.Write([]byte("hello world\x1b[1;6H\x1b[K")) // go to row 1, col 6, erase to end of line
	if row(v, 0) != "hello" {
		t.Fatalf("got %q", row(v, 0))
	}
	v.Write([]byte("\x1b[2J\x1b[H"))
	if row(v, 0) != "" {
		t.Fatalf("screen not cleared: %q", row(v, 0))
	}
}

func TestDeleteAndInsertCharsLikeReadline(t *testing.T) {
	v := NewVT(1, 10)
	v.Write([]byte("abcdef\x1b[3D\x1b[P")) // back 3, delete one: "abcef"
	if row(v, 0) != "abcef" {
		t.Fatalf("got %q", row(v, 0))
	}
	v.Write([]byte("\x1b[@X")) // insert a blank, then type X: "abcXef"
	if row(v, 0) != "abcXef" {
		t.Fatalf("got %q", row(v, 0))
	}
}

func TestColoursAndUnknownSequences(t *testing.T) {
	v := NewVT(1, 20)
	v.Write([]byte("\x1b]0;a title\x07\x1b[?2004h\x1b[31;1mred\x1b[0m!\x1b[38;5;200mp"))
	if row(v, 0) != "red!p" {
		t.Fatalf("title or mode sequences leaked onto the screen: %q", row(v, 0))
	}
	if c := v.At(0, 0); c.Style.FG != 1 || c.Style.Attr&tui.Bold == 0 {
		t.Fatalf("red bold lost: %+v", c)
	}
	if v.At(0, 3).Style != tui.Plain || v.At(0, 4).Style.FG != 200 {
		t.Fatalf("reset or 256 colour wrong: %+v %+v", v.At(0, 3), v.At(0, 4))
	}
}

func TestUTF8AcrossWrites(t *testing.T) {
	v := NewVT(1, 10)
	v.Write([]byte("\xe2\x9c")) // half of ✓
	v.Write([]byte("\x93 é"))
	if row(v, 0) != "✓ é" {
		t.Fatalf("got %q", row(v, 0))
	}
}

func TestResizeKeepsTheCursorRowVisible(t *testing.T) {
	v := NewVT(5, 10)
	v.Write([]byte("1\r\n2\r\n3\r\n4\r\n$ "))
	v.Resize(2, 10)
	if row(v, 1) != "$" || row(v, 0) != "4" {
		t.Fatalf("got %q %q", row(v, 0), row(v, 1))
	}
}
