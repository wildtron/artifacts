#pragma once
#include <glm/glm.hpp>
#include <glm/gtc/matrix_transform.hpp>

// [camera]
struct Camera {
    glm::vec3 position{0.0f, 1.6f, 0.0f};  // eye height in metres
    float yaw = 0.0f;                      // 0 looks down -Z, positive turns right
    float pitch = 0.0f;                    // positive looks up

    void look(float dx, float dy, float sensitivity = 0.0025f) {
        yaw += dx * sensitivity;
        pitch = glm::clamp(pitch - dy * sensitivity, -1.55f, 1.55f);  // never flip over
    }
    glm::vec3 forward() const {
        return {glm::sin(yaw) * glm::cos(pitch), glm::sin(pitch),
                -glm::cos(yaw) * glm::cos(pitch)};
    }
    glm::vec3 right() const { return {glm::cos(yaw), 0.0f, glm::sin(yaw)}; }

    glm::mat4 view() const { return glm::lookAt(position, position + forward(), {0, 1, 0}); }
    static glm::mat4 projection(float aspect) {
        return glm::perspective(glm::radians(70.0f), aspect, 0.1f, 200.0f);
    }
};
// [/camera]
