#pragma once
#include <vector>

#include "engine/camera.h"
#include "engine/collision.h"

// [state]
struct Enemy {
    glm::vec3 position;
    int health = 2;
};

// What the player wants this step. The world never sees keys or a mouse.
struct Command {
    float forward = 0, strafe = 0;  // -1..1
    bool fire = false, reload = false;
};

enum class Event { Shot, Hit, Kill, Hurt };
enum class Status { Playing, Won, Lost };

struct World {
    static constexpr int kMagazine = 8;
    static constexpr float kReloadTime = 1.2f, kFireDelay = 0.25f;

    Camera player;
    std::vector<Enemy> enemies;
    std::vector<Box> walls;
    std::vector<Event> events;  // filled by update(), read by sound and effects
    int health = 100;
    int ammo = kMagazine;
    float cooldown = 0, reloading = 0;

    void reset();
    void update(const Command& command, float dt);
    Status status() const;
};

Box enemyBox(const Enemy& enemy);
// [/state]
