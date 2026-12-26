#include "game.hpp"

#include <algorithm>
#include <cmath>

constexpr float WALK_SPEED = 5.0f;  // metres a second

void start_floor(Game& game, uint32_t seed, int number) {
	game.seed = seed;
	game.number = number;
	game.floor = make_floor(seed + static_cast<uint32_t>(number));
	game.boss = Boss{};
	game.boss.position = room_centre(game.floor.rooms.back());
	for (int id = 0; id < MAX_PLAYERS; ++id) {
		if (game.players[id].here) join(game, id);
	}
}

// Puts a player at the start of the floor with full health.
void join(Game& game, int id) {
	Player player;
	player.here = true;
	player.position = room_centre(game.floor.rooms.front());
	player.position.x += static_cast<float>(id) - 1.5f;  // side by side
	game.players[id] = player;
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
static void step_player(Game& game, Player& player, const Input& input) {
	constexpr float REACH = 2.5f;
	constexpr int DAMAGE = 10;

	glm::vec2 move = input.move;
	const float length = glm::length(move);
	if (length > 1.0f) {
		move /= length;  // W and D together must not be faster than W alone
	}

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
static Player* nearest_player(Game& game) {
	Player* nearest = nullptr;
	float best = 1e9f;
	for (Player& player : game.players) {
		const float d = glm::distance(player.position, game.boss.position);
		if (player.here && d < best) {
			best = d;
			nearest = &player;
		}
	}
	return nearest;
}

static void step_boss(Game& game) {
	constexpr float SIGHT = 10.0f;  // it wakes up when you are this near
	constexpr float REACH = 2.5f;
	constexpr float SPEED = 3.0f;  // slower than you, so you can run
	constexpr int DAMAGE = 25;

	Boss& boss = game.boss;
	Player* target = nearest_player(game);
	if (!target) return;
	const glm::vec3 gap = target->position - boss.position;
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
				if (distance < REACH) target->hp -= DAMAGE;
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
void step(Game& game, const Input (&inputs)[MAX_PLAYERS]) {
	for (int id = 0; id < MAX_PLAYERS; ++id) {
		if (game.players[id].here) {
			step_player(game, game.players[id], inputs[id]);
			if (game.players[id].hp <= 0) join(game, id);  // back to the start
		}
	}

	if (game.boss.hp > 0) {
		step_boss(game);
		return;
	}

	// The boss is dead. The first player on the stairs takes everyone up.
	const glm::vec3 stairs = room_centre(game.floor.rooms.back());
	for (const Player& player : game.players) {
		if (player.here && glm::distance(player.position, stairs) < 1.0f) {
			start_floor(game, game.seed, game.number + 1);
			return;
		}
	}
}
//@ /step
