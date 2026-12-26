
#define SDL_MAIN_USE_CALLBACKS

#include <SDL3/SDL.h>
#include <SDL3/SDL_error.h>
#include <SDL3/SDL_events.h>
#include <SDL3/SDL_gpu.h>
#include <SDL3/SDL_init.h>
#include <SDL3/SDL_log.h>
#include <SDL3/SDL_main.h>
#include <SDL3/SDL_timer.h>
#include <SDL3/SDL_video.h>

#include <glm/glm.hpp>
#include <glm/gtc/matrix_transform.hpp>

#include <algorithm>
#include <cmath>
#include <memory>
#include <string>
#include <vector>

#include "game.hpp"

#define DEBUG_MODE 1

constexpr SDL_GPUTextureFormat DEPTH_FORMAT = SDL_GPU_TEXTUREFORMAT_D32_FLOAT;

struct SDL_Deleter {
	void operator()(SDL_Window* w) const {
		if (w) {
			SDL_DestroyWindow(w);
		}
	}
	void operator()(SDL_GPUDevice* r) const {
		if (r) {
			SDL_DestroyGPUDevice(r);
		}
	}
};

//@ vertex
// One corner of a triangle, exactly as the GPU will read it.
struct Vertex {
	float x, y, z;
	float r, g, b;
};
//@ /vertex

//@ uniform
// Must match the "Draw" block in world.vert, field by field.
struct DrawUniform {
	glm::mat4 mvp;
	glm::vec4 tint;
};
//@ /uniform

using WindowPtr = std::unique_ptr<SDL_Window, SDL_Deleter>;
using GPUDevicePtr = std::unique_ptr<SDL_GPUDevice, SDL_Deleter>;

//@ appstate
struct AppState {
	GPUDevicePtr gpu;
	WindowPtr window;
	SDL_GPUGraphicsPipeline* pipeline = nullptr;
	SDL_GPUBuffer* vertex_buffer = nullptr;
	Uint32 vertex_count = 0;
	SDL_GPUTexture* depth = nullptr;
	Uint32 depth_width = 0, depth_height = 0;

	~AppState() {
		if (gpu) {
			SDL_ReleaseGPUTexture(gpu.get(), depth);
			SDL_ReleaseGPUBuffer(gpu.get(), vertex_buffer);
			SDL_ReleaseGPUGraphicsPipeline(gpu.get(), pipeline);
		}
		if (gpu && window) {
			SDL_ReleaseWindowFromGPUDevice(gpu.get(), window.get());
		}
	}
//@ /appstate

	Game game;      // the newest tick
	Game previous;  // the tick before it
	float bank = 0.0f;  // seconds we still have to play out
	uint64_t last_ticks = 0;

	float yaw = 0.0f;    // camera: left and right, in radians
	float pitch = 0.7f;  // camera: how far it looks down
};

//@ load_shader
// Reads build/debug/shaders/<name>.spv and hands it to the GPU.
SDL_GPUShader* load_shader(SDL_GPUDevice* gpu, const std::string& name,
                           SDL_GPUShaderStage stage,
                           Uint32 uniform_buffers = 0) {
	const std::string path =
	    std::string(SDL_GetBasePath()) + "shaders/" + name + ".spv";

	size_t size = 0;
	void* code = SDL_LoadFile(path.c_str(), &size);
	if (!code) {
		SDL_Log("Can't read %s: %s", path.c_str(), SDL_GetError());
		return nullptr;
	}

	SDL_GPUShaderCreateInfo info{};
	info.code = static_cast<const Uint8*>(code);
	info.code_size = size;
	info.entrypoint = "main";
	info.format = SDL_GPU_SHADERFORMAT_SPIRV;
	info.stage = stage;
	info.num_uniform_buffers = uniform_buffers;

	SDL_GPUShader* shader = SDL_CreateGPUShader(gpu, &info);
	SDL_free(code);
	if (!shader) {
		SDL_Log("Shader %s failed: %s", name.c_str(), SDL_GetError());
	}
	return shader;
}
//@ /load_shader

