#include "engine/gpu.h"

#include <cstddef>

// [device]
bool Renderer::init(SDL_Window* window, const std::string& shaderDir) {
    window_ = window;
    device_ = SDL_CreateGPUDevice(SDL_GPU_SHADERFORMAT_SPIRV, true /* validation */, nullptr);
    if (!device_) return false;
    if (window_) {
        if (!SDL_ClaimWindowForGPUDevice(device_, window_)) return false;
        format_ = SDL_GetGPUSwapchainTextureFormat(device_, window_);
    }
    SDL_GPUShader* vs = shader(shaderDir + "mesh.vert.spv", SDL_GPU_SHADERSTAGE_VERTEX, 0);
    SDL_GPUShader* fs = shader(shaderDir + "mesh.frag.spv", SDL_GPU_SHADERSTAGE_FRAGMENT, 1);
    if (vs && fs) {
        pipe3d_ = pipeline(vs, fs, true);
        pipe2d_ = pipeline(vs, fs, false);
    }
    SDL_ReleaseGPUShader(device_, vs);  // the pipelines keep what they need
    SDL_ReleaseGPUShader(device_, fs);

    SDL_GPUSamplerCreateInfo sampler{};
    sampler.min_filter = sampler.mag_filter = SDL_GPU_FILTER_NEAREST;
    sampler.address_mode_u = sampler.address_mode_v = SDL_GPU_SAMPLERADDRESSMODE_REPEAT;
    sampler_ = SDL_CreateGPUSampler(device_, &sampler);
    return pipe3d_ && pipe2d_ && sampler_;
}
// [/device]

// [shader]
SDL_GPUShader* Renderer::shader(const std::string& path, SDL_GPUShaderStage stage, Uint32 samplers) {
    size_t size = 0;
    void* code = SDL_LoadFile(path.c_str(), &size);
    if (!code) return nullptr;
    SDL_GPUShaderCreateInfo info{};
    info.code = static_cast<const Uint8*>(code);
    info.code_size = size;
    info.entrypoint = "main";
    info.format = SDL_GPU_SHADERFORMAT_SPIRV;
    info.stage = stage;
    info.num_samplers = samplers;
    info.num_uniform_buffers = 1;
    SDL_GPUShader* result = SDL_CreateGPUShader(device_, &info);
    SDL_free(code);
    return result;
}
// [/shader]

// [pipeline]
SDL_GPUGraphicsPipeline* Renderer::pipeline(SDL_GPUShader* vs, SDL_GPUShader* fs, bool threeD) {
    const SDL_GPUVertexBufferDescription buffer{0, sizeof(Vertex), SDL_GPU_VERTEXINPUTRATE_VERTEX, 0};
    const SDL_GPUVertexAttribute attributes[] = {
        {0, 0, SDL_GPU_VERTEXELEMENTFORMAT_FLOAT3, offsetof(Vertex, position)},
        {1, 0, SDL_GPU_VERTEXELEMENTFORMAT_FLOAT3, offsetof(Vertex, normal)},
        {2, 0, SDL_GPU_VERTEXELEMENTFORMAT_FLOAT2, offsetof(Vertex, uv)},
    };
    SDL_GPUColorTargetDescription colour{};
    colour.format = format_;
    if (!threeD) {  // 2D draws blend over what is behind them
        colour.blend_state.enable_blend = true;
        colour.blend_state.src_color_blendfactor = SDL_GPU_BLENDFACTOR_SRC_ALPHA;
        colour.blend_state.dst_color_blendfactor = SDL_GPU_BLENDFACTOR_ONE_MINUS_SRC_ALPHA;
        colour.blend_state.color_blend_op = SDL_GPU_BLENDOP_ADD;
        colour.blend_state.src_alpha_blendfactor = SDL_GPU_BLENDFACTOR_ONE;
        colour.blend_state.dst_alpha_blendfactor = SDL_GPU_BLENDFACTOR_ONE_MINUS_SRC_ALPHA;
        colour.blend_state.alpha_blend_op = SDL_GPU_BLENDOP_ADD;
    }

    SDL_GPUGraphicsPipelineCreateInfo info{};
    info.vertex_shader = vs;
    info.fragment_shader = fs;
    info.vertex_input_state = {&buffer, 1, attributes, 3};
    info.primitive_type = SDL_GPU_PRIMITIVETYPE_TRIANGLELIST;
    info.rasterizer_state.fill_mode = SDL_GPU_FILLMODE_FILL;
    info.rasterizer_state.cull_mode = threeD ? SDL_GPU_CULLMODE_BACK : SDL_GPU_CULLMODE_NONE;
    info.rasterizer_state.front_face = SDL_GPU_FRONTFACE_COUNTER_CLOCKWISE;
    info.depth_stencil_state.enable_depth_test = threeD;
    info.depth_stencil_state.enable_depth_write = threeD;
    info.depth_stencil_state.compare_op = SDL_GPU_COMPAREOP_LESS;
    info.target_info.color_target_descriptions = &colour;
    info.target_info.num_color_targets = 1;
    info.target_info.has_depth_stencil_target = true;  // both run in the same pass
    info.target_info.depth_stencil_format = SDL_GPU_TEXTUREFORMAT_D16_UNORM;
    return SDL_CreateGPUGraphicsPipeline(device_, &info);
}
// [/pipeline]

