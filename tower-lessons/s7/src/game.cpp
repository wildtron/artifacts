#include "game.hpp"

#include <algorithm>
#include <cmath>

constexpr float WALK_SPEED = 5.0f;  // metres a second

void start_floor(Game& game, uint32_t seed, int number) {
	game.seed = seed;
	game.number = number;
	game.floor = make_floor(seed + static_cast<uint32_t>(number));
	game.player = Player{};
	game.player.position = room_centre(game.floor.rooms.front());
	game.boss = Boss{};
	game.boss.position = room_centre(game.floor.rooms.back());
}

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

//@ player
static void step_player(Game& game, const Input& input) {
	constexpr float REACH = 2.5f;
	constexpr int DAMAGE = 10;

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

	player.cooldown = std::max(player.cooldown - TICK, 0.0f);
	if (input.attack && player.cooldown == 0.0f) {
		player.cooldown = 0.4f;
		if (glm::distance(player.position, game.boss.position) < REACH) {
			game.boss.hp = std::max(game.boss.hp - DAMAGE, 0);
		}
	}
}
//@ /player

//@ boss
static void step_boss(Game& game) {
	constexpr float SIGHT = 10.0f;  // it wakes up when you are this near
	constexpr float REACH = 2.5f;
	constexpr float SPEED = 3.0f;  // slower than you, so you can run
	constexpr int DAMAGE = 25;

	Boss& boss = game.boss;
	Player& player = game.player;
	const glm::vec3 gap = player.position - boss.position;
	const float distance = glm::length(gap);
	boss.timer = std::max(boss.timer - TICK, 0.0f);

	switch (boss.state) {
		case BossState::chase:
			if (distance < REACH * 0.8f) {
				boss.state = BossState::windup;
				boss.timer = 0.6f;  // your chance to step away
			} else if (distance < SIGHT) {
				walk(game.floor, boss.position,
				     glm::vec2(gap.x, gap.z) / distance * SPEED * TICK);
			}
			break;
		case BossState::windup:
			if (boss.timer == 0.0f) {
				if (distance < REACH) player.hp -= DAMAGE;
				boss.state = BossState::rest;
				boss.timer = 1.0f;  // your chance to hit back
			}
			break;
		case BossState::rest:
			if (boss.timer == 0.0f) boss.state = BossState::chase;
			break;
	}
}
//@ /boss

//@ step
void step(Game& game, const Input& input) {
	step_player(game, input);

	if (game.boss.hp > 0) {
		step_boss(game);
	} else {
		// The boss is dead: its room now has stairs in the middle.
		const glm::vec3 stairs = room_centre(game.floor.rooms.back());
		if (glm::distance(game.player.position, stairs) < 1.0f) {
			start_floor(game, game.seed, game.number + 1);
		}
	}

	if (game.player.hp <= 0) {
		start_floor(game, game.seed, game.number);  // try this floor again
	}
}
//@ /step
