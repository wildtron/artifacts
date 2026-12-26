// The rules of the game. No SDL in here: the server runs this file.
#pragma once

#include <glm/glm.hpp>

#include "floor.hpp"

constexpr float TICK = 1.0f / 30.0f;  // the game moves 30 times a second
constexpr int MAX_PLAYERS = 4;
constexpr int PLAYER_HP = 100;
constexpr int BOSS_HP = 100;

// What a player wants to do.
struct Input {
	glm::vec2 move{0.0f};  // direction on the floor: x and z
	bool attack = false;
};

struct Player {
	bool here = false;  // is someone playing in this place?
	glm::vec3 position{0.0f};
	float facing = 0.0f;  // which way they look, in radians
	int hp = PLAYER_HP;
	float cooldown = 0.0f;  // seconds until they can hit again
};

enum class BossState { chase, windup, rest };

struct Boss {
	glm::vec3 position{0.0f};
	int hp = BOSS_HP;
	BossState state = BossState::chase;
	float timer = 0.0f;  // seconds left in windup or rest
};

struct Game {
	uint32_t seed = 0;  // picks the whole tower
	int number = 1;     // which floor we are on
	Floor floor;
	Player players[MAX_PLAYERS];
	Boss boss;
};

void start_floor(Game& game, uint32_t seed, int number);
void join(Game& game, int id);
// inputs has one entry for each player
void step(Game& game, const Input (&inputs)[MAX_PLAYERS]);
