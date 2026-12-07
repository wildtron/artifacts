#pragma once
#include <cstdint>

// [clock]
// Turns uneven frame times into whole fixed steps.
struct FixedClock {
    static constexpr std::uint64_t kStepNs = 1'000'000'000 / 60;
    static constexpr float kStep = 1.0f / 60.0f;
    std::uint64_t bank = 0;

    // Add the real time that passed; returns how many updates to run now.
    int advance(std::uint64_t elapsedNs) {
        bank += elapsedNs;
        if (bank > 5 * kStepNs) bank = 5 * kStepNs;  // after a stall, drop time
        int steps = static_cast<int>(bank / kStepNs);
        bank %= kStepNs;
        return steps;
    }
};
// [/clock]
