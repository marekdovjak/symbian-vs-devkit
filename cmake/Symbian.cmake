# Building Symbian EXEs with GCCE4Symbian's GCC and a Belle SDK (the toolchain file cmake/symbian-gcce.cmake), the way
# Raptor builds them for armv5 with GCCE, without Raptor or Perl:
#   compile (C++20, Thumb, the SDK's headers and GCCE4Symbian's fixed e32cmn.h/gcce.h)
#   -> link into an ELF with the SDK's startup code and import libraries (NAME.elf, with DWARF in a Debug build)
#   -> elf2e32 into the E32 image (NAME.exe) -> makesis (NAME.sis) -> signsis, self-signed (NAME.sisx)
#
#   symbian_add_exe(NAME <name> UID3 <0xE...> SOURCES <files...>
#                   [CAPTION <text>] [VENDOR <text>] [CAPABILITIES <caps...>] [STACK <bytes>]
#                   [LIBRARIES <SDK libraries...>] [APPLICATION])
#
# LIBRARIES: more of the SDK's import libraries by name (ws32, libEGL, ...: epoc32/release/armv5/lib/<name>.dso).
# APPLICATION: the program gets a registration resource (NAME_reg.rsc, preprocessed with GCC's cpp, compiled with the
# SDK's rcomp) and so an entry in the phone's menu.
#
# The self-signed developer key: SYMBIAN_KEY_DIR (cache, else environment, else C:/Symbian/keys) holds dev.key and
# dev.cer, made once with the SDK's makekeys; never in the repository. Facts and traps: .claude/docs/build.md.

include_guard(GLOBAL)

set(SYMBIAN_EPOC32 "${SYMBIAN_SDK}/epoc32")
set(SYMBIAN_TOOLS "${SYMBIAN_EPOC32}/tools")
set(SYMBIAN_RELEASE "${SYMBIAN_EPOC32}/release/armv5")

if(NOT SYMBIAN_KEY_DIR)
    if(DEFINED ENV{SYMBIAN_KEY_DIR} AND NOT "$ENV{SYMBIAN_KEY_DIR}" STREQUAL "")
        set(SYMBIAN_KEY_DIR "$ENV{SYMBIAN_KEY_DIR}")
    else()
        set(SYMBIAN_KEY_DIR "C:/Symbian/keys")
    endif()
endif()
file(TO_CMAKE_PATH "${SYMBIAN_KEY_DIR}" SYMBIAN_KEY_DIR)
set(SYMBIAN_KEY_DIR "${SYMBIAN_KEY_DIR}" CACHE PATH "Folder of the self-signed developer key (dev.key, dev.cer)" FORCE)

# GCCE4Symbian's replacements of e32cmn.h and gcce.h do not compile with a Belle SDK as shipped: a fixed copy in the
# build folder, made at every configure (the SDK and the toolchain are never written).
set(SYMBIAN_FIXED_HEADERS "${CMAKE_BINARY_DIR}/symbian-fixed-headers")
execute_process(
    COMMAND powershell -NoProfile -ExecutionPolicy Bypass
            -File "${CMAKE_CURRENT_LIST_DIR}/../tools/symbian/fix-gcce4symbian-headers.ps1"
            -Source "${SYMBIAN_GCC}/fixed_headers" -Destination "${SYMBIAN_FIXED_HEADERS}"
    RESULT_VARIABLE _symbian_result
    OUTPUT_QUIET)
if(NOT _symbian_result EQUAL 0)
    message(FATAL_ERROR "Fixing GCCE4Symbian's headers failed (tools/symbian/fix-gcce4symbian-headers.ps1)")
endif()

# The developer key, made once: makekeys asks whether to protect the key with a password; "n" answers.
if(NOT EXISTS "${SYMBIAN_KEY_DIR}/dev.key")
    file(MAKE_DIRECTORY "${SYMBIAN_KEY_DIR}")
    file(WRITE "${CMAKE_BINARY_DIR}/makekeys-answer.txt" "n\n")
    execute_process(
        COMMAND "${SYMBIAN_TOOLS}/makekeys.exe" -cert -expdays 3650 -len 2048
                -dname "CN=symbian-vs-devkit developer OU=Development O=symbian-vs-devkit"
                "${SYMBIAN_KEY_DIR}/dev.key" "${SYMBIAN_KEY_DIR}/dev.cer"
        INPUT_FILE "${CMAKE_BINARY_DIR}/makekeys-answer.txt"
        RESULT_VARIABLE _symbian_result
        OUTPUT_QUIET ERROR_QUIET)
    if(NOT _symbian_result EQUAL 0 OR NOT EXISTS "${SYMBIAN_KEY_DIR}/dev.key")
        message(FATAL_ERROR "makekeys could not make the developer key in ${SYMBIAN_KEY_DIR}")
    endif()
    message(STATUS "Made the self-signed developer key in ${SYMBIAN_KEY_DIR}")
