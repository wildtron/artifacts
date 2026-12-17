package main

import (
	"io"
	"strings"
	"testing"
)

func TestStateChanges(t *testing.T) {
	var got []string
	m := NewMonitor([]Site{{Name: "a"}}, 2, io.Discard, func(_, state string) { got = append(got, state) })
	for _, up := range []bool{true, false, true, false, false, false, true} {
		m.record(Result{Site: "a", Up: up})
	}
	// One failure alone says nothing; the second in a row does, and only once.
	if s := strings.Join(got, " "); s != "down up" {
		t.Errorf("alerts = %q, want %q", s, "down up")
	}
	if s := m.snapshot()[0]; s.Checks != 7 || s.Ups != 3 {
		t.Errorf("checks=%d ups=%d", s.Checks, s.Ups)
	}
}

func TestLoadSkipsBrokenLines(t *testing.T) {
	m := NewMonitor([]Site{{Name: "a"}}, 1, io.Discard, func(_, _ string) {})
	if err := m.load(strings.NewReader(`{"site":"a","up":false}` + "\n" + `{"site":"gone","up":true}` + "\n" + `{"site":"a","u`)); err != nil {
		t.Fatal(err)
	}
	if s := m.snapshot()[0]; s.State != "down" || s.Checks != 1 {
		t.Errorf("state=%s checks=%d", s.State, s.Checks)
	}
}

func TestValidate(t *testing.T) {
	for _, bad := range [][]Site{nil, {{URL: "ftp://x"}}, {{URL: "https://"}}, {{URL: "http://a"}, {URL: "http://a"}}} {
		if _, err := validate(bad); err == nil {
			t.Errorf("accepted %v", bad)
		}
	}
}
