# CMake toolchain file: GCCE4Symbian's GCC (arm-none-symbianelf) with a Symbian Belle SDK, on Windows.
#
# Where the toolchain and the SDK are (never in the repository), each from the cache variable, else the environment
# variable of the same name, else the default:
#   SYMBIAN_GCC   GCCE4Symbian's folder (bin/arm-none-symbianelf-g++.exe, fixed_headers/)  C:/Symbian/gcc-14.2.0
#   SYMBIAN_SDK   the SDK's root, the folder that holds epoc32/                              C:/Symbian/SymbianSR1Qt474
# The build itself (flags, linking, elf2e32, the package): cmake/Symbian.cmake.

set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR arm)

function(_symbian_location name default)
    if(DEFINED ${name} AND NOT "${${name}}" STREQUAL "")
        set(value "${${name}}")
    elseif(DEFINED ENV{${name}} AND NOT "$ENV{${name}}" STREQUAL "")
        set(value "$ENV{${name}}")
    else()
        set(value "${default}")
    endif()
    file(TO_CMAKE_PATH "${value}" value)
    set(${name} "${value}" CACHE PATH "${name}" FORCE)
endfunction()

_symbian_location(SYMBIAN_GCC "C:/Symbian/gcc-14.2.0")
_symbian_location(SYMBIAN_SDK "C:/Symbian/SymbianSR1Qt474")

if(CMAKE_HOST_WIN32)
    set(_symbian_exe ".exe")
else()
    set(_symbian_exe "")
endif()

set(CMAKE_C_COMPILER "${SYMBIAN_GCC}/bin/arm-none-symbianelf-gcc${_symbian_exe}")
set(CMAKE_CXX_COMPILER "${SYMBIAN_GCC}/bin/arm-none-symbianelf-g++${_symbian_exe}")
set(CMAKE_AR "${SYMBIAN_GCC}/bin/arm-none-symbianelf-ar${_symbian_exe}" CACHE FILEPATH "ar")
set(CMAKE_RANLIB "${SYMBIAN_GCC}/bin/arm-none-symbianelf-ranlib${_symbian_exe}" CACHE FILEPATH "ranlib")

if(NOT EXISTS "${CMAKE_CXX_COMPILER}")
    message(FATAL_ERROR "No GCCE4Symbian in ${SYMBIAN_GCC}: set SYMBIAN_GCC (see .claude/docs/build.md)")
endif()
if(NOT EXISTS "${SYMBIAN_SDK}/epoc32/include/e32std.h")
    message(FATAL_ERROR "No Symbian SDK in ${SYMBIAN_SDK}: set SYMBIAN_SDK (see .claude/docs/build.md)")
endif()

# Linking needs the SDK's startup code and libraries, which the compiler checks do not know.
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
list(APPEND CMAKE_TRY_COMPILE_PLATFORM_VARIABLES SYMBIAN_GCC SYMBIAN_SDK)

set(CMAKE_FIND_ROOT_PATH "${SYMBIAN_SDK}/epoc32")
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