//@ pipeline
SDL_GPUGraphicsPipeline* create_pipeline(SDL_GPUDevice* gpu,
                                         SDL_Window* window) {
	SDL_GPUShader* vert =
	    load_shader(gpu, "world.vert", SDL_GPU_SHADERSTAGE_VERTEX, 1);
	SDL_GPUShader* frag =
	    load_shader(gpu, "world.frag", SDL_GPU_SHADERSTAGE_FRAGMENT);

	SDL_GPUGraphicsPipeline* pipeline = nullptr;
	if (vert && frag) {
		// The pipeline must know what kind of picture it draws into: the window's.
		SDL_GPUColorTargetDescription color{};
		color.format = SDL_GetGPUSwapchainTextureFormat(gpu, window);

//@ layout
		// How far apart the vertices are in the buffer.
		SDL_GPUVertexBufferDescription buffer{};
		buffer.slot = 0;
		buffer.pitch = sizeof(Vertex);
		buffer.input_rate = SDL_GPU_VERTEXINPUTRATE_VERTEX;

		// Where each shader input sits inside one Vertex.
		SDL_GPUVertexAttribute attributes[2]{};
		attributes[0].location = 0;  // in_position
		attributes[0].format = SDL_GPU_VERTEXELEMENTFORMAT_FLOAT3;
		attributes[0].offset = offsetof(Vertex, x);
		attributes[1].location = 1;  // in_color
		attributes[1].format = SDL_GPU_VERTEXELEMENTFORMAT_FLOAT3;
		attributes[1].offset = offsetof(Vertex, r);

		SDL_GPUGraphicsPipelineCreateInfo info{};
		info.vertex_input_state.num_vertex_buffers = 1;
		info.vertex_input_state.vertex_buffer_descriptions = &buffer;
		info.vertex_input_state.num_vertex_attributes = 2;
		info.vertex_input_state.vertex_attributes = attributes;
//@ /layout
		info.vertex_shader = vert;
		info.fragment_shader = frag;
		info.primitive_type = SDL_GPU_PRIMITIVETYPE_TRIANGLELIST;
		info.target_info.num_color_targets = 1;
		info.target_info.color_target_descriptions = &color;

//@ depth_pipeline
		info.target_info.has_depth_stencil_target = true;
		info.target_info.depth_stencil_format = DEPTH_FORMAT;
		info.depth_stencil_state.enable_depth_test = true;
		info.depth_stencil_state.enable_depth_write = true;
		info.depth_stencil_state.compare_op = SDL_GPU_COMPAREOP_LESS;

		pipeline = SDL_CreateGPUGraphicsPipeline(gpu, &info);
//@ /depth_pipeline
		if (!pipeline) {
			SDL_Log("Pipeline failed: %s", SDL_GetError());
		}
	}

	// The pipeline keeps what it needs, so the shaders can go.
	SDL_ReleaseGPUShader(gpu, vert);
	SDL_ReleaseGPUShader(gpu, frag);
	return pipeline;
}
//@ /pipeline

//@ upload
SDL_GPUBuffer* create_vertex_buffer(SDL_GPUDevice* gpu,
                                    const std::vector<Vertex>& vertices) {
	const Uint32 size = static_cast<Uint32>(vertices.size() * sizeof(Vertex));

	// 1. The real buffer, in fast GPU memory. The CPU can't write to it.
	SDL_GPUBufferCreateInfo buffer_info{};
	buffer_info.usage = SDL_GPU_BUFFERUSAGE_VERTEX;
	buffer_info.size = size;
	SDL_GPUBuffer* buffer = SDL_CreateGPUBuffer(gpu, &buffer_info);

	// 2. A transfer buffer: a loading dock that both sides can reach.
	SDL_GPUTransferBufferCreateInfo transfer_info{};
	transfer_info.usage = SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD;
	transfer_info.size = size;
	SDL_GPUTransferBuffer* transfer =
	    SDL_CreateGPUTransferBuffer(gpu, &transfer_info);

	// 3. Put our vertices on the dock.
	void* dock =
	    transfer ? SDL_MapGPUTransferBuffer(gpu, transfer, false) : nullptr;
	SDL_GPUCommandBuffer* cmd =
	    buffer && dock ? SDL_AcquireGPUCommandBuffer(gpu) : nullptr;
	if (!cmd) {
		SDL_Log("Vertex buffer failed: %s", SDL_GetError());
		SDL_ReleaseGPUTransferBuffer(gpu, transfer);
		SDL_ReleaseGPUBuffer(gpu, buffer);
		return nullptr;
	}
	SDL_memcpy(dock, vertices.data(), size);
	SDL_UnmapGPUTransferBuffer(gpu, transfer);

	// 4. Tell the GPU to carry them from the dock into the real buffer.
	SDL_GPUTransferBufferLocation from{};
	from.transfer_buffer = transfer;
	SDL_GPUBufferRegion to{};
	to.buffer = buffer;
	to.size = size;

	SDL_GPUCopyPass* copy = SDL_BeginGPUCopyPass(cmd);
	SDL_UploadToGPUBuffer(copy, &from, &to, false);
	SDL_EndGPUCopyPass(copy);
	SDL_SubmitGPUCommandBuffer(cmd);

	SDL_ReleaseGPUTransferBuffer(gpu, transfer);  // SDL waits until it's safe
	return buffer;
}
//@ /upload

