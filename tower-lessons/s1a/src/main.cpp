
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

#include <memory>
#include <string>
#include <vector>

#define DEBUG_MODE 1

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

struct Transform {
	float x, y, z;
	float rx, ry, rz;
};

using WindowPtr = std::unique_ptr<SDL_Window, SDL_Deleter>;
using GPUDevicePtr = std::unique_ptr<SDL_GPUDevice, SDL_Deleter>;

//@ appstate
struct AppState {
	GPUDevicePtr gpu;
	WindowPtr window;
	SDL_GPUGraphicsPipeline* pipeline = nullptr;

	~AppState() {
		if (gpu) {
			SDL_ReleaseGPUGraphicsPipeline(gpu.get(), pipeline);
		}
		if (gpu && window) {
			SDL_ReleaseWindowFromGPUDevice(gpu.get(), window.get());
		}
	}
//@ /appstate

	std::vector<Transform> transforms;
	uint64_t last_ticks = 0;
};

//@ load_shader
// Reads build/debug/shaders/<name>.spv and hands it to the GPU.
SDL_GPUShader* load_shader(SDL_GPUDevice* gpu, const std::string& name,
                           SDL_GPUShaderStage stage) {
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
	    load_shader(gpu, "triangle.vert", SDL_GPU_SHADERSTAGE_VERTEX);
	SDL_GPUShader* frag =
	    load_shader(gpu, "triangle.frag", SDL_GPU_SHADERSTAGE_FRAGMENT);

	SDL_GPUGraphicsPipeline* pipeline = nullptr;
	if (vert && frag) {
		// The pipeline must know what kind of picture it draws into: the window's.
		SDL_GPUColorTargetDescription color{};
		color.format = SDL_GetGPUSwapchainTextureFormat(gpu, window);

		SDL_GPUGraphicsPipelineCreateInfo info{};
		info.vertex_shader = vert;
		info.fragment_shader = frag;
		info.primitive_type = SDL_GPU_PRIMITIVETYPE_TRIANGLELIST;
		info.target_info.num_color_targets = 1;
		info.target_info.color_target_descriptions = &color;

		pipeline = SDL_CreateGPUGraphicsPipeline(gpu, &info);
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

	// TODO: replace value
	state->transforms.reserve(10'000);
	state->last_ticks = SDL_GetTicksNS();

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

	*app_state = state.release();

	return SDL_APP_CONTINUE;
}

SDL_AppResult SDL_AppIterate(void* v_app_state) {
	auto app_state = static_cast<AppState*>(v_app_state);

	SDL_GPUCommandBuffer* cmd =
	    SDL_AcquireGPUCommandBuffer(app_state->gpu.get());
	if (!cmd) {
		SDL_Log("AcquireGPUCommandBuffer failed: %s", SDL_GetError());
		return SDL_APP_FAILURE;
	}

	SDL_GPUTexture* swapchain = nullptr;

	if (!SDL_WaitAndAcquireGPUSwapchainTexture(cmd, app_state->window.get(),
	                                           &swapchain, nullptr, nullptr)) {
		SDL_Log("AcquireGPUSwapchainTexture failed: %s", SDL_GetError());
		SDL_CancelGPUCommandBuffer(cmd);

		return SDL_APP_FAILURE;
	}

	if (swapchain) {  // null while the window is minimized
		SDL_GPUColorTargetInfo target{};
		target.texture = swapchain;
		target.clear_color = {0.08f, 0.06f, 0.12f, 1.0f};  // dusky tower purple
		target.load_op = SDL_GPU_LOADOP_CLEAR;
		target.store_op = SDL_GPU_STOREOP_STORE;
//@ draw
		SDL_GPURenderPass* pass =
		    SDL_BeginGPURenderPass(cmd, &target, 1, nullptr);
		SDL_BindGPUGraphicsPipeline(pass, app_state->pipeline);
		SDL_DrawGPUPrimitives(pass, 3, 1, 0, 0);  // 3 points, 1 copy
		SDL_EndGPURenderPass(pass);
//@ /draw
	}

	SDL_SubmitGPUCommandBuffer(cmd);

	return SDL_APP_CONTINUE;
}

SDL_AppResult SDL_AppEvent(void* /* app_state */, SDL_Event* event) {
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
