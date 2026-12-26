// The rules of the game. No SDL in here: later a server will run this file.
#pragma once

#include <glm/glm.hpp>

constexpr float TICK = 1.0f / 30.0f;  // the game moves 30 times a second

// What a player wants to do.
struct Input {
	glm::vec2 move{0.0f};  // direction on the floor: x and z
};

struct Player {
	glm::vec3 position{0.0f};
	float facing = 0.0f;  // which way they look, in radians
};

struct Game {
	Player player;
};

void step(Game& game, const Input& input);
