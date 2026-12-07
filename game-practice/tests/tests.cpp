#include <cstdio>
#include <sstream>
#include <stdexcept>

#include "engine/clock.h"
#include "engine/obj.h"
#include "engine/path.h"
#include "engine/raster.h"
#include "game/world.h"

static int failures = 0;
#define CHECK(x) \
    do { \
        if (!(x)) { std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #x); ++failures; } \
    } while (0)

// [test]
// A world with one enemy straight ahead and no walls.
static World range() {
    World w;
    w.enemies = {{{0, 0.9f, -10}}};
    return w;
}

static void shooting() {
    World w = range();
    w.update({.fire = true}, 0.01f);
    CHECK(w.ammo == World::kMagazine - 1);
    CHECK(w.enemies.size() == 1 && w.enemies[0].health == 1);
    w.update({.fire = true}, 0.01f);  // too soon: fire delay
    CHECK(w.ammo == World::kMagazine - 1);
    w.update({}, World::kFireDelay);
    w.update({.fire = true}, 0.01f);
    CHECK(w.enemies.empty() && w.status() == Status::Won);

    World covered = range();  // known-bad control: a wall in the way must save the enemy
    covered.walls = {Box::around({0, 1.5f, -5}, {2, 1.5f, 0.5f})};
    covered.update({.fire = true}, 0.01f);
    CHECK(covered.enemies[0].health == 2);
}
// [/test]

int main() {
    FixedClock clock;
    CHECK(clock.advance(FixedClock::kStepNs / 2) == 0);
    CHECK(clock.advance(FixedClock::kStepNs / 2 + 1) == 1);
    CHECK(clock.advance(1'000'000'000) == 5);

    const Box wall = Box::around({0, 0, -5}, {1, 1, 1});
    CHECK(rayHit({0, 0, 0}, {0, 0, -1}, wall) == 4.0f);
    CHECK(!rayHit({0, 0, 0}, {0, 0, 1}, wall));
    CHECK(!rayHit({3, 0, 0}, {0, 0, -1}, wall));
    const Box walls[] = {wall};
    glm::vec3 slid = moveAndSlide({0, 0, -3.5f}, {0.4f, 0.4f, 0.4f}, {0.1f, 0, -0.2f}, walls);
    CHECK(slid.x > 0 && slid.z == -3.5f);

    Canvas canvas(8, 8);
    triangle(canvas, {0, 0, 0.5f}, {8, 0, 0.5f}, {0, 8, 0.5f}, 1);
    triangle(canvas, {0, 0, 0.9f}, {8, 0, 0.9f}, {0, 8, 0.9f}, 2);  // farther: hidden
    CHECK(canvas.pixels[0] == 1 && canvas.pixels[63] == 0);

    std::istringstream good("v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvn 0 0 1\nf 1/1/1 2/1/1 3/1/1\n");
    CHECK(loadObj(good).size() == 3);
    bool threw = false;
    std::istringstream bad("v 0 0 0\nf 1/1/1 9/1/1 1/1/1\n");
    try { loadObj(bad); } catch (const std::runtime_error&) { threw = true; }
    CHECK(threw);

    const std::string grid = ".#..."
                             ".#.#."
                             "...#.";
    CHECK(findPath(grid, 5, 0, 4).size() == 8);
    CHECK(findPath(".#.", 3, 0, 2).empty());  // walled off

    shooting();

    World arena;
    arena.reset();
    for (int i = 0; i < 60 * 120 && arena.status() == Status::Playing; ++i) arena.update({}, 1.0f / 60);
    CHECK(arena.status() == Status::Lost);  // standing still gets you caught

    std::printf(failures ? "%d failed\n" : "all passed\n", failures);
    return failures ? 1 : 0;
}
