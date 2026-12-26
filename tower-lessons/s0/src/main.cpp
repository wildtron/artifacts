
#define SDL_MAIN_USE_CALLBACKS

#include <SDL3/SDL.h>
#include <SDL3/SDL_error.h>
#include <SDL3/SDL_events.h>
#include <SDL3/SDL_gpu.h>
#include <SDL3/SDL_init.h>
#include <SDL3/SDL_log.h>
#include <SDL3/SDL_main.h>
#include <SDL3/SDL_oldnames.h>
#include <SDL3/SDL_timer.h>
#include <SDL3/SDL_video.h>

#include <memory>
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

struct AppState {
	GPUDevicePtr gpu;
	WindowPtr window;

	~AppState() {
		if (gpu && window) {
			SDL_ReleaseWindowFromGPUDevice(gpu.get(), window.get());
		}
	}

	std::vector<Transform> transforms;
	uint64_t last_ticks = 0;
};

SDL_AppResult SDL_AppInit(void* app_state[], int argc, char* argv[]) {
	if (!SDL_Init(SDL_INIT_VIDEO)) {
		SDL_Log("SDL_Init failed: %s", SDL_GetError());
		return SDL_APP_FAILURE;
	}

	auto state = std::make_unique<AppState>();

	// we'll fucking target all platforms sheesh
	SDL_GPUDevice* gpu = SDL_CreateGPUDevice(SDL_GPU_SHADERFORMAT_SPIRV |
	                                             SDL_GPU_SHADERFORMAT_DXIL |
	                                             SDL_GPU_SHADERFORMAT_MSL,
	                                         DEBUG_MODE,
	                                         // let SDL choose
	                                         nullptr);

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

	SDL_ClaimWindowForGPUDevice(gpu, window);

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
		SDL_EndGPURenderPass(SDL_BeginGPURenderPass(cmd, &target, 1, nullptr));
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
