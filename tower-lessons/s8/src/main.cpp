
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

#include "client.hpp"
#include "game.hpp"
#include "model.hpp"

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

//@ mesh
// Triangles on the GPU, and the picture that is painted on them.
struct Mesh {
	SDL_GPUBuffer* vertices = nullptr;
	Uint32 count = 0;
	SDL_GPUTexture* picture = nullptr;
};
//@ /mesh

//@ uniform
// Must match the "Draw" block in world.vert, field by field.
struct DrawUniform {
	glm::mat4 mvp;
	glm::mat4 model;
};
// Must match the "Light" block in world.frag.
struct LightUniform {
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
	Mesh box;
	Mesh hero;
	SDL_GPUSampler* sampler = nullptr;
	SDL_GPUTexture* depth = nullptr;
	Uint32 depth_width = 0, depth_height = 0;

	~AppState() {
		if (gpu) {
			SDL_ReleaseGPUTexture(gpu.get(), depth);
			for (const Mesh& mesh : {box, hero}) {
				SDL_ReleaseGPUBuffer(gpu.get(), mesh.vertices);
				SDL_ReleaseGPUTexture(gpu.get(), mesh.picture);
			}
			SDL_ReleaseGPUSampler(gpu.get(), sampler);
			SDL_ReleaseGPUGraphicsPipeline(gpu.get(), pipeline);
		}
		if (gpu && window) {
			SDL_ReleaseWindowFromGPUDevice(gpu.get(), window.get());
		}
	}
//@ /appstate

	Client client;
	int you = 0;    // which player is ours
	float since_snapshot = 0.0f;  // seconds
	Game game;      // the newest snapshot
	Game previous;  // the snapshot before it
	float bank = 0.0f;  // seconds we still have to play out
	uint64_t last_ticks = 0;

	float yaw = 0.0f;    // camera: left and right, in radians
	float pitch = 0.7f;  // camera: how far it looks down
};

