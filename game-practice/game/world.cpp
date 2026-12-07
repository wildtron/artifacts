#include "game/world.h"

#include <algorithm>

Box enemyBox(const Enemy& enemy) { return Box::around(enemy.position, {0.4f, 0.9f, 0.4f}); }

void World::reset() {
    *this = World{};
    // An arena 30 x 30 with four pillars.
    walls = {Box::around({0, 1.5f, -15}, {15, 1.5f, 0.5f}), Box::around({0, 1.5f, 15}, {15, 1.5f, 0.5f}),
             Box::around({-15, 1.5f, 0}, {0.5f, 1.5f, 15}), Box::around({15, 1.5f, 0}, {0.5f, 1.5f, 15})};
    for (float x : {-6.0f, 6.0f})
        for (float z : {-6.0f, 6.0f}) walls.push_back(Box::around({x, 1.5f, z}, {1, 1.5f, 1}));
    for (glm::vec2 p : {glm::vec2{0, -12}, {-11, -9}, {11, -9}, {-12, 8}, {12, 8}})
        enemies.push_back({{p.x, 0.9f, p.y}});
}

Status World::status() const {
    if (health <= 0) return Status::Lost;
    return enemies.empty() ? Status::Won : Status::Playing;
}

void World::update(const Command& command, float dt) {
    events.clear();
    if (status() != Status::Playing) return;

    // [move]
    glm::vec3 ahead{glm::sin(player.yaw), 0, -glm::cos(player.yaw)};  // ignore pitch: no flying
    glm::vec3 wish = ahead * command.forward + player.right() * command.strafe;
    if (glm::length(wish) > 1) wish = glm::normalize(wish);  // diagonals are not faster
    player.position = moveAndSlide(player.position, {0.3f, 0.8f, 0.3f}, wish * 5.0f * dt, walls);
    // [/move]

    // [shoot]
    cooldown = std::max(0.0f, cooldown - dt);
    if (reloading > 0) {
        reloading -= dt;
        if (reloading <= 0) ammo = kMagazine;
    } else if (command.reload && ammo < kMagazine) {
        reloading = kReloadTime;
    } else if (command.fire && cooldown == 0 && ammo > 0) {
        --ammo;
        cooldown = kFireDelay;
        events.push_back(Event::Shot);
        // Hitscan: the nearest thing on the ray wins, so walls give cover.
        float nearest = 100.0f;
        for (const Box& wall : walls)
            if (auto t = rayHit(player.position, player.forward(), wall)) nearest = std::min(nearest, *t);
        Enemy* target = nullptr;
        for (Enemy& enemy : enemies)
            if (auto t = rayHit(player.position, player.forward(), enemyBox(enemy)); t && *t < nearest) {
                nearest = *t;
                target = &enemy;
            }
        if (target) {
            --target->health;
            events.push_back(target->health > 0 ? Event::Hit : Event::Kill);
        }
    }
    std::erase_if(enemies, [](const Enemy& e) { return e.health <= 0; });
    // [/shoot]

    // [enemy]
    // ponytail: enemies walk straight at you and slide on walls; A* on a grid when they get stuck.
    for (Enemy& enemy : enemies) {
        glm::vec3 to = player.position - enemy.position;
        to.y = 0;
        float distance = glm::length(to);
        if (distance > 1.2f) {
            enemy.position = moveAndSlide(enemy.position, {0.4f, 0.9f, 0.4f},
                                          to / distance * 2.0f * dt, walls);
        } else if (health > 0) {
            health = std::max(0, health - 1);  // 60 damage a second per enemy touching you
            if (health % 10 == 0) events.push_back(Event::Hurt);
        }
    }
    // [/enemy]
}
