#!/bin/sh
# Build and test the reference code.   ./run.sh check [c cpp rust go bash python]
#
# C, C++, Go and Bash are built and run on this machine. Rust (1.100) and Python (3.15) run in
# Docker images, so the versions on the page do not depend on what you have installed.
# Every test drives the program through a pseudo-terminal and reads the screen with pyte.
set -e
cd "$(dirname "$0")"
[ "$1" = check ] && shift
langs=${*:-c cpp rust go bash python}
has() { case " $langs " in *" $1 "*) return 0;; esac; return 1; }
RUST="docker run --rm --user $(id -u):$(id -g) -e CARGO_TARGET_DIR=/work/build/rust -e CARGO_HOME=/tmp/cargo -e HOME=/tmp -v $PWD:/work -w /work/rust rust:1.100"

echo "== toolchains"
has c      && gcc --version | head -1
has cpp    && g++ --version | head -1
has rust   && $RUST rustc --version
has go     && go version
has bash   && bash --version | head -1
has python && { docker build -q -t tui-practice-python python >/dev/null; docker run --rm tui-practice-python sh -c 'python -V; git --version'; }

echo "== build"
has c    && make -s -C c
has cpp  && make -s -C cpp
has rust && { $RUST cargo test --quiet; $RUST cargo build --release --quiet; }
has go   && { (cd go && test -z "$(gofmt -l .)" && go vet ./... && go test ./... >/dev/null && mkdir -p ../build/go && go build -o ../build/go/mytmux ./cmd/mytmux); }

echo "== tests"
host=""
for l in $langs; do [ "$l" = python ] || host="$host $l"; done
[ -z "$host" ] || uv run --no-project --with pyte==0.8.2 python tests/run.py $host
has python && docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD":/work -w /work tui-practice-python python tests/run.py python
echo "all passed"