//@ load_shader
// Reads build/debug/shaders/<name>.spv and hands it to the GPU.
SDL_GPUShader* load_shader(SDL_GPUDevice* gpu, const std::string& name,
                           SDL_GPUShaderStage stage,
                           Uint32 uniform_buffers, Uint32 samplers) {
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
	info.num_samplers = samplers;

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
	    load_shader(gpu, "world.vert", SDL_GPU_SHADERSTAGE_VERTEX, 1, 0);
	SDL_GPUShader* frag =
	    load_shader(gpu, "world.frag", SDL_GPU_SHADERSTAGE_FRAGMENT, 1, 1);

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
		SDL_GPUVertexAttribute attributes[3]{};
		attributes[0].location = 0;  // in_position
		attributes[0].format = SDL_GPU_VERTEXELEMENTFORMAT_FLOAT3;
		attributes[0].offset = offsetof(Vertex, x);
		attributes[1].location = 1;  // in_normal
		attributes[1].format = SDL_GPU_VERTEXELEMENTFORMAT_FLOAT3;
		attributes[1].offset = offsetof(Vertex, nx);
		attributes[2].location = 2;  // in_uv
		attributes[2].format = SDL_GPU_VERTEXELEMENTFORMAT_FLOAT2;
		attributes[2].offset = offsetof(Vertex, u);

		SDL_GPUGraphicsPipelineCreateInfo info{};
		info.vertex_input_state.num_vertex_buffers = 1;
		info.vertex_input_state.vertex_buffer_descriptions = &buffer;
		info.vertex_input_state.num_vertex_attributes = 3;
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

//@ texture
// Same trip as the vertices: dock first, then the GPU. An empty path gives
// one white pixel, so things without a picture can use the same shader.
SDL_GPUTexture* create_texture(SDL_GPUDevice* gpu, const std::string& path) {
	SDL_Surface* loaded = path.empty()
	                          ? SDL_CreateSurface(1, 1, SDL_PIXELFORMAT_RGBA32)
	                          : SDL_LoadPNG(path.c_str());
	if (loaded && path.empty()) {
		SDL_ClearSurface(loaded, 1.0f, 1.0f, 1.0f, 1.0f);
	}
	// Whatever the file used, turn it into 4 bytes for each pixel.
	SDL_Surface* image =
	    loaded ? SDL_ConvertSurface(loaded, SDL_PIXELFORMAT_RGBA32) : nullptr;
	SDL_DestroySurface(loaded);
	if (!image) {
		SDL_Log("Can't load picture %s: %s", path.c_str(), SDL_GetError());
		return nullptr;
	}

	const Uint32 size = static_cast<Uint32>(image->pitch * image->h);
	SDL_GPUTextureCreateInfo info{};
	info.type = SDL_GPU_TEXTURETYPE_2D;
	info.format = SDL_GPU_TEXTUREFORMAT_R8G8B8A8_UNORM;
	info.usage = SDL_GPU_TEXTUREUSAGE_SAMPLER;
	info.width = static_cast<Uint32>(image->w);
	info.height = static_cast<Uint32>(image->h);
	info.layer_count_or_depth = 1;
	info.num_levels = 1;
	SDL_GPUTexture* texture = SDL_CreateGPUTexture(gpu, &info);

	SDL_GPUTransferBufferCreateInfo transfer_info{};
	transfer_info.usage = SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD;
	transfer_info.size = size;
	SDL_GPUTransferBuffer* transfer =
	    SDL_CreateGPUTransferBuffer(gpu, &transfer_info);
	void* dock =
	    transfer ? SDL_MapGPUTransferBuffer(gpu, transfer, false) : nullptr;
	SDL_GPUCommandBuffer* cmd =
	    texture && dock ? SDL_AcquireGPUCommandBuffer(gpu) : nullptr;
	if (!cmd) {
		SDL_Log("Texture failed: %s", SDL_GetError());
		SDL_DestroySurface(image);
		SDL_ReleaseGPUTransferBuffer(gpu, transfer);
		SDL_ReleaseGPUTexture(gpu, texture);
		return nullptr;
	}
	SDL_memcpy(dock, image->pixels, size);
	SDL_UnmapGPUTransferBuffer(gpu, transfer);

	SDL_GPUTextureTransferInfo from{};
	from.transfer_buffer = transfer;
	from.pixels_per_row = static_cast<Uint32>(image->pitch / 4);
	SDL_GPUTextureRegion to{};
	to.texture = texture;
	to.w = info.width;
	to.h = info.height;
	to.d = 1;

	SDL_GPUCopyPass* copy = SDL_BeginGPUCopyPass(cmd);
	SDL_UploadToGPUTexture(copy, &from, &to, false);
	SDL_EndGPUCopyPass(copy);
	SDL_SubmitGPUCommandBuffer(cmd);

	SDL_ReleaseGPUTransferBuffer(gpu, transfer);
	SDL_DestroySurface(image);
	return texture;
}

bool create_mesh(SDL_GPUDevice* gpu, const Model& model, Mesh& mesh) {
	if (model.vertices.empty()) {
		return false;
	}
	mesh.vertices = create_vertex_buffer(gpu, model.vertices);
	mesh.count = static_cast<Uint32>(model.vertices.size());
	mesh.picture = create_texture(gpu, model.picture);
	return mesh.vertices && mesh.picture;
}
//@ /texture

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
		glm::vec3 normal;
	};
	const Side sides[6] = {
	    {{0, 1, 2, 3}, { 0.0f,  0.0f,  1.0f}},  // front
	    {{5, 4, 7, 6}, { 0.0f,  0.0f, -1.0f}},  // back
	    {{4, 0, 3, 7}, {-1.0f,  0.0f,  0.0f}},  // left
	    {{1, 5, 6, 2}, { 1.0f,  0.0f,  0.0f}},  // right
	    {{3, 2, 6, 7}, { 0.0f,  1.0f,  0.0f}},  // top
	    {{4, 5, 1, 0}, { 0.0f, -1.0f,  0.0f}},  // bottom
	};
	const glm::vec2 uvs[4] = {{0, 1}, {1, 1}, {1, 0}, {0, 0}};

	std::vector<Vertex> vertices;
	for (const Side& side : sides) {
		for (int i : {0, 1, 2, 0, 2, 3}) {  // a square is two triangles
			const glm::vec3 p = corners[side.corner[i]];
			const glm::vec3 n = side.normal;
			vertices.push_back(
			    {p.x, p.y, p.z, n.x, n.y, n.z, uvs[i].x, uvs[i].y});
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
	input.attack = keys[SDL_SCANCODE_SPACE] ||
	               (SDL_GetMouseState(nullptr, nullptr) & SDL_BUTTON_LMASK);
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
// Everything a draw call needs to know about the current frame.
struct Frame {
	SDL_GPUCommandBuffer* cmd;
	SDL_GPURenderPass* pass;
	SDL_GPUSampler* sampler;
	glm::mat4 view_projection;
	Mesh box;
	Mesh hero;
};

void draw_mesh(const Frame& frame, const Mesh& mesh, const glm::mat4& model,
               glm::vec3 tint) {
	SDL_GPUBufferBinding vertices{};
	vertices.buffer = mesh.vertices;
	SDL_BindGPUVertexBuffers(frame.pass, 0, &vertices, 1);

	SDL_GPUTextureSamplerBinding picture{};
	picture.texture = mesh.picture;
	picture.sampler = frame.sampler;
	SDL_BindGPUFragmentSamplers(frame.pass, 0, &picture, 1);

	const DrawUniform draw{frame.view_projection * model, model};
	SDL_PushGPUVertexUniformData(frame.cmd, 0, &draw, sizeof(draw));
	const LightUniform light{glm::vec4(tint, 1.0f)};
	SDL_PushGPUFragmentUniformData(frame.cmd, 0, &light, sizeof(light));

	SDL_DrawGPUPrimitives(frame.pass, mesh.count, 1, 0, 0);
}

void draw_box(const Frame& frame, glm::vec3 centre, glm::vec3 size,
              glm::vec3 color, float facing = 0.0f) {
	glm::mat4 model = glm::translate(glm::mat4(1.0f), centre);
	model = glm::rotate(model, facing, glm::vec3(0.0f, 1.0f, 0.0f));
	model = glm::scale(model, size);
	draw_mesh(frame, frame.box, model, color);
}

void draw_hero(const Frame& frame, const Player& player, glm::vec3 tint) {
	glm::mat4 model = glm::translate(glm::mat4(1.0f), player.position);
	model = glm::rotate(model, player.facing, glm::vec3(0.0f, 1.0f, 0.0f));
	draw_mesh(frame, frame.hero, model, tint);
}
//@ /draw_box

//@ draw_world
// Draws the floor cell by cell. That is about 1000 draw calls, which is fine.
void draw_floor(const Frame& frame, const Floor& floor) {
	for (int y = 0; y < FLOOR_SIZE; ++y) {
		for (int x = 0; x < FLOOR_SIZE; ++x) {
			const glm::vec3 centre{(x + 0.5f) * CELL, 0.0f, (y + 0.5f) * CELL};

			if (floor.is_open(x, y)) {
				const float shade = (x + y) % 2 == 0 ? 0.42f : 0.36f;
				draw_box(frame, centre - glm::vec3(0.0f, 0.1f, 0.0f),
				         {CELL, 0.2f, CELL}, glm::vec3(shade));
				continue;
			}

			// Rock. Only draw it where it touches an open cell: that's a wall.
			bool wall = false;
			for (int dy = -1; dy <= 1; ++dy) {
				for (int dx = -1; dx <= 1; ++dx) {
					wall = wall || floor.is_open(x + dx, y + dy);
				}
			}
			if (wall) {
				draw_box(frame, centre + glm::vec3(0.0f, 0.75f, 0.0f),
				         {CELL, 1.5f, CELL}, {0.45f, 0.35f, 0.6f});
			}
		}
	}
}

//@ draw_boss
// A bar that floats above someone's head.
void draw_hp(const Frame& frame, glm::vec3 feet, float height, int hp, int full) {
	const float width = 2.0f * std::max(hp, 0) / full;
	draw_box(frame, feet + glm::vec3(0.0f, height, 0.0f), {width, 0.15f, 0.15f},
	         {0.9f, 0.2f, 0.2f});
}

void draw_boss(const Frame& frame, const Boss& boss, const Floor& floor) {
	if (boss.hp == 0) {  // stairs up
		const glm::vec3 stairs = room_centre(floor.rooms.back());
		for (int i = 0; i < 4; ++i) {
			const float height = 0.3f * (i + 1);
			draw_box(frame, stairs + glm::vec3(0.0f, height / 2, -0.4f * i),
			         {1.6f, height, 0.4f}, {1.0f, 0.85f, 0.4f});
		}
		return;
	}

	// It ducks and turns orange before it hits. That's your warning.
	const bool windup = boss.state == BossState::windup;
	const float height = windup ? 1.8f : 2.6f;
	draw_box(frame, boss.position + glm::vec3(0.0f, height / 2, 0.0f),
	         {1.4f, height, 1.4f},
	         windup ? glm::vec3(1.0f, 0.5f, 0.1f) : glm::vec3(0.7f, 0.1f, 0.2f));
	draw_hp(frame, boss.position, 3.2f, boss.hp, BOSS_HP);
}
//@ /draw_boss

void draw_world(const Frame& frame, const Game& game) {
	draw_floor(frame, game.floor);
	draw_boss(frame, game.boss, game.floor);
	const glm::vec3 tints[MAX_PLAYERS] = {
	    glm::vec3(1.0f), {0.5f, 0.8f, 1.0f}, {0.6f, 1.0f, 0.6f}, {1.0f, 0.6f, 0.9f}};
	for (int id = 0; id < MAX_PLAYERS; ++id) {
		const Player& player = game.players[id];
		if (!player.here) continue;
		draw_hero(frame, player, tints[id]);
		draw_hp(frame, player.position, 2.3f, player.hp, PLAYER_HP);
	}
}
//@ /draw_world

//@ go_to
// Turns the server's news into the game we draw.
void apply_snapshot(AppState& state, const Snapshot& snapshot) {
	Game& game = state.game;
	const bool new_floor =
	    game.seed != snapshot.seed || game.number != snapshot.number;

	state.previous = game;
	state.you = snapshot.you;
	game.boss = snapshot.boss;
	for (int id = 0; id < MAX_PLAYERS; ++id) {
		// Someone new: don't slide them in from where their place was empty.
		if (!game.players[id].here) {
			state.previous.players[id] = snapshot.players[id];
		}
		game.players[id] = snapshot.players[id];
	}

	if (new_floor) {
		game.seed = snapshot.seed;
		game.number = snapshot.number;
		game.floor =
		    make_floor(game.seed + static_cast<uint32_t>(game.number));
		state.previous = game;  // jump there, don't slide
		const std::string title =
		    "Tower Adventure - floor " + std::to_string(game.number);
		SDL_SetWindowTitle(state.window.get(), title.c_str());
	}
}
//@ /go_to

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
	const std::string assets = std::string(SDL_GetBasePath()) + "assets/";
	if (!create_mesh(gpu, Model{make_cube(), ""}, state->box) ||
	    !create_mesh(gpu, load_model(assets + "hero.gltf", 1.8f),
	                 state->hero)) {
		return SDL_APP_FAILURE;
	}

	// How to read a picture between its pixels: smoothly, and repeat at the edge.
	SDL_GPUSamplerCreateInfo sampler{};
	sampler.min_filter = SDL_GPU_FILTER_LINEAR;
	sampler.mag_filter = SDL_GPU_FILTER_LINEAR;
	sampler.address_mode_u = SDL_GPU_SAMPLERADDRESSMODE_REPEAT;
	sampler.address_mode_v = SDL_GPU_SAMPLERADDRESSMODE_REPEAT;
	state->sampler = SDL_CreateGPUSampler(gpu, &sampler);
	if (!state->sampler) {
		SDL_Log("Sampler failed: %s", SDL_GetError());
		return SDL_APP_FAILURE;
	}
//@ /init_vertices

//@ seed_arg
	// ./build/debug/tower_adventure 192.168.1.20 joins a server elsewhere
	state->game.number = 0;  // 0 = we don't know the floor yet
	if (!state->client.connect(argc > 1 ? argv[1] : "127.0.0.1")) {
		return SDL_APP_FAILURE;
	}
//@ /seed_arg

	*app_state = state.release();

	return SDL_APP_CONTINUE;
}

SDL_AppResult SDL_AppIterate(void* v_app_state) {
	auto app_state = static_cast<AppState*>(v_app_state);

//@ loop
	const uint64_t now = SDL_GetTicksNS();
	const float passed = static_cast<float>(now - app_state->last_ticks) / 1e9f;
	app_state->last_ticks = now;

	if (app_state->client.lost()) {
		SDL_Log("No connection to the server");
		return SDL_APP_FAILURE;
	}

	// Tell the server what we want, 30 times a second.
	app_state->bank += std::min(passed, 0.25f);
	while (app_state->bank >= TICK) {
		app_state->client.send(read_input(app_state->yaw));
		app_state->bank -= TICK;
	}

	// Hear what really happened.
	app_state->since_snapshot += passed;
	Snapshot snapshot;
	if (app_state->client.receive(snapshot)) {
		apply_snapshot(*app_state, snapshot);
		app_state->since_snapshot = 0.0f;
	}
	if (app_state->game.number == 0) {
		SDL_Delay(5);
		return SDL_APP_CONTINUE;  // still waiting for the first snapshot
	}

	// Draw everyone between the last two snapshots.
	const float blend = std::min(app_state->since_snapshot / TICK, 1.0f);
	Game shown = app_state->game;
	for (int id = 0; id < MAX_PLAYERS; ++id) {
		shown.players[id].position =
		    glm::mix(app_state->previous.players[id].position,
		             shown.players[id].position, blend);
	}
	shown.boss.position = glm::mix(app_state->previous.boss.position,
	                               shown.boss.position, blend);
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

//@ use_world
		const float aspect =
		    static_cast<float>(width) / static_cast<float>(height);

		Frame frame{};
		frame.cmd = cmd;
		frame.pass = pass;
		frame.view_projection =
		    camera(shown.players[app_state->you].position +
		               glm::vec3(0.0f, 1.0f, 0.0f),
		           app_state->yaw, app_state->pitch, aspect);
		frame.sampler = app_state->sampler;
		frame.box = app_state->box;
		frame.hero = app_state->hero;
		draw_world(frame, shown);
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
