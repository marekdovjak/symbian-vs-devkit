cmake_minimum_required(VERSION 3.25)

# Configure with a preset (CMakePresets.json), which sets the toolchain file cmake/symbian-gcce.cmake.
project(symbian_vs_devkit LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

include(cmake/Symbian.cmake)

add_subdirectory(templates/hello)
add_subdirectory(templates/gles)
