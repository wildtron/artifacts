// Plays the boss fight without a window.
#include <cstdio>

#include "../src/game.hpp"

static int failures = 0;
static void check(bool ok, const char* what) {
	std::printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
	failures += !ok;
}

int main() {
	Game game;
	Input nothing[MAX_PLAYERS], attack[MAX_PLAYERS];
	attack[0].attack = true;

	start_floor(game, 1, 1);
	join(game, 0);
	step(game, attack);
	check(game.boss.hp == BOSS_HP, "you can't hit the boss from far away");

	game.players[0].position = game.boss.position + glm::vec3(1.5f, 0.0f, 0.0f);
	for (int i = 0; i < 30; ++i) step(game, nothing);
	check(game.players[0].hp < PLAYER_HP, "the boss hits you if you stand still");

	for (int i = 0; i < 300 && game.players[0].hp > 0 && game.boss.hp > 0; ++i) {
		game.players[0].hp = PLAYER_HP;
		step(game, attack);
	}
	check(game.boss.hp == 0, "ten hits kill the boss");
	check(game.number == 1, "you stay on floor 1 until you take the stairs");

	game.players[0].position = room_centre(game.floor.rooms.back());
	step(game, nothing);
	check(game.number == 2, "the stairs go to floor 2");
	check(game.boss.hp == BOSS_HP, "floor 2 has a new boss");

	game.players[0].hp = 0;
	step(game, nothing);
	check(game.number == 2 && game.players[0].hp == PLAYER_HP,
	      "dying puts you back at the start");
	return failures == 0 ? 0 : 1;
}