//@ depth_texture
// The depth picture must be as big as the window, so remake it on a resize.
bool ensure_depth(AppState& state, Uint32 width, Uint32 height) {
	if (state.depth && state.depth_width == width &&
	    state.depth_height == height) {
		return true;
	}
	SDL_ReleaseGPUTexture(state.gpu.get(), state.depth);

	SDL_GPUTextureCreateInfo info{};
	info.type = SDL_GPU_TEXTURETYPE_2D;
	info.format = DEPTH_FORMAT;
	info.usage = SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET;
	info.width = width;
	info.height = height;
	info.layer_count_or_depth = 1;
	info.num_levels = 1;

	state.depth = SDL_CreateGPUTexture(state.gpu.get(), &info);
	state.depth_width = width;
	state.depth_height = height;
	if (!state.depth) {
		SDL_Log("Depth texture failed: %s", SDL_GetError());
	}
	return state.depth != nullptr;
}
//@ /depth_texture

//@ cube
// A cube, 1 wide, around the point (0, 0, 0). 6 sides x 2 triangles x 3 points.
std::vector<Vertex> make_cube() {
	const glm::vec3 corners[8] = {
	    {-0.5f, -0.5f,  0.5f}, { 0.5f, -0.5f,  0.5f},  // 0 1: front, bottom
	    { 0.5f,  0.5f,  0.5f}, {-0.5f,  0.5f,  0.5f},  // 2 3: front, top
	    {-0.5f, -0.5f, -0.5f}, { 0.5f, -0.5f, -0.5f},  // 4 5: back, bottom
	    { 0.5f,  0.5f, -0.5f}, {-0.5f,  0.5f, -0.5f},  // 6 7: back, top
	};
	struct Side {
		int corner[4];
		glm::vec3 color;
	};
	const Side sides[6] = {
//@ greys
	    {{0, 1, 2, 3}, glm::vec3(0.8f)},  // front
	    {{5, 4, 7, 6}, glm::vec3(0.8f)},  // back
	    {{4, 0, 3, 7}, glm::vec3(0.6f)},  // left
	    {{1, 5, 6, 2}, glm::vec3(0.6f)},  // right
	    {{3, 2, 6, 7}, glm::vec3(1.0f)},  // top: brightest
	    {{4, 5, 1, 0}, glm::vec3(0.4f)},  // bottom: darkest
//@ /greys
	};

	std::vector<Vertex> vertices;
	for (const Side& side : sides) {
		for (int i : {0, 1, 2, 0, 2, 3}) {  // a square is two triangles
			const glm::vec3 p = corners[side.corner[i]];
			const glm::vec3 c = side.color;
			vertices.push_back({p.x, p.y, p.z, c.r, c.g, c.b});
		}
	}
	return vertices;
}
//@ /cube

//@ input
Input read_input(float yaw) {
	const bool* keys = SDL_GetKeyboardState(nullptr);
	const float forward = static_cast<float>(keys[SDL_SCANCODE_W]) -
	                      static_cast<float>(keys[SDL_SCANCODE_S]);
	const float right = static_cast<float>(keys[SDL_SCANCODE_D]) -
	                    static_cast<float>(keys[SDL_SCANCODE_A]);

	// "Forward" means away from the camera, so turn the keys by its yaw.
	const glm::vec2 ahead{std::sin(yaw), -std::cos(yaw)};
	const glm::vec2 side{std::cos(yaw), std::sin(yaw)};

	Input input;
	input.move = ahead * forward + side * right;
	return input;
}
//@ /input

//@ camera
// The camera hangs behind and above the target and looks at it.
glm::mat4 camera(glm::vec3 target, float yaw, float pitch, float aspect) {
	constexpr float DISTANCE = 10.0f;
	const glm::vec3 look{std::sin(yaw) * std::cos(pitch), -std::sin(pitch),
	                     -std::cos(yaw) * std::cos(pitch)};
	const glm::mat4 view = glm::lookAt(target - look * DISTANCE, target,
	                                   glm::vec3(0.0f, 1.0f, 0.0f));
	return glm::perspective(glm::radians(60.0f), aspect, 0.1f, 200.0f) * view;
}
//@ /camera

