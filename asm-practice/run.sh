#!/bin/sh
# Open the assembly toolbox. "./run.sh" gives a shell in play/; "./run.sh CMD..." runs one command.
# "./run.sh check" re-runs every exercise and writes the real output into ../assembly.html.
set -e
cd "$(dirname "$0")"
mkdir -p play
docker build -q -t asm-practice . >/dev/null
[ "$1" = check ] && { shift; set -- python3 /repo/asm-practice/check.py "$@"; }
# ptrace + no seccomp: gdb needs them to stop programs and turn off address randomization.
tty=; [ -t 0 ] && tty=-it
exec docker run --rm $tty --user "$(id -u):$(id -g)" \
  --cap-add=SYS_PTRACE --security-opt seccomp=unconfined \
  -v "$(cd .. && pwd)":/repo asm-practice "${@:-bash}"
