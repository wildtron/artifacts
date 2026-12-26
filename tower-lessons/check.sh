#!/usr/bin/env bash
# Builds and runs every lesson stage with no window on screen, then plays stage 8 with two players.
# Usage: ./check.sh [game folder] [work folder]. The game must have been built once (for its libraries).
# The first run in a new work folder takes up to two minutes; pictures of each stage land there.
set -euo pipefail
L=$(cd "$(dirname "$0")" && pwd); G=${1:-/data/mine/tower-adventure}; W=${2:-/tmp/tower-lessons}
mkdir -p "$W/src" "$W/duck"; export SDL_VIDEO_DRIVER=offscreen
cp -r "$G/cmake" "$W/src/"
for f in Duck.gltf Duck0.bin DuckCM.png; do
    [ -s "$W/duck/$f" ] || curl -sSf -m 30 -o "$W/duck/$f" "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/Models/Duck/glTF/$f"
done
deps=(); for p in sdl3 glm miniaudio protobuf gamenetworkingsockets cgltf absl; do deps+=("-DFETCHCONTENT_SOURCE_DIR_${p^^}=$G/build/debug/_deps/$p-src"); done
fail() { echo "FAIL $1"; exit 1; }

for s in s1a s1b s2a s2b s3 s4 s5 s6 s7 s8; do
    # Lay out the stage without its marks. Unchanged files keep their date, so little is rebuilt.
    python3 - "$L/$s" "$W/src" <<'P'
import re, shutil, sys
from pathlib import Path
stage, out = map(Path, sys.argv[1:])
want = {p.relative_to(stage) for p in stage.rglob('*') if p.is_file()}
for d in ('src', 'shaders', 'tests'):
    for p in (out / d).glob('*'):
        if p.relative_to(out) not in want: p.unlink()
for f in want:
    text = re.sub(r'^\s*(//|#)@ .*\n', '', (stage / f).read_text(), flags=re.M)
    to = out / f; to.parent.mkdir(parents=True, exist_ok=True)
    if not to.exists() or to.read_text() != text: to.write_text(text)
P
    mkdir -p "$W/src/assets"; cp "$W/duck/Duck.gltf" "$W/src/assets/hero.gltf"; cp "$W/duck/"{Duck0.bin,DuckCM.png} "$W/src/assets/"
    { cmake -S "$W/src" -B "$W/build" -G Ninja -DCMAKE_BUILD_TYPE=Debug "${deps[@]}" \
        -DCMAKE_PROJECT_tower_adventure_INCLUDE="$L/shot.cmake" -DSHOT_HEADER="$L/shot.h" && cmake --build "$W/build"; } > "$W/build.log" 2>&1 || { tail -30 "$W/build.log"; fail "$s: build"; }
    cd "$W/build"
    case $s in s5|s6|s7|s8) ./floor_test > "$W/test.log" || { tail "$W/test.log"; fail "$s: floor_test"; };; esac
    case $s in s7|s8) ./game_test > "$W/test.log" || { cat "$W/test.log"; fail "$s: game_test"; };; esac
    if [ $s = s8 ]; then
        ./tower_server 1 > "$W/server.log" & server=$!; trap 'kill $server 2>/dev/null' EXIT; sleep 1
        SHOT_FRAME=150 SHOT_KEYS=w@30-60 SHOT_OUT=$W/s8a.png timeout 20 ./tower_adventure & a=$!
        SHOT_FRAME=120 SHOT_KEYS=s@30-40 SHOT_OUT=$W/s8b.png timeout 20 ./tower_adventure || fail 's8: player'
        wait $a || fail 's8: player'
        [ "$(grep -c joined "$W/server.log")" = 2 ] || fail 's8: two players should have joined'
    else
        SHOT_FRAME=60 SHOT_KEYS=w@5-50 SHOT_RESIZE=20:900x700 SHOT_OUT=$W/$s.png timeout 20 ./tower_adventure || fail "$s: run"
    fi
    echo "ok   $s"
done