//@ draw_box
// Everything one draw call needs to know about the current frame.
struct Frame {
	SDL_GPUCommandBuffer* cmd;
	SDL_GPURenderPass* pass;
	glm::mat4 view_projection;
	Uint32 vertex_count;
};

void draw_box(const Frame& frame, glm::vec3 centre, glm::vec3 size,
              glm::vec3 color, float facing = 0.0f) {
	glm::mat4 model = glm::translate(glm::mat4(1.0f), centre);
	model = glm::rotate(model, facing, glm::vec3(0.0f, 1.0f, 0.0f));
	model = glm::scale(model, size);

	DrawUniform uniform{};
	uniform.mvp = frame.view_projection * model;
	uniform.tint = glm::vec4(color, 1.0f);
	SDL_PushGPUVertexUniformData(frame.cmd, 0, &uniform, sizeof(uniform));
	SDL_DrawGPUPrimitives(frame.pass, frame.vertex_count, 1, 0, 0);
}
//@ /draw_box

//@ draw_world
void draw_world(const Frame& frame, const Player& player) {
	// a chess board, so you can see that you move
	for (int x = -10; x < 10; ++x) {
		for (int z = -10; z < 10; ++z) {
			const float shade = (x + z) % 2 == 0 ? 0.35f : 0.25f;
			draw_box(frame, {x * 2.0f, -0.1f, z * 2.0f}, {2.0f, 0.2f, 2.0f},
			         glm::vec3(shade));
		}
	}

	const glm::vec3 body = player.position + glm::vec3(0.0f, 0.9f, 0.0f);
	draw_box(frame, body, {0.7f, 1.8f, 0.5f}, {0.4f, 0.7f, 1.0f},
	         player.facing);
}
//@ /draw_world

SDL_AppResult SDL_AppInit(void* app_state[], int argc, char* argv[]) {
	if (!SDL_Init(SDL_INIT_VIDEO)) {
		SDL_Log("SDL_Init failed: %s", SDL_GetError());
		return SDL_APP_FAILURE;
	}

	auto state = std::make_unique<AppState>();

//@ device
	// Only list the shader formats we really ship. Today that is SPIR-V.
	SDL_GPUDevice* gpu =
	    SDL_CreateGPUDevice(SDL_GPU_SHADERFORMAT_SPIRV, DEBUG_MODE, nullptr);
//@ /device

	if (!gpu) {
		SDL_Log("GPU device failed: %s", SDL_GetError());

		return SDL_APP_FAILURE;
	}

	state->gpu.reset(gpu);

	SDL_Window* window =
	    SDL_CreateWindow("Tower Adventure", 1280, 720, SDL_WINDOW_RESIZABLE);

	if (!window) {
		SDL_Log("SDL_CreateWindow failed: %s", SDL_GetError());

		return SDL_APP_FAILURE;
	}

	state->window.reset(window);

	state->last_ticks = SDL_GetTicksNS();
	SDL_SetWindowRelativeMouseMode(window, true);  // hide and hold the mouse

//@ init
	if (!SDL_ClaimWindowForGPUDevice(gpu, window)) {
		SDL_Log("ClaimWindow failed: %s", SDL_GetError());
		return SDL_APP_FAILURE;
	}

	state->pipeline = create_pipeline(gpu, window);
	if (!state->pipeline) {
		return SDL_APP_FAILURE;
	}
//@ /init

//@ init_vertices
	const std::vector<Vertex> cube = make_cube();
	state->vertex_buffer = create_vertex_buffer(gpu, cube);
	if (!state->vertex_buffer) {
		return SDL_APP_FAILURE;
	}
	state->vertex_count = static_cast<Uint32>(cube.size());
//@ /init_vertices

	*app_state = state.release();

	return SDL_APP_CONTINUE;
}

