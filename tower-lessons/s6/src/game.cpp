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

//@ can_stand
constexpr float PLAYER_RADIUS = 0.4f;

// The player takes up a small square. All 4 of its corners must be on open floor.
static bool can_stand(const Floor& floor, glm::vec3 at) {
	for (float dx : {-PLAYER_RADIUS, PLAYER_RADIUS}) {
		for (float dz : {-PLAYER_RADIUS, PLAYER_RADIUS}) {
			const int x = static_cast<int>(std::floor((at.x + dx) / CELL));
			const int y = static_cast<int>(std::floor((at.z + dz) / CELL));
			if (!floor.is_open(x, y)) return false;
		}
	}
	return true;
}

// Try x and z apart. If one is blocked, the other still moves: you slide.
static void walk(const Floor& floor, glm::vec3& position, glm::vec2 distance) {
	glm::vec3 next = position;
	next.x += distance.x;
	if (can_stand(floor, next)) position = next;

	next = position;
	next.z += distance.y;
	if (can_stand(floor, next)) position = next;
}
//@ /can_stand

void step(Game& game, const Input& input) {
	glm::vec2 move = input.move;
	const float length = glm::length(move);
	if (length > 1.0f) {
		move /= length;  // W and D together must not be faster than W alone
	}

	Player& player = game.player;
	walk(game.floor, player.position, move * WALK_SPEED * TICK);
	if (length > 0.0f) {
		player.facing = std::atan2(move.x, move.y);
	}
}