// [upload]
// CPU memory -> transfer buffer -> copy pass -> GPU memory.
Mesh Renderer::upload(std::span<const Vertex> vertices) {
    const Uint32 bytes = static_cast<Uint32>(vertices.size_bytes());
    SDL_GPUBufferCreateInfo bufferInfo{SDL_GPU_BUFFERUSAGE_VERTEX, bytes, 0};
    SDL_GPUTransferBufferCreateInfo stagingInfo{SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD, bytes, 0};
    Mesh mesh{SDL_CreateGPUBuffer(device_, &bufferInfo), static_cast<Uint32>(vertices.size())};
    SDL_GPUTransferBuffer* staging = SDL_CreateGPUTransferBuffer(device_, &stagingInfo);
    void* mapped = mesh.vertices && staging ? SDL_MapGPUTransferBuffer(device_, staging, false) : nullptr;
    if (!mapped) {
        SDL_ReleaseGPUTransferBuffer(device_, staging);
        SDL_ReleaseGPUBuffer(device_, mesh.vertices);
        return {};
    }
    SDL_memcpy(mapped, vertices.data(), bytes);
    SDL_UnmapGPUTransferBuffer(device_, staging);

    SDL_GPUCommandBuffer* cmd = SDL_AcquireGPUCommandBuffer(device_);
    SDL_GPUCopyPass* copy = SDL_BeginGPUCopyPass(cmd);
    SDL_GPUTransferBufferLocation from{staging, 0};
    SDL_GPUBufferRegion to{mesh.vertices, 0, bytes};
    SDL_UploadToGPUBuffer(copy, &from, &to, false);
    SDL_EndGPUCopyPass(copy);
    SDL_SubmitGPUCommandBuffer(cmd);
    SDL_ReleaseGPUTransferBuffer(device_, staging);
    return mesh;
}
// [/upload]

SDL_GPUTexture* Renderer::texture(const void* rgba, Uint32 width, Uint32 height) {
    SDL_GPUTextureCreateInfo info{};
    info.type = SDL_GPU_TEXTURETYPE_2D;
    info.format = SDL_GPU_TEXTUREFORMAT_R8G8B8A8_UNORM;
    info.usage = SDL_GPU_TEXTUREUSAGE_SAMPLER;
    info.width = width;
    info.height = height;
    info.layer_count_or_depth = 1;
    info.num_levels = 1;
    SDL_GPUTexture* result = SDL_CreateGPUTexture(device_, &info);
    SDL_GPUTransferBufferCreateInfo stagingInfo{SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD, width * height * 4, 0};
    SDL_GPUTransferBuffer* staging = SDL_CreateGPUTransferBuffer(device_, &stagingInfo);
    void* mapped = result && staging ? SDL_MapGPUTransferBuffer(device_, staging, false) : nullptr;
    if (!mapped) {
        SDL_ReleaseGPUTransferBuffer(device_, staging);
        SDL_ReleaseGPUTexture(device_, result);
        return nullptr;
    }
    SDL_memcpy(mapped, rgba, width * height * 4);
    SDL_UnmapGPUTransferBuffer(device_, staging);

    SDL_GPUCommandBuffer* cmd = SDL_AcquireGPUCommandBuffer(device_);
    SDL_GPUCopyPass* copy = SDL_BeginGPUCopyPass(cmd);
    SDL_GPUTextureTransferInfo from{staging, 0, width, height};
    SDL_GPUTextureRegion to{};
    to.texture = result;
    to.w = width;
    to.h = height;
    to.d = 1;
    SDL_UploadToGPUTexture(copy, &from, &to, false);
    SDL_EndGPUCopyPass(copy);
    SDL_SubmitGPUCommandBuffer(cmd);
    SDL_ReleaseGPUTransferBuffer(device_, staging);
    return result;
}

bool Renderer::frame(SDL_GPUTexture** target, Uint32* width, Uint32* height) {
    cmd_ = SDL_AcquireGPUCommandBuffer(device_);
    return cmd_ && SDL_WaitAndAcquireGPUSwapchainTexture(cmd_, window_, target, width, height);
}

