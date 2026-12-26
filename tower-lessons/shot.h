// Test only: forced into each lesson's main.cpp with -include. Runs with no window on screen, saves a
// frame as PNG and quits. SHOT_FRAME, SHOT_OUT choose the frame and file; SHOT_KEYS="w@10-60,space@70-90"
// holds keys between frames; SHOT_RESIZE=frame:WxH resizes the picture.
#pragma once
#include <SDL3/SDL.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
namespace shot {
inline SDL_GPUDevice* gpu; inline SDL_GPUTexture* tex; inline Uint32 w = 1280, h = 720; inline int frame;
inline bool keys[SDL_SCANCODE_COUNT];
inline const char* env(const char* n, const char* d) { const char* v = getenv(n); return v ? v : d; }
inline bool acquire(SDL_GPUCommandBuffer*, SDL_Window*, SDL_GPUTexture** out, Uint32* pw, Uint32* ph) {
	int rf, rw, rh;
	if (sscanf(env("SHOT_RESIZE", ""), "%d:%dx%d", &rf, &rw, &rh) == 3 && rf == frame) { w = rw; h = rh; SDL_ReleaseGPUTexture(gpu, tex); tex = nullptr; }
	if (!tex) {
		SDL_GPUTextureCreateInfo i{}; i.format = SDL_GPU_TEXTUREFORMAT_B8G8R8A8_UNORM;
		i.usage = SDL_GPU_TEXTUREUSAGE_COLOR_TARGET | SDL_GPU_TEXTUREUSAGE_SAMPLER;
		i.width = w; i.height = h; i.layer_count_or_depth = 1; i.num_levels = 1;
		tex = SDL_CreateGPUTexture(gpu, &i);
	}
	*out = tex; if (pw) *pw = w; if (ph) *ph = h; return tex != nullptr;
}
inline bool submit(SDL_GPUCommandBuffer* cmd) {
	if (!tex) return SDL_SubmitGPUCommandBuffer(cmd);   // start-up uploads
	if (++frame < atoi(env("SHOT_FRAME", "5"))) { bool ok = SDL_SubmitGPUCommandBuffer(cmd); SDL_Delay(16); return ok; }
	SDL_GPUTransferBufferCreateInfo ti{}; ti.usage = SDL_GPU_TRANSFERBUFFERUSAGE_DOWNLOAD; ti.size = w * h * 4;
	auto* tb = SDL_CreateGPUTransferBuffer(gpu, &ti);
	SDL_GPUTextureRegion r{}; r.texture = tex; r.w = w; r.h = h; r.d = 1;
	SDL_GPUTextureTransferInfo t{}; t.transfer_buffer = tb;
	auto* c = SDL_BeginGPUCopyPass(cmd); SDL_DownloadFromGPUTexture(c, &r, &t); SDL_EndGPUCopyPass(c);
	auto* f = SDL_SubmitGPUCommandBufferAndAcquireFence(cmd); SDL_WaitForGPUFences(gpu, true, &f, 1); SDL_ReleaseGPUFence(gpu, f);
	auto fmt = SDL_GetPixelFormatFromGPUTextureFormat(SDL_GPU_TEXTUREFORMAT_B8G8R8A8_UNORM);
	auto* s = SDL_CreateSurfaceFrom(w, h, fmt, SDL_MapGPUTransferBuffer(gpu, tb, false), w * 4);
	SDL_SavePNG(s, env("SHOT_OUT", "shot.png")); SDL_DestroySurface(s);
	SDL_ReleaseGPUTransferBuffer(gpu, tb); SDL_ReleaseGPUTexture(gpu, tex); tex = nullptr;
	SDL_Event e{}; e.type = SDL_EVENT_QUIT; SDL_PushEvent(&e);
	return true;
}
inline const bool* keyboard(int*) {
	memset(keys, 0, sizeof keys);
	std::string s = env("SHOT_KEYS", "");
	for (char* p = strtok(s.data(), ","); p; p = strtok(nullptr, ",")) {
		char n[32]; int a, b;
		if (sscanf(p, "%31[^@]@%d-%d", n, &a, &b) == 3 && frame >= a && frame < b) keys[SDL_GetScancodeFromName(n)] = true;
	}
	return keys;
}
// The off-screen video driver has no real window surface, so claiming it always "works".
inline bool claim(SDL_GPUDevice*, SDL_Window*) { return true; }
inline void release(SDL_GPUDevice*, SDL_Window*) { SDL_WaitForGPUIdle(gpu); }
inline SDL_GPUTextureFormat format(SDL_GPUDevice*, SDL_Window*) { return SDL_GPU_TEXTUREFORMAT_B8G8R8A8_UNORM; }
inline SDL_GPUDevice* device(SDL_GPUShaderFormat f, bool d, const char* n) { return gpu = SDL_CreateGPUDevice(f, d, n); }
}
#define SDL_CreateGPUDevice shot::device
#define SDL_ClaimWindowForGPUDevice shot::claim
#define SDL_ReleaseWindowFromGPUDevice shot::release
#define SDL_GetGPUSwapchainTextureFormat shot::format
#define SDL_WaitAndAcquireGPUSwapchainTexture shot::acquire
#define SDL_SubmitGPUCommandBuffer shot::submit
#define SDL_GetKeyboardState shot::keyboard
