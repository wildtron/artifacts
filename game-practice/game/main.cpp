#define SDL_MAIN_USE_CALLBACKS 1
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>

#include <string>
#include <vector>

#include "engine/audio.h"
#include "engine/clock.h"
#include "engine/gpu.h"
#include "engine/input.h"
#include "game/world.h"

namespace {

struct App {
    SDL_Window* window = nullptr;
    Renderer renderer;
    Mesh cube, quad;
    SDL_GPUTexture* white = nullptr;
    SDL_GPUTexture* checker = nullptr;
    Sound shot, hit, hurt;
    FixedClock clock;
    Input input;
    World world;
    Uint64 last = 0;
};

// [meshes]
// Two triangles for one face; a, b, c, d go counter-clockwise seen from outside.
void face(std::vector<Vertex>& out, glm::vec3 a, glm::vec3 b, glm::vec3 c, glm::vec3 d, float tile) {
    glm::vec3 n = glm::normalize(glm::cross(b - a, c - a));
    Vertex v[4] = {{a, n, {0, tile}}, {b, n, {tile, tile}}, {c, n, {tile, 0}}, {d, n, {0, 0}}};
    for (int i : {0, 1, 2, 0, 2, 3}) out.push_back(v[i]);
}

std::vector<Vertex> cubeMesh() {
    const float h = 0.5f;
    std::vector<Vertex> out;
    face(out, {-h, -h, h}, {h, -h, h}, {h, h, h}, {-h, h, h}, 1);      // front
    face(out, {h, -h, -h}, {-h, -h, -h}, {-h, h, -h}, {h, h, -h}, 1);  // back
    face(out, {h, -h, h}, {h, -h, -h}, {h, h, -h}, {h, h, h}, 1);      // right
    face(out, {-h, -h, -h}, {-h, -h, h}, {-h, h, h}, {-h, h, -h}, 1);  // left
    face(out, {-h, h, h}, {h, h, h}, {h, h, -h}, {-h, h, -h}, 1);      // top
    face(out, {-h, -h, -h}, {h, -h, -h}, {h, -h, h}, {-h, -h, h}, 1);  // bottom
    return out;
}
// [/meshes]

// [scene]
void drawScene(App& app, Uint32 width, Uint32 height) {
    const World& w = app.world;
    const glm::mat4 viewProjection =
        Camera::projection(static_cast<float>(width) / height) * w.player.view();
    auto box = [&](const Box& b, glm::vec4 colour, SDL_GPUTexture* tex) {
        glm::mat4 model = glm::translate(glm::mat4(1), (b.min + b.max) * 0.5f);
        model = glm::scale(model, b.max - b.min);
        app.renderer.draw3D(app.cube, tex, {viewProjection * model, model, colour, {1, 0, 0, 0}});
    };
    for (int x = -14; x < 15; x += 2)  // floor tiles
        for (int z = -14; z < 15; z += 2)
            box({{x - 1.0f, -0.2f, z - 1.0f}, {x + 1.0f, 0.0f, z + 1.0f}}, {0.5f, 0.55f, 0.45f, 1},
                app.checker);
    for (const Box& wall : w.walls) box(wall, {0.75f, 0.65f, 0.5f, 1}, app.checker);
    for (const Enemy& e : w.enemies)
        box(enemyBox(e), e.health > 1 ? glm::vec4{0.8f, 0.15f, 0.1f, 1} : glm::vec4{0.9f, 0.55f, 0.1f, 1},
            app.white);

    // 2D on top: pixels, origin top-left.
    const glm::mat4 screen = glm::ortho(0.0f, float(width), float(height), 0.0f, 0.0f, 1.0f);
    auto rect = [&](float x, float y, float rw, float rh, glm::vec4 colour) {
        glm::mat4 model = glm::translate(glm::mat4(1), {x, y, 0});
        model = glm::scale(model, {rw, rh, 1});
        app.renderer.draw2D(app.quad, app.white, {screen * model, model, colour, {0, 0, 0, 0}});
    };
    const float cx = width * 0.5f, cy = height * 0.5f;
    rect(cx - 10, cy - 1, 20, 2, {1, 1, 1, 0.9f});  // crosshair
    rect(cx - 1, cy - 10, 2, 20, {1, 1, 1, 0.9f});
    rect(20, height - 40.0f, 2.0f * w.health, 20, {0.85f, 0.1f, 0.1f, 0.9f});
    for (int i = 0; i < w.ammo; ++i) rect(width - 30.0f - 16 * i, height - 44.0f, 10, 24, {1, 0.85f, 0.2f, 1});
    if (w.status() != Status::Playing)  // green wash = won, red = lost; Enter restarts
        rect(0, 0, float(width), float(height),
             w.status() == Status::Won ? glm::vec4{0.1f, 0.8f, 0.2f, 0.35f} : glm::vec4{0.8f, 0, 0, 0.45f});
}
// [/scene]

bool load(App& app) {
    const std::string base = SDL_GetBasePath();
    if (!app.renderer.init(app.window, base + "shaders/")) return false;
    app.cube = app.renderer.upload(cubeMesh());
    std::vector<Vertex> unit;  // 0..1 square for 2D
    face(unit, {0, 0, 0}, {1, 0, 0}, {1, 1, 0}, {0, 1, 0}, 1);
    app.quad = app.renderer.upload(unit);
    const Uint32 white = 0xFFFFFFFF;
    app.white = app.renderer.texture(&white, 1, 1);
    Uint32 squares[8 * 8];
    for (int i = 0; i < 64; ++i) squares[i] = ((i / 8 + i % 8) & 1) ? 0xFFFFFFFF : 0xFFBBBBBB;
    app.checker = app.renderer.texture(squares, 8, 8);
    return app.cube.count && app.quad.count && app.white && app.checker;
}

// Draw one frame with no window and save it: `shooter --shot frame.bmp`.
bool screenshot(App& app, const char* path) {
    const Uint32 w = 960, h = 540;
    SDL_GPUTextureCreateInfo info{};
    info.type = SDL_GPU_TEXTURETYPE_2D;
    info.format = app.renderer.colourFormat();
    info.usage = SDL_GPU_TEXTUREUSAGE_COLOR_TARGET;
    info.width = w;
    info.height = h;
    info.layer_count_or_depth = 1;
    info.num_levels = 1;
    SDL_GPUTexture* target = SDL_CreateGPUTexture(app.renderer.device(), &info);
    bool ok = target && app.renderer.begin(target, w, h);
    if (ok) {
        drawScene(app, w, h);
        ok = app.renderer.end() && app.renderer.saveBmp(target, w, h, path);
    }
    SDL_ReleaseGPUTexture(app.renderer.device(), target);
    return ok;
}

SDL_AppResult fail(const char* what) {
    SDL_Log("%s: %s", what, SDL_GetError());
    return SDL_APP_FAILURE;
}

}  // namespace

