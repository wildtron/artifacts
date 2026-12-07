#pragma once
#include <SDL3/SDL.h>

// [input]
enum class Button { Forward, Back, Left, Right, Fire, Reload, Restart, Count };

struct Input {
    static constexpr int kCount = static_cast<int>(Button::Count);
    bool now[kCount] = {};
    bool before[kCount] = {};
    float lookX = 0, lookY = 0;  // mouse movement not yet used

    // Call at the start of every fixed update.
    void poll() {
        const bool* k = SDL_GetKeyboardState(nullptr);
        const bool mouseLeft = SDL_GetMouseState(nullptr, nullptr) & SDL_BUTTON_LMASK;
        const bool state[kCount] = {k[SDL_SCANCODE_W], k[SDL_SCANCODE_S], k[SDL_SCANCODE_A],
                                    k[SDL_SCANCODE_D], mouseLeft, k[SDL_SCANCODE_R],
                                    k[SDL_SCANCODE_RETURN]};
        for (int i = 0; i < kCount; ++i) { before[i] = now[i]; now[i] = state[i]; }
    }
    bool held(Button b) const { return now[static_cast<int>(b)]; }
    bool pressed(Button b) const { return now[static_cast<int>(b)] && !before[static_cast<int>(b)]; }
};
// [/input]
