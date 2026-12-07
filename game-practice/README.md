# game-practice

Reference code for [Game Development in C++ with SDL3](../game-development.html).
Write your own first; read this when stuck. The page's code listings come from these files.

```
cmake -B build && cmake --build build
ctest --test-dir build --output-on-failure
./build/shooter            # WASD, mouse, left click, R reload, Enter restart, Esc quit
./build/shooter --shot frame.bmp   # draw one frame without a window
```

Needs SDL3 3.4 built with Vulkan, GLM and glslc. On Gentoo: `media-libs/libsdl3` with `USE=vulkan`.
`sprite2d` wants a `hero.png` (64x16, four frames) next to the program (`build/`).
