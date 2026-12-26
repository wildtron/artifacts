#version 450

layout(location = 0) in vec3 in_position;
layout(location = 1) in vec3 in_normal;
layout(location = 2) in vec2 in_uv;

layout(location = 0) out vec3 out_normal;
layout(location = 1) out vec2 out_uv;

layout(set = 1, binding = 0) uniform Draw {
	mat4 mvp;
	mat4 model;
};

void main() {
	gl_Position = mvp * vec4(in_position, 1.0);
	out_normal = mat3(model) * in_normal;  // turn the arrow with the object
	out_uv = in_uv;
}
