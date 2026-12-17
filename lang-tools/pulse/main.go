// pulse watches web sites: is each one up, how fast is it, when does its certificate run out?
// See go.html for the guide that builds it.
package main

import (
	"bufio"
	"cmp"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"html/template"
	"io"
	"log/slog"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"sync"
	"syscall"
	"time"
)

type Duration struct{ time.Duration }

func (d *Duration) UnmarshalText(b []byte) (err error) {
	d.Duration, err = time.ParseDuration(string(b))
	return err
}

type Site struct {
	Name    string   `json:"name"`
	URL     string   `json:"url"`
	Every   Duration `json:"every"`
	Timeout Duration `json:"timeout"`
}

type Result struct {
	Site     string    `json:"site"`
	At       time.Time `json:"at"`
	Up       bool      `json:"up"`
	Code     int       `json:"code"`
	MS       int64     `json:"ms"`
	CertDays *int      `json:"cert_days,omitempty"`
	Error    string    `json:"error,omitempty"`
}

// check asks for the page once. Anything from 200 to 399 counts as up.
func check(ctx context.Context, c *http.Client, s Site) Result {
	ctx, cancel := context.WithTimeout(ctx, s.Timeout.Duration)
	defer cancel()
	start := time.Now()
	r := Result{Site: s.Name, At: start.UTC()}
	fail := func(err error) Result {
		r.Up, r.Error, r.MS = false, err.Error(), time.Since(start).Milliseconds()
		return r
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, s.URL, nil)
	if err != nil {
		return fail(err)
	}
	req.Header.Set("User-Agent", "pulse/1")
	resp, err := c.Do(req)
	if err != nil {
		return fail(err)
	}
	defer resp.Body.Close()
	// Read the body too: a server can send a fine header and then hang.
	if _, err := io.Copy(io.Discard, io.LimitReader(resp.Body, 10<<20)); err != nil {
		return fail(err)
	}
	r.MS, r.Code, r.Up = time.Since(start).Milliseconds(), resp.StatusCode, resp.StatusCode >= 200 && resp.StatusCode < 400
	if resp.TLS != nil && len(resp.TLS.PeerCertificates) > 0 {
		days := int(time.Until(resp.TLS.PeerCertificates[0].NotAfter).Hours() / 24)
		r.CertDays = &days
	}
	return r
}

func (r Result) String() string {
	state := "DOWN"
	if r.Up {
		state = "UP"
	}
	s := fmt.Sprintf("%-4s %s code=%d %dms", state, r.Site, r.Code, r.MS)
	if r.CertDays != nil {
		s += fmt.Sprintf(" cert=%dd", *r.CertDays)
	}
	if r.Error != "" {
		s += " " + r.Error
	}
	return s
}

func validate(sites []Site) ([]Site, error) {
	if len(sites) == 0 {
		return nil, errors.New("no sites")
	}
	seen := map[string]bool{}
	for i := range sites {
		s := &sites[i]
		u, err := url.Parse(s.URL)
		if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Host == "" {
			return nil, fmt.Errorf("site %d: %q is not an http or https address", i+1, s.URL)
		}
		s.Name = cmp.Or(s.Name, s.URL)
		s.Every.Duration = cmp.Or(s.Every.Duration, time.Minute)
		s.Timeout.Duration = cmp.Or(s.Timeout.Duration, 10*time.Second)
		if s.Every.Duration < 0 || s.Timeout.Duration < 0 {
			return nil, fmt.Errorf("site %q: times must be above zero", s.Name)
		}
		if seen[s.Name] {
			return nil, fmt.Errorf("site %q is listed twice", s.Name)
		}
		seen[s.Name] = true
	}
	return sites, nil
}

// status is what the page and the API show for one site.
type status struct {
	Result
	State  string `json:"state"` // up, down or waiting
	Checks int    `json:"checks"`
	Ups    int    `json:"ups"`
	fails  int
}

