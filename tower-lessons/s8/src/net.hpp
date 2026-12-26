// The messages between the server and the players' games.
#pragma once

#include <type_traits>

#include "game.hpp"

constexpr int PORT = 27020;

// Player -> server, every tick: just an Input (what I want to do).

// Server -> player, every tick: how the world looks now. The floor itself isn't
// in here. Seed and number are enough, because both sides run make_floor().
struct Snapshot {
	uint32_t seed = 0;
	int number = 0;
	int you = 0;  // which of the players is you
	Player players[MAX_PLAYERS];
	Boss boss;
};

// We send the raw bytes. That's only safe for plain data like this, and only
// while both programs come from the same build for the same kind of computer.
static_assert(std::is_trivially_copyable_v<Input>);
static_assert(std::is_trivially_copyable_v<Snapshot>);
