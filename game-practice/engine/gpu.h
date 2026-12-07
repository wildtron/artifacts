#pragma once
#include <SDL3/SDL.h>
#include <glm/glm.hpp>
#include <span>
#include <string>

#include "engine/obj.h"

struct Mesh {
    SDL_GPUBuffer* vertices = nullptr;
    Uint32 count = 0;
};

// One block for both shader stages; layout must match the GLSL.
struct DrawData {
    glm::mat4 mvp{1};
    glm::mat4 model{1};
    glm::vec4 colour{1};
    glm::vec4 light{1, 0, 0, 0};
};

// Every method that can fail returns false/null; SDL_GetError() says why.
class Renderer {
public:
    // window may be null: then you can only draw into your own textures.
    bool init(SDL_Window* window, const std::string& shaderDir);
    void quit();

    Mesh upload(std::span<const Vertex> vertices);
    SDL_GPUTexture* texture(const void* rgba, Uint32 width, Uint32 height);

    // Between begin() and end(): first the 3D draws, then the 2D ones.
    bool begin(SDL_GPUTexture* target, Uint32 width, Uint32 height);
    void draw3D(const Mesh& mesh, SDL_GPUTexture* tex, const DrawData& data);
    void draw2D(const Mesh& mesh, SDL_GPUTexture* tex, const DrawData& data);
    bool end();

    bool frame(SDL_GPUTexture** target, Uint32* width, Uint32* height);  // next window image
    bool saveBmp(SDL_GPUTexture* target, Uint32 width, Uint32 height, const char* path);
    SDL_GPUTextureFormat colourFormat() const { return format_; }
    SDL_GPUDevice* device() const { return device_; }

private:
    SDL_GPUShader* shader(const std::string& path, SDL_GPUShaderStage stage, Uint32 samplers);
    SDL_GPUGraphicsPipeline* pipeline(SDL_GPUShader* vs, SDL_GPUShader* fs, bool threeD);
    void draw(SDL_GPUGraphicsPipeline* pipe, const Mesh& mesh, SDL_GPUTexture* tex, const DrawData& data);

    SDL_Window* window_ = nullptr;
    SDL_GPUDevice* device_ = nullptr;
    SDL_GPUTextureFormat format_ = SDL_GPU_TEXTUREFORMAT_R8G8B8A8_UNORM;
    SDL_GPUGraphicsPipeline* pipe3d_ = nullptr;
    SDL_GPUGraphicsPipeline* pipe2d_ = nullptr;
    SDL_GPUSampler* sampler_ = nullptr;
    SDL_GPUTexture* depth_ = nullptr;
    Uint32 depthW_ = 0, depthH_ = 0;
    SDL_GPUCommandBuffer* cmd_ = nullptr;
    SDL_GPURenderPass* pass_ = nullptr;
};