SDL_AppResult SDL_AppIterate(void* v_app_state) {
	auto app_state = static_cast<AppState*>(v_app_state);

//@ loop
	// How long did the last frame take? Never count more than a quarter second.
	const uint64_t now = SDL_GetTicksNS();
	const float passed = static_cast<float>(now - app_state->last_ticks) / 1e9f;
	app_state->last_ticks = now;
	app_state->bank += std::min(passed, 0.25f);

	// Spend that time in equal steps.
	const Input input = read_input(app_state->yaw);
	while (app_state->bank >= TICK) {
		app_state->previous = app_state->game;
		step(app_state->game, input);
		app_state->bank -= TICK;
	}

	// We are somewhere between two ticks. Draw the player there.
	const float blend = app_state->bank / TICK;
	Player player = app_state->game.player;
	player.position = glm::mix(app_state->previous.player.position,
	                           player.position, blend);
//@ /loop

	SDL_GPUCommandBuffer* cmd =
	    SDL_AcquireGPUCommandBuffer(app_state->gpu.get());
	if (!cmd) {
		SDL_Log("AcquireGPUCommandBuffer failed: %s", SDL_GetError());
		return SDL_APP_FAILURE;
	}

	SDL_GPUTexture* swapchain = nullptr;
	Uint32 width = 0, height = 0;

	if (!SDL_WaitAndAcquireGPUSwapchainTexture(cmd, app_state->window.get(),
	                                           &swapchain, &width, &height)) {
		SDL_Log("AcquireGPUSwapchainTexture failed: %s", SDL_GetError());
		SDL_CancelGPUCommandBuffer(cmd);

		return SDL_APP_FAILURE;
	}

	if (swapchain && ensure_depth(*app_state, width, height)) {  // null while the window is minimized
		SDL_GPUColorTargetInfo target{};
		target.texture = swapchain;
		target.clear_color = {0.08f, 0.06f, 0.12f, 1.0f};  // dusky tower purple
		target.load_op = SDL_GPU_LOADOP_CLEAR;
		target.store_op = SDL_GPU_STOREOP_STORE;
//@ draw
//@ depth_pass
		SDL_GPUDepthStencilTargetInfo depth{};
		depth.texture = app_state->depth;
		depth.clear_depth = 1.0f;  // 1 = as far away as possible
		depth.load_op = SDL_GPU_LOADOP_CLEAR;
		depth.store_op = SDL_GPU_STOREOP_DONT_CARE;  // only needed this frame
		depth.stencil_load_op = SDL_GPU_LOADOP_DONT_CARE;
		depth.stencil_store_op = SDL_GPU_STOREOP_DONT_CARE;

		SDL_GPURenderPass* pass =
		    SDL_BeginGPURenderPass(cmd, &target, 1, &depth);
//@ /depth_pass
		SDL_BindGPUGraphicsPipeline(pass, app_state->pipeline);

		SDL_GPUBufferBinding binding{};
		binding.buffer = app_state->vertex_buffer;
		SDL_BindGPUVertexBuffers(pass, 0, &binding, 1);

//@ use_world
		const float aspect =
		    static_cast<float>(width) / static_cast<float>(height);

		Frame frame{};
		frame.cmd = cmd;
		frame.pass = pass;
		frame.view_projection =
		    camera(player.position + glm::vec3(0.0f, 1.0f, 0.0f),
		           app_state->yaw, app_state->pitch, aspect);
		frame.vertex_count = app_state->vertex_count;
		draw_world(frame, player);
//@ /use_world
		SDL_EndGPURenderPass(pass);
//@ /draw
	}

	SDL_SubmitGPUCommandBuffer(cmd);

	return SDL_APP_CONTINUE;
}

//@ event
SDL_AppResult SDL_AppEvent(void* v_app_state, SDL_Event* event) {
	auto app_state = static_cast<AppState*>(v_app_state);

	if (event->type == SDL_EVENT_MOUSE_MOTION) {
		constexpr float SPEED = 0.003f;  // radians for each pixel of mouse
		app_state->yaw += event->motion.xrel * SPEED;
		app_state->pitch = std::clamp(
		    app_state->pitch + event->motion.yrel * SPEED, 0.3f, 1.4f);
	}

//@ /event
	if (event->type == SDL_EVENT_QUIT) {
		return SDL_APP_SUCCESS;
	}

	if (event->type == SDL_EVENT_KEY_DOWN && event->key.key == SDLK_ESCAPE) {
		return SDL_APP_SUCCESS;
	}

	return SDL_APP_CONTINUE;
}

void SDL_AppQuit(void* app_state, SDL_AppResult) {
	// these would call the SDL_Delete automatically
	std::unique_ptr<AppState>{static_cast<AppState*>(app_state)};
}
