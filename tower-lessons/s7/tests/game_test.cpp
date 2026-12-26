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
	Input nothing, attack;
	attack.attack = true;

	start_floor(game, 1, 1);
	step(game, attack);
	check(game.boss.hp == BOSS_HP, "you can't hit the boss from far away");

	game.player.position = game.boss.position + glm::vec3(1.5f, 0.0f, 0.0f);
	for (int i = 0; i < 30; ++i) step(game, nothing);
	check(game.player.hp < PLAYER_HP, "the boss hits you if you stand still");

	for (int i = 0; i < 300 && game.player.hp > 0 && game.boss.hp > 0; ++i) {
		game.player.hp = PLAYER_HP;
		step(game, attack);
	}
	check(game.boss.hp == 0, "ten hits kill the boss");
	check(game.number == 1, "you stay on floor 1 until you take the stairs");

	game.player.position = room_centre(game.floor.rooms.back());
	step(game, nothing);
	check(game.number == 2, "the stairs go to floor 2");
	check(game.boss.hp == BOSS_HP, "floor 2 has a new boss");

	game.player.hp = 0;
	step(game, nothing);
	check(game.number == 2 && game.player.hp == PLAYER_HP,
	      "dying starts the same floor again");
	return failures == 0 ? 0 : 1;
}