endif()

# What every Symbian target compiles with (Raptor's armv5 GCCE settings for user code).
add_library(symbian_base INTERFACE)
target_compile_options(symbian_base INTERFACE
    -march=armv5t -mthumb-interwork -mthumb -mfloat-abi=soft
    -Wall -Wno-unknown-pragmas -ffp-contract=off
    "$<$<COMPILE_LANGUAGE:CXX>:-fexceptions>"
    -include "${SYMBIAN_FIXED_HEADERS}/gcce/gcce.h")
target_compile_definitions(symbian_base INTERFACE
    __MARM_THUMB__ __MARM_INTERWORK__ _UNICODE __SYMBIAN32__ __EPOC32__ __MARM__ __EABI__ __MARM_ARMV5__ __GCCE__
    __SUPPORT_CPP_EXCEPTIONS__ __Nokia_Symbian_Belle_SDK_v1_0__
    "__PRODUCT_INCLUDE__=\"${SYMBIAN_EPOC32}/include/symbian_os.hrh\""
    "$<$<CONFIG:Debug>:_DEBUG>")
target_include_directories(symbian_base SYSTEM INTERFACE
    "${SYMBIAN_FIXED_HEADERS}"
    "${SYMBIAN_EPOC32}/include"
    "${SYMBIAN_EPOC32}/include/mw"
    "${SYMBIAN_EPOC32}/include/platform/mw"
    "${SYMBIAN_EPOC32}/include/platform"
    "${SYMBIAN_EPOC32}/include/variant")

