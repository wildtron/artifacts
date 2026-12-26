#version 450

layout(location = 0) in vec3 in_position;
layout(location = 1) in vec3 in_color;

layout(location = 0) out vec3 out_color;

layout(set = 1, binding = 0) uniform Draw {
	mat4 mvp;
	vec4 tint;
};

void main() {
	gl_Position = mvp * vec4(in_position, 1.0);
	out_color = in_color * tint.rgb;
}
