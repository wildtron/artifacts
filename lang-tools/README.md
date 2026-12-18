# Small tools, one for each guide

| Tool | What it does | Build | Guide |
|---|---|---|---|
| `hoard` (Rust) | Backups that store every piece of data once; also finds duplicate files | `cargo build --release` | [rust.html](https://artifacts.sjf.gdn/rust.html) |
| `pulse` (Go) | Watches web sites: status page, history, alerts | `go build` | [go.html](https://artifacts.sjf.gdn/go.html) |
| `sift` (C++) | Asks questions of CSV files in a small query language | `cmake -B build && cmake --build build` | [cpp.html](https://artifacts.sjf.gdn/cpp.html) |
| `spot` (C) | Finds text in your files, with an index that makes it fast | `make` | [c.html](https://artifacts.sjf.gdn/c.html) |
| `checkup` (shell) | Tells you if a Linux machine is healthy: disks, memory, services, ports, kernel | nothing to build | [linux.html](https://artifacts.sjf.gdn/linux.html) |
| `chore` (Luau + C++) | Runs the jobs of a project from a task file written in Luau; skips what is up to date | `make` | [luau.html](https://artifacts.sjf.gdn/luau.html) |

```sh
hoard init ~/store && hoard save ~/store ~/Documents && hoard verify ~/store
pulse check https://example.com
pulse serve -config sites.json          # [{"name":"home","url":"https://example.com","every":"1m"}]
sift -t "select status, count(*) group by status order by 2 desc" log.csv
checkup -q || echo "look at this machine"
spot index ~/.notes.spot ~/notes && spot find ~/.notes.spot "some words"
chore -l && chore test                  # tasks in chore.luau: return { test = { deps = {"build"}, run = "make check" }, ... }
```

They stop at level 2 of the guides on purpose: the rest is yours to build.

- `python3 accept.py hoard [path]` tests a tool through its command line, so it also tests the one you wrote.
- `python3 samples.py r7 ./my-program` runs the samples of one exercise against your program. A `.luau` file gets the input as its argument: `python3 samples.py u1 greet.luau`.
- `./lab` is a real Linux kernel that runs as a normal program, for trying things as root with no risk. First `./lab build KERNEL-SOURCE`, then `./lab` or
  `./lab run SCRIPT`. The Linux guide is proven in it.
- `python3 prove.py` proves the guides: it runs every program, checks every sample against `answers.py`, opens every link, looks up every quote, compares the
  coverage tables with the official contents pages, and runs the acceptance tests.
