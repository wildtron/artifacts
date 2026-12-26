// Checks 1000 floors, one for each floor of the tower.
#include <cstdio>
#include <vector>

#include "../src/floor.hpp"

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
		if (make_floor(seed).open != floor.open) {
			std::printf("seed %u: not the same floor twice\n", seed);
			++failures;
		}
	}
	std::printf("%d problems on 1000 floors\n", failures);
	return failures == 0 ? 0 : 1;
}
