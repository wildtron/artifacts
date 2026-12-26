cmake_minimum_required(VERSION 3.25)
project(tower_adventure LANGUAGES C CXX)  # C: some deps (SDL, upb, miniaudio) are written in C

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
# No `make install`: the game ships as a folder. Also avoids GNS install rules
# failing because our in-tree Protobuf has no install export.
set(CMAKE_SKIP_INSTALL_RULES ON)

include(cmake/dependencies.cmake)

add_executable(tower_adventure src/main.cpp src/game.cpp
    src/floor.cpp src/model.cpp src/client.cpp)
target_link_libraries(tower_adventure PRIVATE SDL3::SDL3 glm::glm cgltf miniaudio
    GameNetworkingSockets::static)
#@ glm
# SDL_GPU depth runs from 0 to 1. glm's default is OpenGL's -1 to 1.
target_compile_definitions(tower_adventure PRIVATE GLM_FORCE_DEPTH_ZERO_TO_ONE)
#@ /glm
target_compile_options(tower_adventure PRIVATE -Wall -Wextra -Wpedantic)

#@ shaders
# Shaders: glslc turns each GLSL file into a .spv file next to the game.
find_program(GLSLC glslc REQUIRED)
set(SHADERS world.vert world.frag)
foreach(shader ${SHADERS})
    set(source ${CMAKE_SOURCE_DIR}/shaders/${shader})
    set(output ${CMAKE_BINARY_DIR}/shaders/${shader}.spv)
    add_custom_command(
        OUTPUT ${output}
        COMMAND ${CMAKE_COMMAND} -E make_directory ${CMAKE_BINARY_DIR}/shaders
        COMMAND ${GLSLC} ${source} -o ${output}
        DEPENDS ${source}
        VERBATIM)
    list(APPEND SHADER_OUTPUTS ${output})
endforeach()
add_custom_target(shaders DEPENDS ${SHADER_OUTPUTS})
add_dependencies(tower_adventure shaders)
#@ /shaders

#@ assets
# Models and pictures: copied next to the game on every build.
add_custom_target(assets
    COMMAND ${CMAKE_COMMAND} -E copy_directory
        ${CMAKE_SOURCE_DIR}/assets ${CMAKE_BINARY_DIR}/assets)
add_dependencies(tower_adventure assets)
#@ /assets

#@ server
add_executable(tower_server src/server.cpp src/game.cpp src/floor.cpp)
target_link_libraries(tower_server PRIVATE glm::glm GameNetworkingSockets::static)
target_compile_options(tower_server PRIVATE -Wall -Wextra -Wpedantic)
#@ /server

#@ tests
# Run it with: ./build/debug/floor_test
add_executable(floor_test tests/floor_test.cpp src/floor.cpp
    src/game.cpp)
target_link_libraries(floor_test PRIVATE glm::glm)
add_executable(game_test tests/game_test.cpp src/game.cpp src/floor.cpp)
target_link_libraries(game_test PRIVATE glm::glm)
#@ /tests
