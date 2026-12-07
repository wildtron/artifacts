#pragma once
#include <SDL3/SDL.h>
#include <cmath>
#include <vector>

// [audio]
// One stream per sound, so a shot and a hit can play over each other.
struct Sound {
    SDL_AudioStream* stream = nullptr;
    std::vector<float> samples;

    // A decaying beep. Load a WAV with SDL_LoadWAV when you have real sounds.
    bool init(float hz, float seconds) {
        const SDL_AudioSpec spec{SDL_AUDIO_F32, 1, 48000};
        samples.resize(static_cast<size_t>(seconds * spec.freq));
        for (size_t i = 0; i < samples.size(); ++i) {
            float fade = 1.0f - static_cast<float>(i) / samples.size();
            samples[i] = 0.2f * fade * std::sin(6.2831853f * hz * i / spec.freq);
        }
        stream = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &spec, nullptr, nullptr);
        return stream && SDL_ResumeAudioStreamDevice(stream);
    }
    void play() {
        if (!stream) return;  // no sound card: the game still runs
        SDL_ClearAudioStream(stream);
        SDL_PutAudioStreamData(stream, samples.data(), static_cast<int>(samples.size() * sizeof(float)));
    }
    void quit() { SDL_DestroyAudioStream(stream); }
};
// [/audio]
