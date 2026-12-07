cmake_minimum_required(VERSION 3.24)
project(shooter CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(SDL3 REQUIRED CONFIG)
find_package(glm REQUIRED CONFIG)
find_program(GLSLC glslc REQUIRED)

# engine: knows nothing about this game
add_library(engine engine/gpu.cpp engine/obj.cpp)
target_include_directories(engine PUBLIC ${CMAKE_SOURCE_DIR})
target_link_libraries(engine PUBLIC SDL3::SDL3 glm::glm)
target_compile_definitions(engine PUBLIC GLM_FORCE_DEPTH_ZERO_TO_ONE GLM_FORCE_RADIANS)
target_compile_options(engine PUBLIC -Wall -Wextra)

# game rules: no window, no GPU, so tests can run them
add_library(world game/world.cpp)
target_link_libraries(world PUBLIC engine)

add_executable(shooter game/main.cpp)
target_link_libraries(shooter PRIVATE world)

# shaders: GLSL -> SPIR-V, next to the binary
foreach(stage vert frag)
  set(out ${CMAKE_BINARY_DIR}/shaders/mesh.${stage}.spv)
  add_custom_command(OUTPUT ${out}
    COMMAND ${CMAKE_COMMAND} -E make_directory ${CMAKE_BINARY_DIR}/shaders
    COMMAND ${GLSLC} ${CMAKE_SOURCE_DIR}/shaders/mesh.${stage} -o ${out}
    DEPENDS ${CMAKE_SOURCE_DIR}/shaders/mesh.${stage})
  list(APPEND SPV ${out})
endforeach()
add_custom_target(shaders ALL DEPENDS ${SPV})
add_dependencies(shooter shaders)

enable_testing()
add_executable(tests tests/tests.cpp)
target_link_libraries(tests PRIVATE world)
add_test(NAME tests COMMAND tests)

add_executable(sprite2d examples/sprite2d.cpp)
target_link_libraries(sprite2d PRIVATE SDL3::SDL3)
target_compile_options(sprite2d PRIVATE -Wall -Wextra)
