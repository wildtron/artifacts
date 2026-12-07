#include "engine/obj.h"

#include <cstdio>
#include <sstream>
#include <stdexcept>
#include <string>

// [obj]
std::vector<Vertex> loadObj(std::istream& in) {
    std::vector<glm::vec3> positions, normals;
    std::vector<glm::vec2> uvs;
    std::vector<Vertex> out;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream words(line);
        std::string kind;
        words >> kind;
        if (kind == "v" || kind == "vn") {
            glm::vec3 v{};
            if (!(words >> v.x >> v.y >> v.z)) throw std::runtime_error("obj: bad line: " + line);
            (kind == "v" ? positions : normals).push_back(v);
        } else if (kind == "vt") {
            glm::vec2 t{};
            if (!(words >> t.x >> t.y)) throw std::runtime_error("obj: bad line: " + line);
            uvs.push_back({t.x, 1.0f - t.y});  // OBJ counts v from the bottom, textures from the top
        } else if (kind == "f") {
            std::string corner;
            int corners = 0;
            while (words >> corner) {
                int p = 0, t = 0, n = 0;
                if (std::sscanf(corner.c_str(), "%d/%d/%d", &p, &t, &n) != 3 || p < 1 || t < 1 ||
                    n < 1 || p > static_cast<int>(positions.size()) ||
                    t > static_cast<int>(uvs.size()) || n > static_cast<int>(normals.size()))
                    throw std::runtime_error("obj: bad face: " + line);
                out.push_back({positions[p - 1], normals[n - 1], uvs[t - 1]});
                ++corners;
            }
            if (corners != 3) throw std::runtime_error("obj: triangulate on export: " + line);
        }
    }
    return out;
}
// [/obj]
