// Checks 1000 floors, one for each floor of the tower.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>

#include "../src/game.hpp"

// Walk from the first room and count every cell we can reach.
static int count_reachable(const Floor& floor) {
	std::vector<bool> seen(FLOOR_SIZE * FLOOR_SIZE);
	std::vector<glm::ivec2> todo = {
	    {floor.rooms[0].middle_x(), floor.rooms[0].middle_y()}};
	int count = 0;
	while (!todo.empty()) {
		const glm::ivec2 at = todo.back();
		todo.pop_back();
		if (!floor.is_open(at.x, at.y) || seen[at.y * FLOOR_SIZE + at.x]) {
			continue;
		}
		seen[at.y * FLOOR_SIZE + at.x] = true;
		++count;
		for (glm::ivec2 step : {glm::ivec2{1, 0}, {-1, 0}, {0, 1}, {0, -1}}) {
			todo.push_back(at + step);
		}
	}
	return count;
}

//@ stroll
// Push the player around for a minute. They must never be inside rock.
static bool stays_out_of_walls(uint32_t seed) {
	Game game;
	start_floor(game, seed, 1);
	join(game, 0);
	game.boss.hp = 0;  // this test is about walls, not about the boss
	const glm::vec3 start = game.players[0].position;
	float farthest = 0.0f;
	for (int tick = 0; tick < 1800; ++tick) {
		const float angle = std::floor(tick / 45.0f) * 2.4f + seed;
		Input inputs[MAX_PLAYERS];
		inputs[0].move = {std::cos(angle), std::sin(angle)};
		step(game, inputs);
		if (game.number > 1) return true;  // took the stairs: it got far enough

		const glm::vec3 at = game.players[0].position;
		if (!game.floor.is_open(static_cast<int>(at.x / CELL),
		                        static_cast<int>(at.z / CELL))) {
			return false;
		}
		farthest = std::max(farthest, glm::distance(start, at));
	}
	return farthest > 1.0f;  // and they must be able to move at all
}
//@ /stroll

int main() {
	int failures = 0;
	for (uint32_t seed = 0; seed < 1000; ++seed) {
		const Floor floor = make_floor(seed);
		int open = 0;
		for (bool cell : floor.open) open += cell;

		if (count_reachable(floor) != open) {
			std::printf("seed %u: some rooms can't be reached\n", seed);
			++failures;
		}
		if (!stays_out_of_walls(seed)) {
			std::printf("seed %u: walked into a wall, or got stuck\n", seed);
			++failures;
		}
		if (make_floor(seed).open != floor.open) {
			std::printf("seed %u: not the same floor twice\n", seed);
			++failures;
		}
	}
	std::printf("%d problems on 1000 floors\n", failures);
	return failures == 0 ? 0 : 1;
}
