#version 450

layout(location = 0) out vec3 out_color;

const vec2 points[3] = vec2[](
	vec2( 0.0,  0.5),   // top
	vec2(-0.5, -0.5),   // bottom left
	vec2( 0.5, -0.5)    // bottom right
);

const vec3 colors[3] = vec3[](
	vec3(1.0, 0.2, 0.2),
	vec3(0.2, 1.0, 0.2),
	vec3(0.3, 0.4, 1.0)
);

void main() {
	gl_Position = vec4(points[gl_VertexIndex], 0.0, 1.0);
	out_color = colors[gl_VertexIndex];
}
