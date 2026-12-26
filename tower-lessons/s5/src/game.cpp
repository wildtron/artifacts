#include "game.hpp"

#include <cmath>

constexpr float WALK_SPEED = 5.0f;  // metres a second

//@ start
void start_floor(Game& game, uint32_t seed) {
	game.seed = seed;
	game.floor = make_floor(seed);
	game.player.position = room_centre(game.floor.rooms.front());
}
//@ /start

void step(Game& game, const Input& input) {
	glm::vec2 move = input.move;
	const float length = glm::length(move);
	if (length > 1.0f) {
		move /= length;  // W and D together must not be faster than W alone
	}

	Player& player = game.player;
	player.position.x += move.x * WALK_SPEED * TICK;
	player.position.z += move.y * WALK_SPEED * TICK;
	if (length > 0.0f) {
		player.facing = std::atan2(move.x, move.y);
	}
}
