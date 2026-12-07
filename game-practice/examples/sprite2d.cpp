#define SDL_MAIN_USE_CALLBACKS 1
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>

// [sprite2d]
struct Game {
    SDL_Window* window = nullptr;
    SDL_Renderer* renderer = nullptr;
    SDL_Texture* hero = nullptr;  // a strip of 16x16 walk frames
    float x = 100, y = 80;
    Uint64 last = 0;
};

SDL_AppResult SDL_AppInit(void** state, int, char**) {
    Game* g = new Game;
    *state = g;
    if (!SDL_Init(SDL_INIT_VIDEO) ||
        !SDL_CreateWindowAndRenderer("2D", 960, 540, SDL_WINDOW_RESIZABLE, &g->window, &g->renderer))
        return SDL_APP_FAILURE;
    SDL_SetRenderVSync(g->renderer, 1);
    // Draw in a small 320x180 world; SDL scales it up in whole steps.
    SDL_SetRenderLogicalPresentation(g->renderer, 320, 180, SDL_LOGICAL_PRESENTATION_INTEGER_SCALE);
    char path[1024];
    SDL_snprintf(path, sizeof path, "%shero.png", SDL_GetBasePath());
    SDL_Surface* image = SDL_LoadPNG(path);
    if (!image) return SDL_APP_FAILURE;
    g->hero = SDL_CreateTextureFromSurface(g->renderer, image);
    SDL_DestroySurface(image);
    if (!g->hero) return SDL_APP_FAILURE;
    SDL_SetTextureScaleMode(g->hero, SDL_SCALEMODE_NEAREST);  // keep pixels sharp
    g->last = SDL_GetTicks();
    return SDL_APP_CONTINUE;
}

SDL_AppResult SDL_AppIterate(void* state) {
    Game& g = *static_cast<Game*>(state);
    const Uint64 now = SDL_GetTicks();
    const float dt = (now - g.last) / 1000.0f;  // swap for FixedClock once you have it
    g.last = now;

    const bool* keys = SDL_GetKeyboardState(nullptr);
    const float move = float(keys[SDL_SCANCODE_D]) - float(keys[SDL_SCANCODE_A]);
    g.x += move * 60.0f * dt;

    const int frame = move != 0 ? static_cast<int>(now / 120 % 4) : 0;
    const SDL_FRect from{frame * 16.0f, 0, 16, 16};
    const SDL_FRect to{g.x, g.y, 16, 16};
    SDL_SetRenderDrawColor(g.renderer, 30, 30, 46, 255);
    SDL_RenderClear(g.renderer);
    SDL_RenderTextureRotated(g.renderer, g.hero, &from, &to, 0, nullptr,
                             move < 0 ? SDL_FLIP_HORIZONTAL : SDL_FLIP_NONE);
    SDL_RenderDebugText(g.renderer, 4, 4, "A / D to walk");
    SDL_RenderPresent(g.renderer);
    return SDL_APP_CONTINUE;
}

SDL_AppResult SDL_AppEvent(void*, SDL_Event* event) {
    return event->type == SDL_EVENT_QUIT ? SDL_APP_SUCCESS : SDL_APP_CONTINUE;
}

void SDL_AppQuit(void* state, SDL_AppResult) {
    Game* g = static_cast<Game*>(state);
    SDL_DestroyTexture(g->hero);
    SDL_DestroyRenderer(g->renderer);
    SDL_DestroyWindow(g->window);
    delete g;
}
// [/sprite2d]