// [frame]
bool Renderer::begin(SDL_GPUTexture* target, Uint32 width, Uint32 height) {
    if (!cmd_) cmd_ = SDL_AcquireGPUCommandBuffer(device_);
    if (!cmd_) return false;
    if (width != depthW_ || height != depthH_) {  // first frame, or the window was resized
        SDL_ReleaseGPUTexture(device_, depth_);
        SDL_GPUTextureCreateInfo info{};
        info.type = SDL_GPU_TEXTURETYPE_2D;
        info.format = SDL_GPU_TEXTUREFORMAT_D16_UNORM;
        info.usage = SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET;
        info.width = width;
        info.height = height;
        info.layer_count_or_depth = 1;
        info.num_levels = 1;
        depth_ = SDL_CreateGPUTexture(device_, &info);
        if (!depth_) return false;
        depthW_ = width;
        depthH_ = height;
    }
    SDL_GPUColorTargetInfo colour{};
    colour.texture = target;
    colour.clear_color = {0.45f, 0.65f, 0.85f, 1.0f};
    colour.load_op = SDL_GPU_LOADOP_CLEAR;
    colour.store_op = SDL_GPU_STOREOP_STORE;
    SDL_GPUDepthStencilTargetInfo depth{};
    depth.texture = depth_;
    depth.clear_depth = 1.0f;
    depth.load_op = SDL_GPU_LOADOP_CLEAR;
    depth.store_op = SDL_GPU_STOREOP_DONT_CARE;
    depth.stencil_load_op = SDL_GPU_LOADOP_DONT_CARE;
    depth.stencil_store_op = SDL_GPU_STOREOP_DONT_CARE;
    pass_ = SDL_BeginGPURenderPass(cmd_, &colour, 1, &depth);
    return pass_ != nullptr;
}

void Renderer::draw(SDL_GPUGraphicsPipeline* pipe, const Mesh& mesh, SDL_GPUTexture* tex,
                    const DrawData& data) {
    SDL_BindGPUGraphicsPipeline(pass_, pipe);
    SDL_GPUBufferBinding vertices{mesh.vertices, 0};
    SDL_BindGPUVertexBuffers(pass_, 0, &vertices, 1);
    SDL_GPUTextureSamplerBinding sampled{tex, sampler_};
    SDL_BindGPUFragmentSamplers(pass_, 0, &sampled, 1);
    SDL_PushGPUVertexUniformData(cmd_, 0, &data, sizeof data);
    SDL_PushGPUFragmentUniformData(cmd_, 0, &data, sizeof data);
    SDL_DrawGPUPrimitives(pass_, mesh.count, 1, 0, 0);
}
// [/frame]

void Renderer::draw3D(const Mesh& mesh, SDL_GPUTexture* tex, const DrawData& data) {
    draw(pipe3d_, mesh, tex, data);
}
void Renderer::draw2D(const Mesh& mesh, SDL_GPUTexture* tex, const DrawData& data) {
    draw(pipe2d_, mesh, tex, data);
}

bool Renderer::end() {
    if (pass_) SDL_EndGPURenderPass(pass_);
    pass_ = nullptr;
    SDL_GPUCommandBuffer* cmd = cmd_;
    cmd_ = nullptr;
    return SDL_SubmitGPUCommandBuffer(cmd);
}

// [readback]
bool Renderer::saveBmp(SDL_GPUTexture* target, Uint32 width, Uint32 height, const char* path) {
    SDL_GPUTransferBufferCreateInfo info{SDL_GPU_TRANSFERBUFFERUSAGE_DOWNLOAD, width * height * 4, 0};
    SDL_GPUTransferBuffer* staging = SDL_CreateGPUTransferBuffer(device_, &info);
    if (!staging) return false;
    SDL_GPUCommandBuffer* cmd = SDL_AcquireGPUCommandBuffer(device_);
    SDL_GPUCopyPass* copy = SDL_BeginGPUCopyPass(cmd);
    SDL_GPUTextureRegion from{};
    from.texture = target;
    from.w = width;
    from.h = height;
    from.d = 1;
    SDL_GPUTextureTransferInfo to{staging, 0, width, height};
    SDL_DownloadFromGPUTexture(copy, &from, &to);
    SDL_EndGPUCopyPass(copy);
    SDL_GPUFence* fence = SDL_SubmitGPUCommandBufferAndAcquireFence(cmd);
    bool ok = fence && SDL_WaitForGPUFences(device_, true, &fence, 1);
    SDL_ReleaseGPUFence(device_, fence);
    void* pixels = ok ? SDL_MapGPUTransferBuffer(device_, staging, false) : nullptr;
    ok = pixels != nullptr;
    if (ok) {
        SDL_Surface* surface = SDL_CreateSurfaceFrom(width, height, SDL_PIXELFORMAT_RGBA32, pixels,
                                                     width * 4);
        ok = surface && SDL_SaveBMP(surface, path);
        SDL_DestroySurface(surface);
        SDL_UnmapGPUTransferBuffer(device_, staging);
    }
    SDL_ReleaseGPUTransferBuffer(device_, staging);
    return ok;
}
// [/readback]

void Renderer::quit() {
    if (!device_) return;
    SDL_WaitForGPUIdle(device_);
    SDL_ReleaseGPUTexture(device_, depth_);
    SDL_ReleaseGPUSampler(device_, sampler_);
    SDL_ReleaseGPUGraphicsPipeline(device_, pipe3d_);
    SDL_ReleaseGPUGraphicsPipeline(device_, pipe2d_);
    if (window_) SDL_ReleaseWindowFromGPUDevice(device_, window_);
    SDL_DestroyGPUDevice(device_);  // frees the meshes and textures you still hold
    device_ = nullptr;
}
