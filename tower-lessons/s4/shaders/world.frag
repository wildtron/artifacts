#version 450

layout(location = 0) in vec3 in_normal;
layout(location = 1) in vec2 in_uv;
layout(location = 0) out vec4 pixel;

layout(set = 2, binding = 0) uniform sampler2D picture;

layout(set = 3, binding = 0) uniform Light {
	vec4 tint;
};

void main() {
	const vec3 to_sun = normalize(vec3(0.4, 1.0, 0.6));

	// 1 when the surface faces the sun, 0 when it is side-on or turned away
	float sun = max(dot(normalize(in_normal), to_sun), 0.0);
	float light = 0.35 + 0.65 * sun;  // 0.35 so the shadow side isn't black

	vec3 color = texture(picture, in_uv).rgb * tint.rgb;
	pixel = vec4(color * light, 1.0);
}
