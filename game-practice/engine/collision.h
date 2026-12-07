#pragma once
#include <glm/glm.hpp>
#include <limits>
#include <optional>
#include <span>
#include <utility>

// [aabb]
struct Box {
    glm::vec3 min, max;
    static Box around(glm::vec3 centre, glm::vec3 half) { return {centre - half, centre + half}; }
};

inline bool overlaps(const Box& a, const Box& b) {
    return a.min.x < b.max.x && a.max.x > b.min.x && a.min.y < b.max.y && a.max.y > b.min.y &&
           a.min.z < b.max.z && a.max.z > b.min.z;
}

// Move one axis at a time, so you slide along a wall instead of sticking to it.
// ponytail: tests every wall and assumes a step is shorter than a wall is thick;
// add a grid and swept tests when either stops being true.
inline glm::vec3 moveAndSlide(glm::vec3 pos, glm::vec3 half, glm::vec3 delta,
                              std::span<const Box> walls) {
    for (int axis = 0; axis < 3; ++axis) {
        glm::vec3 next = pos;
        next[axis] += delta[axis];
        bool blocked = false;
        for (const Box& wall : walls) blocked = blocked || overlaps(Box::around(next, half), wall);
        if (!blocked) pos = next;
    }
    return pos;
}
// [/aabb]

// [ray]
// Slab test. Returns the distance along dir to the box, or nothing on a miss.
inline std::optional<float> rayHit(glm::vec3 origin, glm::vec3 dir, const Box& box) {
    float enter = 0.0f, leave = std::numeric_limits<float>::max();
    for (int axis = 0; axis < 3; ++axis) {
        if (dir[axis] == 0.0f) {
            if (origin[axis] < box.min[axis] || origin[axis] > box.max[axis]) return std::nullopt;
            continue;
        }
        float t0 = (box.min[axis] - origin[axis]) / dir[axis];
        float t1 = (box.max[axis] - origin[axis]) / dir[axis];
        if (t0 > t1) std::swap(t0, t1);
        enter = glm::max(enter, t0);
        leave = glm::min(leave, t1);
        if (enter > leave) return std::nullopt;
    }
    return enter;
}
// [/ray]
