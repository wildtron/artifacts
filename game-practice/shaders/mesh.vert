#version 460
layout(location = 0) in vec3 inPosition;
layout(location = 1) in vec3 inNormal;
layout(location = 2) in vec2 inUv;

layout(location = 0) out vec3 outNormal;
layout(location = 1) out vec2 outUv;

// SDL_GPU rule for SPIR-V: vertex uniform buffers live in set 1.
layout(set = 1, binding = 0) uniform Draw {
    mat4 mvp;
    mat4 model;
    vec4 colour;
    vec4 light;  // x = 1 for lit 3D, 0 for flat 2D
} draw;

void main() {
    outNormal = mat3(draw.model) * inNormal;  // fine while scales are along the cube's own axes
    outUv = inUv;
    gl_Position = draw.mvp * vec4(inPosition, 1.0);
}