func (s status) Uptime() string {
	if s.Checks == 0 {
		return "-"
	}
	return fmt.Sprintf("%.2f%%", 100*float64(s.Ups)/float64(s.Checks))
}

type Monitor struct {
	sites   []Site
	client  *http.Client
	after   int // this many failures in a row mean down: one lost packet should not wake anyone
	notify  func(site, state string)
	mu      sync.Mutex
	byName  map[string]*status
	history io.Writer
}

func NewMonitor(sites []Site, after int, history io.Writer, notify func(site, state string)) *Monitor {
	m := &Monitor{sites: sites, client: &http.Client{}, after: after, history: history, notify: notify, byName: map[string]*status{}}
	for _, s := range sites {
		m.byName[s.Name] = &status{Result: Result{Site: s.Name}, State: "waiting"}
	}
	return m
}

// apply adds one result to the totals. It returns the new state if the state changed.
func (m *Monitor) apply(r Result) (changed string) {
	s := m.byName[r.Site]
	if s == nil {
		return "" // an old line for a site no longer in the config
	}
	s.Result = r
	s.Checks++
	next := s.State
	if r.Up {
		s.Ups++
		s.fails = 0
		next = "up"
	} else if s.fails++; s.fails >= m.after {
		next = "down"
	}
	if next == s.State {
		return ""
	}
	first := s.State == "waiting" && next == "up"
	s.State = next
	if first {
		return "" // the first good answer is not news
	}
	return next
}

func (m *Monitor) record(r Result) {
	line, err := json.Marshal(r)
	if err != nil {
		slog.Error("encode", "err", err)
		return
	}
	m.mu.Lock()
	changed := m.apply(r)
	_, err = m.history.Write(append(line, '\n'))
	m.mu.Unlock()
	if err != nil {
		slog.Error("history", "err", err)
	}
	if changed != "" {
		slog.Info("state changed", "site", r.Site, "state", changed)
		m.notify(r.Site, changed) // outside the lock: it can be slow
	}
}

// load replays earlier results, so a restart keeps the totals and does not repeat an alert.
func (m *Monitor) load(r io.Reader) error {
	sc := bufio.NewScanner(r)
	sc.Buffer(nil, 1<<20)
	for sc.Scan() {
		var res Result
		if json.Unmarshal(sc.Bytes(), &res) != nil {
			slog.Warn("skipped a broken history line") // a crash can cut the last line short
			continue
		}
		m.apply(res)
	}
	return sc.Err()
}

// Run checks every site on its own timer until ctx ends, and returns when all of them have stopped.
func (m *Monitor) Run(ctx context.Context) {
	var wg sync.WaitGroup
	for _, s := range m.sites {
		wg.Go(func() {
			t := time.NewTicker(s.Every.Duration)
			defer t.Stop()
			for {
				if r := check(ctx, m.client, s); ctx.Err() == nil {
					m.record(r) // a check cut short by shutdown says nothing about the site
				}
				select {
				case <-ctx.Done():
					return
				case <-t.C:
				}
			}
		})
	}
	wg.Wait()
}

func (m *Monitor) snapshot() []status {
	m.mu.Lock()
	defer m.mu.Unlock()
	out := make([]status, 0, len(m.sites))
	for _, s := range m.sites {
		out = append(out, *m.byName[s.Name])
	}
	return out
}

var page = template.Must(template.New("page").Parse(`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="refresh" content="30"><title>pulse</title>
<style>:root{color-scheme:light dark}body{font:16px/1.5 system-ui;max-width:60rem;margin:2rem auto;padding:0 1rem}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:.5rem;border-bottom:1px solid #8886}.down{color:light-dark(#b00020,#ff8a80);font-weight:700}.up{color:light-dark(#1b6e1b,#8fdc8f)}</style>
<h1>pulse</h1><table><tr><th>Site<th>State<th>Uptime<th>Time<th>Certificate</tr>
{{range .}}<tr><td>{{.Site}}<td class="{{.State}}">{{.State}}{{with .Error}}: {{.}}{{end}}<td>{{.Uptime}}<td>{{.MS}} ms<td>{{with .CertDays}}{{.}} days{{else}}-{{end}}</tr>
{{end}}</table></html>`))

