#pragma once
#include <glm/glm.hpp>
#include <istream>
#include <vector>

struct Vertex {
    glm::vec3 position;
    glm::vec3 normal;
    glm::vec2 uv;
};

// Triangulated OBJ with v, vt, vn and f v/vt/vn. Throws std::runtime_error on bad input.
std::vector<Vertex> loadObj(std::istream& in);
