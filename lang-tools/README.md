# Three small tools, one for each language guide

| Tool | What it does | Build | Guide |
|---|---|---|---|
| `hoard` (Rust) | Backups that store every piece of data once; also finds duplicate files | `cargo build --release` | [rust.html](https://artifacts.sjf.gdn/rust.html) |
| `pulse` (Go) | Watches web sites: status page, history, alerts | `go build` | [go.html](https://artifacts.sjf.gdn/go.html) |
| `sift` (C++) | Asks questions of CSV files in a small query language | `cmake -B build && cmake --build build` | [cpp.html](https://artifacts.sjf.gdn/cpp.html) |

```sh
hoard init ~/store && hoard save ~/store ~/Documents && hoard verify ~/store
pulse check https://example.com
pulse serve -config sites.json          # [{"name":"home","url":"https://example.com","every":"1m"}]
sift -t "select status, count(*) group by status order by 2 desc" log.csv
```

They stop at level 2 of the guides on purpose: the rest is yours to build.

- `python3 accept.py hoard [path]` tests a tool through its command line, so it also tests the one you wrote.
- `python3 prove.py` proves the guides: it runs every program, opens every link, looks up every quote, compares the
  coverage tables with the official contents pages, and runs the acceptance tests.