function(symbian_add_exe)
    cmake_parse_arguments(PARSE_ARGV 0 arg "APPLICATION" "NAME;UID3;CAPTION;VENDOR;STACK" "SOURCES;CAPABILITIES;LIBRARIES")
    if(NOT arg_NAME OR NOT arg_UID3 OR NOT arg_SOURCES)
        message(FATAL_ERROR "symbian_add_exe: NAME, UID3 and SOURCES are required")
    endif()
    if(NOT arg_UID3 MATCHES "^0x[0-9A-Fa-f]+$")
        message(FATAL_ERROR "symbian_add_exe(${arg_NAME}): UID3 must be hexadecimal, as 0xE7DE0001")
    endif()
    string(LENGTH "${arg_UID3}" _length)
    math(EXPR _digits "${_length} - 2")
    string(SUBSTRING "${arg_UID3}" 2 ${_digits} _uid)
    string(TOLOWER "${_uid}" _uid)
    if(NOT _digits EQUAL 8)
        message(FATAL_ERROR "symbian_add_exe(${arg_NAME}): UID3 must have 8 hexadecimal digits")
    endif()
    if(NOT arg_CAPTION)
        set(arg_CAPTION "${arg_NAME}")
    endif()
    if(NOT arg_VENDOR)
        set(arg_VENDOR "symbian-vs-devkit")
    endif()
    if(NOT arg_STACK)
        set(arg_STACK 0x10000)
    endif()
    if(arg_CAPABILITIES)
        list(JOIN arg_CAPABILITIES "+" _caps)
    else()
        set(_caps "none")
    endif()

    set(_name "${arg_NAME}")
    set(_out "${CMAKE_CURRENT_BINARY_DIR}")
    set(_linkas "${_name}{000a0000}[${_uid}].exe")
    set(_variant "$<IF:$<CONFIG:Debug>,udeb,urel>")

    add_executable(${_name} ${arg_SOURCES})
    set_target_properties(${_name} PROPERTIES SUFFIX ".elf")
    target_link_libraries(${_name} PRIVATE symbian_base)
    target_compile_definitions(${_name} PRIVATE __EXE__)
    target_link_options(${_name} PRIVATE
        -march=armv5t -mthumb-interwork -mthumb -mfloat-abi=soft
        -nodefaultlibs
        "LINKER:-Ttext,0x8000" "LINKER:-Tdata,0x400000" "LINKER:--no-undefined" "LINKER:-shared"
        "LINKER:--default-symver" "LINKER:-soname=${_linkas}" "LINKER:--entry=_E32Startup"
        "LINKER:-u,_E32Startup,${SYMBIAN_RELEASE}/${_variant}/eexe.lib"
        "LINKER:-Map=${_out}/${_name}.map"
        "$<$<NOT:$<CONFIG:Debug>>:LINKER:--strip-debug>")
    target_link_libraries(${_name} PRIVATE
        "-Wl,--start-group" "${SYMBIAN_RELEASE}/${_variant}/usrt3_1.lib" "-Wl,--end-group"
        "${SYMBIAN_RELEASE}/lib/euser.dso" "${SYMBIAN_RELEASE}/lib/scppnwdl.dso"
        "${SYMBIAN_RELEASE}/lib/drtaeabi.dso" "${SYMBIAN_RELEASE}/lib/dfpaeabi.dso")
    foreach(_library IN LISTS arg_LIBRARIES)
        if(NOT EXISTS "${SYMBIAN_RELEASE}/lib/${_library}.dso")
            message(FATAL_ERROR "symbian_add_exe(${_name}): the SDK has no library ${_library} (${SYMBIAN_RELEASE}/lib)")
        endif()
        target_link_libraries(${_name} PRIVATE "${SYMBIAN_RELEASE}/lib/${_library}.dso")
    endforeach()
    target_link_libraries(${_name} PRIVATE supc++ gcc)

    # The registration resource: the menu shows the program (its caption: the EXE's name).
    set(_pkg_registration "")
    set(_registration_byproducts "")
    if(arg_APPLICATION)
        set(_rss "${_out}/${_name}_reg.rss")
        set(_rsc "${_out}/${_name}_reg.rsc")
        file(WRITE "${_rss}"
"// Made by symbian_add_exe (cmake/Symbian.cmake): ${_name}'s entry in the phone's menu.
#include <appinfo.rh>

UID2 KUidAppRegistrationResourceFile
UID3 ${arg_UID3}

RESOURCE APP_REGISTRATION_INFO
{
    app_file = \"${_name}\";
    embeddability = KAppNotEmbeddable;
    newfile = KAppDoesNotSupportNewFile;
}
")
        add_custom_command(OUTPUT "${_rsc}"
            COMMAND "${SYMBIAN_GCC}/bin/arm-none-symbianelf-cpp.exe" -x c -P -nostdinc -undef -Wno-trigraphs
                    -DLANGUAGE_sc -D_UNICODE -include "${SYMBIAN_EPOC32}/include/symbian_os.hrh"
                    "-I${SYMBIAN_EPOC32}/include" "-I${SYMBIAN_EPOC32}/include/mw"
                    "-I${SYMBIAN_EPOC32}/include/platform/mw" "-I${SYMBIAN_EPOC32}/include/platform"
                    "${_rss}" -o "${_out}/${_name}_reg.rpp"
            COMMAND "${SYMBIAN_TOOLS}/rcomp.exe" -m045,046,047 -u "-o${_rsc}" "-s${_out}/${_name}_reg.rpp"
            DEPENDS "${_rss}"
            COMMENT "Symbian: ${_name}_reg.rsc"
            VERBATIM)
        add_custom_target(${_name}_registration DEPENDS "${_rsc}")
        add_dependencies(${_name} ${_name}_registration)
        file(TO_NATIVE_PATH "${_rsc}" _rsc_native)
        set(_pkg_registration "\"${_rsc_native}\" - \"!:\\private\\10003a3f\\import\\apps\\${_name}_reg.rsc\"\n")
    endif()

    # The package's description: makesis reads native paths.
    file(TO_NATIVE_PATH "${_out}/${_name}.exe" _exe_native)
    set(_pkg "${_out}/${_name}.pkg")
    file(GENERATE OUTPUT "${_pkg}" CONTENT
"&EN
#{\"${arg_CAPTION}\"},(${arg_UID3}),1,0,0
%{\"${arg_VENDOR}\"}
:\"${arg_VENDOR}\"
[0x20022E6D], 0, 0, 0, {\"Symbian3ProductID\"}
\"${_exe_native}\" - \"!:\\sys\\bin\\${_name}.exe\"
${_pkg_registration}")

    add_custom_command(TARGET ${_name} POST_BUILD
        COMMAND "${SYMBIAN_TOOLS}/elf2e32.exe"
                --sid=${arg_UID3} --version=10.0 --capability=${_caps} "--linkas=${_linkas}" --fpu=softvfp
                --targettype=EXE "--output=${_out}/${_name}.exe" "--elfinput=$<TARGET_FILE:${_name}>"
                --uid1=0x1000007a --uid2=0x00000000 --uid3=${arg_UID3} --vid=0x00000000 --stack=${arg_STACK}
                --debuggable --codepaging=default --datapaging=default --compressionmethod=inflate
                "--libpath=${SYMBIAN_RELEASE}/lib"
        COMMAND "${SYMBIAN_TOOLS}/makesis.exe" "${_name}.pkg" "${_name}.sis"
        COMMAND "${SYMBIAN_TOOLS}/signsis.exe" -s "${_name}.sis" "${_name}.sisx"
                "${SYMBIAN_KEY_DIR}/dev.cer" "${SYMBIAN_KEY_DIR}/dev.key"
        WORKING_DIRECTORY "${_out}"
        BYPRODUCTS "${_out}/${_name}.exe" "${_out}/${_name}.sis" "${_out}/${_name}.sisx"
        COMMENT "Symbian: ${_name}.exe, ${_name}.sisx"
        VERBATIM)
endfunction()