// [callbacks]
SDL_AppResult SDL_AppInit(void** state, int argc, char** argv) {
    App* app = new App;
    *state = app;
    const char* shot = (argc == 3 && SDL_strcmp(argv[1], "--shot") == 0) ? argv[2] : nullptr;
    if (!SDL_Init(shot ? SDL_INIT_VIDEO : SDL_INIT_VIDEO | SDL_INIT_AUDIO)) return fail("SDL_Init");
    if (!shot) {
        app->window = SDL_CreateWindow("Arena", 1280, 720, SDL_WINDOW_RESIZABLE);
        if (!app->window) return fail("window");
        SDL_SetWindowRelativeMouseMode(app->window, true);
    }
    if (!load(*app)) return fail("renderer");
    app->world.reset();
    if (shot) return screenshot(*app, shot) ? SDL_APP_SUCCESS : fail("screenshot");
    app->shot.init(180, 0.12f);  // sound is optional: ignore failure
    app->hit.init(660, 0.08f);
    app->hurt.init(90, 0.2f);
    app->last = SDL_GetTicksNS();
    return SDL_APP_CONTINUE;
}

SDL_AppResult SDL_AppEvent(void* state, SDL_Event* event) {
    App& app = *static_cast<App*>(state);
    if (event->type == SDL_EVENT_QUIT) return SDL_APP_SUCCESS;
    if (event->type == SDL_EVENT_KEY_DOWN && event->key.scancode == SDL_SCANCODE_ESCAPE)
        return SDL_APP_SUCCESS;
    if (event->type == SDL_EVENT_MOUSE_MOTION) {
        app.input.lookX += event->motion.xrel;
        app.input.lookY += event->motion.yrel;
    }
    return SDL_APP_CONTINUE;
}

SDL_AppResult SDL_AppIterate(void* state) {
    App& app = *static_cast<App*>(state);
    const Uint64 now = SDL_GetTicksNS();
    const int steps = app.clock.advance(now - app.last);
    app.last = now;

    app.world.player.look(app.input.lookX, app.input.lookY);  // every frame: aim must not lag
    app.input.lookX = app.input.lookY = 0;

    for (int i = 0; i < steps; ++i) {
        app.input.poll();
        if (app.world.status() != Status::Playing && app.input.pressed(Button::Restart)) app.world.reset();
        Command c;
        c.forward = float(app.input.held(Button::Forward)) - float(app.input.held(Button::Back));
        c.strafe = float(app.input.held(Button::Right)) - float(app.input.held(Button::Left));
        c.fire = app.input.pressed(Button::Fire);
        c.reload = app.input.pressed(Button::Reload);
        app.world.update(c, FixedClock::kStep);
        for (Event e : app.world.events) {
            if (e == Event::Shot) app.shot.play();
            if (e == Event::Hit || e == Event::Kill) app.hit.play();
            if (e == Event::Hurt) app.hurt.play();
        }
    }

    SDL_GPUTexture* target = nullptr;
    Uint32 width = 0, height = 0;
    if (!app.renderer.frame(&target, &width, &height)) return fail("frame");
    if (target && app.renderer.begin(target, width, height)) drawScene(app, width, height);
    if (!app.renderer.end()) return fail("submit");  // minimised: submit an empty buffer
    return SDL_APP_CONTINUE;
}

void SDL_AppQuit(void* state, SDL_AppResult) {
    App* app = static_cast<App*>(state);
    app->shot.quit();
    app->hit.quit();
    app->hurt.quit();
    app->renderer.quit();
    SDL_DestroyWindow(app->window);
    delete app;
}
// [/callbacks]