func (m *Monitor) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		if err := page.Execute(w, m.snapshot()); err != nil {
			slog.Warn("page", "err", err)
		}
	})
	mux.HandleFunc("GET /api/status", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(m.snapshot()) // the only error here is a client that left
	})
	return mux
}

func runCommand(command string) func(site, state string) {
	return func(site, state string) {
		if command == "" {
			return
		}
		ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
		defer cancel()
		// Site and state are arguments, never pasted into a shell line.
		if out, err := exec.CommandContext(ctx, command, site, state).CombinedOutput(); err != nil {
			slog.Error("notify", "err", err, "output", string(out))
		}
	}
}

func serve(ctx context.Context, args []string) error {
	fs := flag.NewFlagSet("serve", flag.ExitOnError)
	config := fs.String("config", "sites.json", "list of sites")
	addr := fs.String("addr", "127.0.0.1:8090", "address of the status page")
	data := fs.String("data", "pulse-history.jsonl", "where results are kept")
	notify := fs.String("notify", "", "program to run on a change, with the site and its state as arguments")
	after := fs.Int("after", 2, "failures in a row before a site counts as down")
	_ = fs.Parse(args)

	raw, err := os.ReadFile(*config)
	if err != nil {
		return err
	}
	var sites []Site
	if err := json.Unmarshal(raw, &sites); err != nil {
		return fmt.Errorf("%s: %w", *config, err)
	}
	if sites, err = validate(sites); err != nil {
		return fmt.Errorf("%s: %w", *config, err)
	}
	if err := os.MkdirAll(filepath.Dir(*data), 0o755); err != nil {
		return err
	}
	// ponytail: one file that only grows and is replayed at start. Roll it over, or use SQLite, once starting gets slow.
	f, err := os.OpenFile(*data, os.O_RDWR|os.O_CREATE|os.O_APPEND, 0o644)
	if err != nil {
		return err
	}
	defer f.Close()
	m := NewMonitor(sites, *after, f, runCommand(*notify))
	if err := m.load(f); err != nil {
		return fmt.Errorf("%s: %w", *data, err)
	}

	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	srv := &http.Server{Addr: *addr, Handler: m.Handler(), ReadHeaderTimeout: 5 * time.Second}
	failed := make(chan error, 1)
	go func() { failed <- srv.ListenAndServe() }()
	done := make(chan struct{})
	go func() { m.Run(ctx); close(done) }()
	slog.Info("watching", "sites", len(sites), "page", "http://"+*addr)

	select {
	case err = <-failed:
	case <-ctx.Done():
		stop, c := context.WithTimeout(context.Background(), 5*time.Second)
		defer c()
		err = srv.Shutdown(stop)
	}
	cancel()
	<-done // the last results are written before the file closes
	return err
}

func checkAll(ctx context.Context, urls []string) error {
	sites := make([]Site, len(urls))
	for i, u := range urls {
		sites[i].URL = u
	}
	sites, err := validate(sites)
	if err != nil {
		return err
	}
	results := make([]Result, len(sites))
	var wg sync.WaitGroup
	for i, s := range sites {
		wg.Go(func() { results[i] = check(ctx, http.DefaultClient, s) })
	}
	wg.Wait()
	down := 0
	for _, r := range results {
		fmt.Println(r)
		if !r.Up {
			down++
		}
	}
	if down > 0 {
		return fmt.Errorf("%d of %d down", down, len(results))
	}
	return nil
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	err := errors.New("usage: pulse check URL... | pulse serve [-config f] [-addr a] [-data f] [-notify program] [-after n]")
	if len(os.Args) > 1 {
		switch os.Args[1] {
		case "check":
			err = checkAll(ctx, os.Args[2:])
		case "serve":
			err = serve(ctx, os.Args[2:])
		}
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "pulse:", err)
		os.Exit(1)
	}
}
