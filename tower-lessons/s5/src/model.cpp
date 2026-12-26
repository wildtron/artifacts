#include "model.hpp"

#include <SDL3/SDL_log.h>

#define CGLTF_IMPLEMENTATION
#include <cgltf.h>

#include <algorithm>
#include <glm/glm.hpp>
#include <glm/gtc/type_ptr.hpp>

// A primitive is a piece of the model that uses one material.
static void add_primitive(const cgltf_primitive& primitive,
                          const glm::mat4& place, Model& model) {
	const cgltf_accessor* positions = nullptr;
	const cgltf_accessor* normals = nullptr;
	const cgltf_accessor* uvs = nullptr;
	for (size_t i = 0; i < primitive.attributes_count; ++i) {
		const cgltf_attribute& a = primitive.attributes[i];
		if (a.type == cgltf_attribute_type_position) positions = a.data;
		if (a.type == cgltf_attribute_type_normal) normals = a.data;
		if (a.type == cgltf_attribute_type_texcoord && a.index == 0) uvs = a.data;
	}
	if (!positions || primitive.type != cgltf_primitive_type_triangles) return;

	// Indices say "use corner 5 again", so corners aren't stored twice.
	const cgltf_accessor* indices = primitive.indices;
	const size_t count = indices ? indices->count : positions->count;
	for (size_t i = 0; i < count; ++i) {
		const size_t at = indices ? cgltf_accessor_read_index(indices, i) : i;
		glm::vec3 p{0.0f}, n{0.0f, 1.0f, 0.0f};
		glm::vec2 uv{0.0f};
		cgltf_accessor_read_float(positions, at, &p.x, 3);
		if (normals) cgltf_accessor_read_float(normals, at, &n.x, 3);
		if (uvs) cgltf_accessor_read_float(uvs, at, &uv.x, 2);

		p = glm::vec3(place * glm::vec4(p, 1.0f));
		n = glm::normalize(glm::mat3(place) * n);
		model.vertices.push_back({p.x, p.y, p.z, n.x, n.y, n.z, uv.x, uv.y});
	}
}

Model load_model(const std::string& path, float height) {
	Model model;
	cgltf_options options{};
	cgltf_data* data = nullptr;

	// 1. Read the .gltf, then the .bin next to it, then check both.
	if (cgltf_parse_file(&options, path.c_str(), &data) != cgltf_result_success ||
	    cgltf_load_buffers(&options, data, path.c_str()) != cgltf_result_success ||
	    cgltf_validate(data) != cgltf_result_success) {
		SDL_Log("Can't load model %s", path.c_str());
		cgltf_free(data);
		return model;
	}

	// 2. A node places a mesh in the scene. Collect all their triangles.
	for (size_t i = 0; i < data->nodes_count; ++i) {
		const cgltf_node& node = data->nodes[i];
		if (!node.mesh) continue;
		glm::mat4 place;
		cgltf_node_transform_world(&node, glm::value_ptr(place));
		for (size_t j = 0; j < node.mesh->primitives_count; ++j) {
			add_primitive(node.mesh->primitives[j], place, model);
		}
	}

	// 3. The picture sits next to the .gltf. We use only the first one.
	if (data->images_count > 0 && data->images[0].uri) {
		model.picture =
		    path.substr(0, path.find_last_of('/') + 1) + data->images[0].uri;
	}
	cgltf_free(data);

	if (model.vertices.empty()) {
		SDL_Log("No triangles in %s", path.c_str());
		return model;
	}

	// 4. Find the box around the model, then scale and move it.
	glm::vec3 low{1e9f}, high{-1e9f};
	for (const Vertex& v : model.vertices) {
		low = glm::min(low, glm::vec3(v.x, v.y, v.z));
		high = glm::max(high, glm::vec3(v.x, v.y, v.z));
	}
	const float scale = height / std::max(high.y - low.y, 0.001f);
	const glm::vec3 middle = (low + high) * 0.5f;
	for (Vertex& v : model.vertices) {
		v.x = (v.x - middle.x) * scale;
		v.y = (v.y - low.y) * scale;
		v.z = (v.z - middle.z) * scale;
	}
	return model;
}
