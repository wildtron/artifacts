# The code behind tower-adventure.html

- `s0` … `s8`: the whole game at the end of each part. `s0` is the game as it was after stage 0.
- `page.html`: the text. `{{...}}` marks pull code out of the stages, so the page can't differ from what was tested.
- `make.py`: writes `../tower-adventure.html`. It stops if a change between two stages isn't on the page. Then run `node build.js`.
- `steps.py`: lists the numbered changes that `{{diff ...}}` uses.
- `check.sh`: builds and runs every stage without a window (`shot.h`, `shot.cmake` make that possible).
