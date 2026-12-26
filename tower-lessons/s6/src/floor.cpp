#include "floor.hpp"

#include <algorithm>
#include <random>

static void dig(Floor& floor, int x, int y) {
	floor.open[y * FLOOR_SIZE + x] = true;
}

// Leave at least one cell of rock between two rooms.
static bool touches(const Room& a, const Room& b) {
	return a.x <= b.x + b.width && b.x <= a.x + a.width &&
	       a.y <= b.y + b.height && b.y <= a.y + a.height;
}

Floor make_floor(uint32_t seed) {
	Floor floor;
	std::mt19937 random(seed);
	// Not std::uniform_int_distribution: it may differ between compilers.
	auto roll = [&](int low, int high) {
		return low + static_cast<int>(random() % (high - low + 1));
	};

	// 1. Throw rooms at the map. Keep the ones that don't touch another.
	while (floor.rooms.size() < 8) {
		Room room{};
		room.width = roll(4, 8);
		room.height = roll(4, 8);
		room.x = roll(1, FLOOR_SIZE - room.width - 1);
		room.y = roll(1, FLOOR_SIZE - room.height - 1);

		const bool bad = std::any_of(
		    floor.rooms.begin(), floor.rooms.end(),
		    [&](const Room& other) { return touches(room, other); });
		if (bad) continue;

		for (int y = room.y; y < room.y + room.height; ++y) {
			for (int x = room.x; x < room.x + room.width; ++x) {
				dig(floor, x, y);
			}
		}
		floor.rooms.push_back(room);
	}

	// 2. Dig from each room to the next: first sideways, then up or down.
	for (size_t i = 1; i < floor.rooms.size(); ++i) {
		int x = floor.rooms[i - 1].middle_x();
		int y = floor.rooms[i - 1].middle_y();
		const int to_x = floor.rooms[i].middle_x();
		const int to_y = floor.rooms[i].middle_y();
		while (x != to_x) {
			x += x < to_x ? 1 : -1;
			dig(floor, x, y);
		}
		while (y != to_y) {
			y += y < to_y ? 1 : -1;
			dig(floor, x, y);
		}
	}
	return floor;
}

glm::vec3 room_centre(const Room& room) {
	return {(room.middle_x() + 0.5f) * CELL, 0.0f,
	        (room.middle_y() + 0.5f) * CELL};
}
