// Reads a .gltf file. Knows nothing about the GPU.
#pragma once

#include <string>
#include <vector>

// One corner of a triangle, exactly as the GPU will read it.
struct Vertex {
	float x, y, z;     // where it is
	float nx, ny, nz;  // which way the surface faces
	float u, v;        // which spot of the picture belongs here
};

struct Model {
	std::vector<Vertex> vertices;
	std::string picture;  // path of its .png, or empty
};

// Loads the model, makes it `height` metres tall and stands it on y = 0.
// On failure it logs why and returns a model with no vertices.
Model load_model(const std::string& path, float height);
