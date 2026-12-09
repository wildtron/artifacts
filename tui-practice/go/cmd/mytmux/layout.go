package main

// The screen is a tree. A leaf is a pane. A split node holds two children side by side
// (Vertical, the divider is a vertical line) or one above the other (Horizontal).

type Dir int

const (
	Vertical Dir = iota
	Horizontal
)

type Rect struct{ X, Y, W, H int }

type Node struct {
	Pane   *Pane
	Dir    Dir
	A, B   *Node
	Parent *Node
	Rect   Rect
}

func (n *Node) leaf() bool { return n.Pane != nil }

// Leaves returns the panes in screen order: left to right, top to bottom.
func (n *Node) Leaves() []*Node {
	if n.leaf() {
		return []*Node{n}
	}
	return append(n.A.Leaves(), n.B.Leaves()...)
}

// Split replaces a leaf by a split holding the old pane and a new one; it returns the new leaf.
func (n *Node) Split(dir Dir, pane *Pane) *Node {
	old := &Node{Pane: n.Pane}
	fresh := &Node{Pane: pane}
	*n = Node{Dir: dir, A: old, B: fresh, Parent: n.Parent, Rect: n.Rect}
	old.Parent, fresh.Parent = n, n
	return fresh
}

// Remove takes a leaf out; its sibling grows to fill the space. It returns the node to focus
// next, or nil if that was the last pane.
func (n *Node) Remove() *Node {
	p := n.Parent
	if p == nil {
		return nil
	}
	sib := p.A
	if sib == n {
		sib = p.B
	}
	rect, parent := p.Rect, p.Parent
	*p = *sib
	p.Parent, p.Rect = parent, rect
	if !p.leaf() {
		p.A.Parent, p.B.Parent = p, p
	}
	return p.Leaves()[0]
}

// Layout gives every node its rectangle. A one-cell divider sits between two children.
func (n *Node) Layout(r Rect) {
	n.Rect = r
	if n.leaf() {
		return
	}
	if n.Dir == Vertical {
		w := (r.W - 1) / 2
		n.A.Layout(Rect{r.X, r.Y, w, r.H})
		n.B.Layout(Rect{r.X + w + 1, r.Y, r.W - w - 1, r.H})
	} else {
		h := (r.H - 1) / 2
		n.A.Layout(Rect{r.X, r.Y, r.W, h})
		n.B.Layout(Rect{r.X, r.Y + h + 1, r.W, r.H - h - 1})
	}
}
