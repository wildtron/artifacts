// One floor of the tower, made from a number. No SDL in here.
#pragma once

#include <glm/glm.hpp>

#include <array>
#include <cstdint>
#include <vector>

constexpr int FLOOR_SIZE = 40;    // cells along each side
constexpr float CELL = 2.0f;      // metres for each cell

struct Room {
	int x, y, width, height;
	int middle_x() const { return x + width / 2; }
	int middle_y() const { return y + height / 2; }
};

struct Floor {
	std::array<bool, FLOOR_SIZE * FLOOR_SIZE> open{};  // false = solid rock
	std::vector<Room> rooms;

	bool is_open(int x, int y) const {
		return x >= 0 && y >= 0 && x < FLOOR_SIZE && y < FLOOR_SIZE &&
		       open[y * FLOOR_SIZE + x];
	}
};

// The same seed always gives the same floor.
Floor make_floor(uint32_t seed);

// The middle of a room, in metres.
glm::vec3 room_centre(const Room& room);
