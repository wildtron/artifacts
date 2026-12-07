#version 450
layout(location = 0) in vec3 inNormal;
layout(location = 1) in vec2 inUv;
layout(location = 0) out vec4 outColour;

// SDL_GPU rules for SPIR-V: fragment samplers in set 2, fragment uniforms in set 3.
layout(set = 2, binding = 0) uniform sampler2D tex;
layout(set = 3, binding = 0) uniform Draw {
    mat4 mvp;
    mat4 model;
    vec4 colour;
    vec4 light;
} draw;

void main() {
    vec4 base = texture(tex, inUv) * draw.colour;
    float sun = max(dot(normalize(inNormal), normalize(vec3(0.4, 1.0, 0.3))), 0.0);
    float shade = mix(1.0, 0.35 + 0.65 * sun, draw.light.x);
    outColour = vec4(base.rgb * shade, base.a);
}
